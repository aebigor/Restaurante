from datetime import datetime, timezone
from decimal import Decimal
import secrets
import uuid
from .workflow import is_beverage, waiter_managed, resolve_selection, effective_customization, selected_soup

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.config import settings
from app.core.dependencies import get_current_user

from app.modules.sessions.model import Session as RestaurantSession
from app.modules.orders.model import Order
from app.modules.order_items.model import OrderItem
from app.modules.order_batches.model import OrderBatch
from app.modules.kitchen_tickets.model import KitchenTicket
from app.modules.kitchen_queue.model import KitchenQueue

from app.modules.menu.model import Menu
from app.modules.menu_items.model import MenuItem
from app.modules.dishes.model import Dish
from app.modules.products.model import Product
from app.modules.tables.model import Table
from app.modules.cashier.model import CashPayment

from .schemas import WaiterOrderCreate


MEAL_TIME_LIMIT_SECONDS = max(1, int(settings.MEAL_TIME_LIMIT_SECONDS))


def elapsed_seconds(value):
    """Calcula segundos transcurridos aceptando datetimes naive o aware.

    La tabla sessions de instalaciones antiguas puede tener opened_at como
    timestamp sin zona horaria, aunque el modelo actual declare timezone=True.
    En ese caso los valores fueron guardados como UTC y se interpretan como UTC.
    """
    if not value:
        return 0

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)

    return max(0, int((datetime.now(timezone.utc) - value).total_seconds()))



def sync_fully_served_orders(db: Session, session_id):
    """Repara comandas antiguas: si todos sus productos ya fueron entregados,
    registra la entrega total aunque served_at haya quedado nulo por un error.

    No marca como entregada una comanda que tenga productos pendientes.
    """
    orders = db.query(Order).filter(
        Order.session_id == session_id,
        Order.status != "CANCELLED",
        Order.served_at.is_(None),
    ).all()

    now = datetime.now(timezone.utc)
    changed = False
    for order in orders:
        items = db.query(OrderItem).filter(
            OrderItem.order_id == order.id
        ).all()
        active_items = [item for item in items if item.status != "CANCELLED"]
        if active_items and all(item.status == "SERVED" for item in active_items):
            order.status = "SERVED"
            order.served_at = now
            changed = True

    if changed:
        db.flush()


router = APIRouter(
    prefix="/api/waiter",
    tags=["Waiter"]
)


# ==========================================================
# MENÚ ACTIVO
# ==========================================================

@router.get("/menu")
def active_menu(
    db: Session = Depends(get_db)
):

    menu = (
        db.query(Menu)
        .options(
            joinedload(Menu.items)
            .joinedload(MenuItem.dish)
            .joinedload(Dish.category),

            joinedload(Menu.items)
            .joinedload(MenuItem.dish)
            .joinedload(Dish.station)
        )
        .filter(
            Menu.active.is_(True)
        )
        .order_by(
            Menu.display_order.asc()
        )
        .first()
    )

    if not menu:

        return {
            "active": False,
            "menu": None,
            "categories": [],
            "dishes": []
        }

    dishes = []
    categories_map = {}

    for item in menu.items:

        if not item.active:
            continue

        dish = item.dish

        if not dish:
            continue

        if not dish.active:
            continue

        if not dish.available:
            continue

        category = dish.category
        station = dish.station

        category_id = (
            str(category.id)
            if category
            else None
        )

        if category:

            if category.id not in categories_map:

                categories_map[category.id] = {
                    "id": str(category.id),
                    "name": category.name,
                    "description": category.description,
                    "color": category.color,
                    "icon": category.icon,
                    "display_order": (
                        category.display_order
                        if category.display_order is not None
                        else 0
                    )
                }

        dishes.append({

            "id": str(dish.id),

            "name": dish.name,

            "description": dish.description,

            "price": float(dish.price),

            "category_id": category_id,

            "category": (
                category.name
                if category
                else "Sin categoría"
            ),

            "station": (
                station.name
                if station
                else "Sin estación"
            ),

            "portion": dish.portion,

            "image": dish.image,

            "preparation_time": dish.preparation_time,

            "customization": effective_customization(dish),
            "soup_first": dish.soup_first,
            "waiter_managed": is_beverage(dish),
            "available": dish.available,

            "active": dish.active,

            "display_order": (
                item.display_order
                if item.display_order is not None
                else 0
            )
        })

    # Los productos (bebidas y otros artículos) también forman parte
    # del catálogo que utiliza el mesero. No dependen de menu_items.
    products = (
        db.query(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.station)
        )
        .filter(
            Product.active.is_(True),
            Product.stock > 0
        )
        .order_by(Product.name.asc())
        .all()
    )

    for product in products:
        category = product.category
        if category and category.id not in categories_map:
            categories_map[category.id] = {
                "id": str(category.id),
                "name": category.name,
                "description": category.description,
                "color": category.color,
                "icon": category.icon,
                "display_order": category.display_order or 0
            }

    dishes.sort(
        key=lambda dish: (
            dish["category"] or "",
            dish["display_order"],
            dish["name"].lower()
        )
    )

    product_data = []
    for product in products:
        category = product.category
        station = product.station
        product_data.append({
            "id": str(product.id),
            "name": product.name,
            "description": product.description,
            "price": float(product.price),
            "category_id": str(category.id) if category else None,
            "category": category.name if category else "Sin categoría",
            "station": "Mesero · entrega directa" if is_beverage(product) else (station.name if station else "Sin estación"),
            "portion": None,
            "image": None,
            "preparation_time": product.preparation_time,
            "available": product.active and product.stock > 0,
            "active": product.active,
            "display_order": 999999,
            "waiter_managed": is_beverage(product),
            "is_product": True,
            "stock": product.stock
        })

    categories = list(
        categories_map.values()
    )

    categories.sort(
        key=lambda category: (
            category["display_order"],
            category["name"].lower()
        )
    )

    return {

        "active": True,

        "menu": {

            "id": str(menu.id),

            "title": menu.title,

            "slug": menu.slug,

            "description": menu.description,

            "active": menu.active
        },

        "categories": categories,

        "dishes": dishes,

        "products": product_data
    }


# ==========================================================
# MESAS
# ==========================================================

@router.get("/tables")
def waiter_tables(
    db: Session = Depends(get_db)
):

    tables = (
        db.query(Table)
        .filter(
            Table.active.is_(True)
        )
        .order_by(
            Table.number.asc()
        )
        .all()
    )

    open_sessions = {
        session.table_id: session
        for session in (
            db.query(RestaurantSession)
            .filter(
                RestaurantSession.status.in_(["OPEN", "PAID", "CLEAN"])
            )
            .all()
        )
    }

    result = []

    for table in tables:

        session = open_sessions.get(
            table.id
        )

        pending_delivery = 0
        pending_payment_since = None
        if session:
            # Corrige comandas donde los productos ya están entregados pero
            # quedó served_at nulo; no deben bloquear la limpieza de la mesa.
            sync_fully_served_orders(db, session.id)
            pending_delivery = db.query(Order).filter(
                Order.session_id == session.id,
                Order.status != "CANCELLED",
                Order.served_at.is_(None)
            ).count()
            pending_payment_since = (
                db.query(Order.created_at)
                .filter(
                    Order.session_id == session.id,
                    Order.status == "PENDING_PAYMENT"
                )
                .order_by(Order.created_at.asc())
                .limit(1)
                .scalar()
            )

        last_served_at = (
            db.query(Order.served_at)
            .filter(
                Order.session_id == session.id,
                Order.served_at.isnot(None),
                Order.status != "CANCELLED"
            )
            .order_by(Order.served_at.desc())
            .limit(1)
            .scalar()
            if session
            else None
        )

        # El tiempo de comida comienza con la PRIMERA entrega real de la
        # sesión y NUNCA vuelve a cero por nuevas comandas.
        #
        # Importante: una comanda que ya fue entregada puede quedar en estado
        # SERVED y seguir existiendo en la sesión abierta mientras el cliente
        # continúa comiendo. Por eso NO debemos usar el estado de la sesión ni
        # esperar a que la mesa sea limpiada para calcular este tiempo.
        meal_started_at = (
            db.query(Order.served_at)
            .filter(
                Order.session_id == session.id,
                Order.served_at.isnot(None),
                Order.status != "CANCELLED"
            )
            .order_by(Order.served_at.asc())
            .limit(1)
            .scalar()
            if session
            else None
        )

        # Respaldo: si por datos antiguos una respuesta no encuentra el primer
        # registro, la última entrega conocida sigue indicando que el cliente
        # ya está comiendo. Esto evita mostrar falsamente "Esperando entrega"
        # después de que el mesero confirmó la entrega total.
        if not meal_started_at and last_served_at:
            meal_started_at = last_served_at

        session_elapsed = elapsed_seconds(session.opened_at) if session else 0
        meal_elapsed = elapsed_seconds(meal_started_at) if meal_started_at else 0

        result.append({

            "id": table.id,

            "number": table.number,

            "name": table.name,

            "capacity": table.capacity,

            "zone": table.zone,

            "prepayment_required": bool(table.prepayment_required),

            "comanda_print_priority": table.comanda_print_priority or 2,

            "status": (
                session.status
                if session and session.status in ("PAID", "CLEAN")
                else "OCCUPIED"
                if session
                else "FREE"
            ),

            "session_id": (
                str(session.id)
                if session
                else None
            ),

            "session_opened_at": (
                session.opened_at
                if session
                else None
            ),
            "session_elapsed_seconds": session_elapsed,
            "paid_at": (
                db.query(CashPayment.paid_at)
                .filter(CashPayment.session_id == session.id)
                .order_by(CashPayment.paid_at.desc())
                .limit(1)
                .scalar()
                if session and session.status in ("PAID", "CLEAN")
                else None
            ),
            "pending_delivery": pending_delivery,
            "payment_pending": bool(pending_payment_since),
            "payment_pending_since": pending_payment_since,
            "meal_started_at": meal_started_at,
            "meal_elapsed_seconds": meal_elapsed,
            "meal_time_limit_seconds": MEAL_TIME_LIMIT_SECONDS,
            "meal_time_reached": bool(
                meal_started_at and meal_elapsed >= MEAL_TIME_LIMIT_SECONDS
            ),
            # La limpieza se habilita 30 minutos después de que comenzó
            # el tiempo de comida y solamente cuando ya no quedan pedidos
            # por entregar. Para mesas normales NO se exige pago previo:
            # el mesero limpia primero y Caja libera después. En mesas de
            # pago anticipado sí se conserva la validación del pago.
            "can_mark_clean": bool(
                session
                and pending_delivery == 0
                and meal_started_at
                and meal_elapsed >= MEAL_TIME_LIMIT_SECONDS
                and (
                    not bool(table.prepayment_required)
                    or (
                        db.query(CashPayment.id)
                        .filter(CashPayment.session_id == session.id)
                        .first() is not None
                        and not db.query(Order.id).filter(
                            Order.session_id == session.id,
                            Order.status == "PENDING_PAYMENT"
                        ).first()
                    )
                )
            ),
            "last_served_at": last_served_at
        })

    return result


# ==========================================================
# CREAR PEDIDO
# ==========================================================

@router.post("/orders")
def create_waiter_order(
    data: WaiterOrderCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Crea/agrega productos a la comanda de una mesa.

    REGLA IMPORTANTE:

    Una sesión abierta = UNA SOLA COMANDA.

    Si la mesa ya tiene una comanda abierta y el mesero
    agrega otro pedido, NO se crea otra Order.

    Los nuevos platos se agregan a la Order existente.
    """

    # ======================================================
    # 1. VALIDAR QUE VENGA MESA O SESIÓN
    # ======================================================

    if not data.session_id and not data.table_id:
        raise HTTPException(
            status_code=400,
            detail="Debes indicar una mesa o una sesión."
        )

    # ======================================================
    # 2. BUSCAR SESIÓN EXISTENTE
    # ======================================================

    session = None

    if data.session_id:

        session = (
            db.query(RestaurantSession)
            .filter(
                RestaurantSession.id == data.session_id,
                RestaurantSession.status == "OPEN"
            )
            .first()
        )

        if not session:
            raise HTTPException(
                status_code=404,
                detail="La sesión de la mesa no existe o ya está cerrada."
            )

    # ======================================================
    # 3. SI NO VIENE SESSION_ID, BUSCAR POR MESA
    # ======================================================

    if session is None:

        table = (
            db.query(Table)
            .filter(
                Table.id == data.table_id,
                Table.active.is_(True)
            )
            .first()
        )

        if not table:
            raise HTTPException(
                status_code=404,
                detail="La mesa no existe o está inactiva."
            )

        # Una mesa pagada todavía no está libre.
        # El cajero autoriza el pago y solamente después el mesero
        # puede confirmar que está limpia y liberarla.
        paid_session = (
            db.query(RestaurantSession)
            .filter(
                RestaurantSession.table_id == table.id,
                RestaurantSession.status == "PAID"
            )
            .first()
        )

        if paid_session:
            raise HTTPException(
                status_code=409,
                detail=(
                    "La mesa ya fue pagada. El mesero debe confirmar que "
                    "está limpia y liberarla antes de tomar un nuevo pedido."
                )
            )

        # MUY IMPORTANTE:
        # primero intentamos recuperar la sesión abierta.
        session = (
            db.query(RestaurantSession)
            .filter(
                RestaurantSession.table_id == table.id,
                RestaurantSession.status == "OPEN"
            )
            .first()
        )

        # ==================================================
        # 4. CREAR SESIÓN SOLAMENTE SI REALMENTE NO EXISTE
        # ==================================================

        if session is None:

            session = RestaurantSession(
                table_id=table.id,
                waiter_id=current_user.id,
                people=data.people,
                status="OPEN",
                opened_at=datetime.now(timezone.utc)
            )

            db.add(session)
            db.flush()

    # ======================================================
    # 5. DETERMINAR SI LA MESA REQUIERE PAGO ANTICIPADO
    #
    # Se calcula después de resolver la sesión. Antes esta variable
    # se utilizaba sin haber sido definida, provocando NameError/500.
    prepayment_required = bool(
        session.table and session.table.prepayment_required
    )

    # 5. BUSCAR LA COMANDA EXISTENTE
    # ======================================================
    #
    # ESTE ES EL PUNTO CLAVE.
    #
    # Toda la atención de una mesa pertenece a una sesión.
    #
    # Por lo tanto:
    #
    # session
    #    ↓
    # Order única
    #    ↓
    # muchos OrderItem
    #
    # ======================================================

    order = (
        db.query(Order)
        .filter(
            Order.session_id == session.id
        )
        .order_by(
            Order.created_at.asc()
        )
        .first()
    )

    # ======================================================
    # 6. SOLO CREAR COMANDA SI NO EXISTE
    # ======================================================

    if order is None:

        order = Order(
            session_id=session.id,
            status="OPEN",
            created_at=datetime.now(timezone.utc)
        )

        db.add(order)
        db.flush()

    else:

        # --------------------------------------------------
        # YA EXISTE LA COMANDA
        # --------------------------------------------------
        #
        # NO CREAMOS OTRA.
        #
        # Simplemente reabrimos la misma comanda porque
        # el cliente acaba de agregar productos.
        #

        order.status = "OPEN"
        order.served_at = None
        order.closed_at = None

    if prepayment_required:
        order.status = "PENDING_PAYMENT"
        if not order.confirmation_code:
            order.confirmation_code = _new_comanda_confirmation_code(db)

    # ======================================================
    # 7. PREPARAR ESTACIONES
    # ======================================================

    batches = {}
    station_names = {}

    # ======================================================
    # 8. CREAR LOS NUEVOS ITEMS
    # ======================================================

    dispatch_id = uuid.uuid4()
    for requested in data.items:

        if not requested.dish_id and not requested.product_id:
            raise HTTPException(400, "Cada elemento debe tener un plato o producto.")
        if requested.dish_id and requested.product_id:
            raise HTTPException(400, "Cada elemento solo puede ser plato o producto.")

        if requested.dish_id:
            source = (
                db.query(Dish)
                .options(joinedload(Dish.station))
                .filter(
                    Dish.id == requested.dish_id,
                    Dish.active.is_(True),
                    Dish.available.is_(True)
                )
                .first()
            )
            if not source:
                raise HTTPException(404, "El plato no existe o no está disponible.")
            product_id = None
            dish_id = source.id
        else:
            source = (
                db.query(Product)
                .options(joinedload(Product.station))
                .filter(
                    Product.id == requested.product_id,
                    Product.active.is_(True), Product.archived.is_(False)
                )
                .with_for_update(of=Product)
                .first()
            )
            if not source:
                raise HTTPException(404, "El producto no existe o está inactivo.")
            if source.stock < requested.quantity:
                raise HTTPException(409, f"Stock insuficiente para '{source.name}'. Disponible: {source.stock}.")
            product_id = source.id
            dish_id = None
            source.stock -= requested.quantity

        direct_service = is_beverage(source)
        if not direct_service and not source.station_id:
            raise HTTPException(400, f"'{source.name}' no tiene estación asignada.")

        station_id = source.station_id
        station_key = str(station_id)

        groups = effective_customization(source)
        extra, notes = resolve_selection(groups, requested.selections, requested.notes)
        has_soup = not direct_service and getattr(source, "soup_first", False)
        unit_price = Decimal(str(source.price)) + extra
        if unit_price * requested.quantity > Decimal("99999999.99"):
            raise HTTPException(400, "El importe supera el límite permitido.")
        item = OrderItem(
            order_id=order.id,
            dispatch_id=dispatch_id,
            waiter_managed=direct_service,
            preparation_minutes=0 if direct_service else source.preparation_time,
            soup_status="PENDING" if has_soup else None,
            soup_preparation_minutes=source.soup_preparation_time if has_soup else None,
            soup_auto_ready=source.soup_auto_ready if has_soup else None,
            soup_name=selected_soup(groups, requested.selections) if has_soup else None,
            product_id=product_id,
            dish_id=dish_id,
            quantity=requested.quantity,
            unit_price=unit_price,
            total=unit_price * requested.quantity,
            notes=notes,
            status="READY" if direct_service and not prepayment_required else "PENDING"
        )

        db.add(item)
        db.flush()

        if direct_service:
            continue  # El mesero prepara la bebida; nunca se crea una cola de cocina.

        if station_key not in batches and not prepayment_required:
            batch = (
                db.query(OrderBatch)
                .filter(
                    OrderBatch.order_id == order.id,
                    OrderBatch.station_id == station_id
                )
                .first()
            )

            if batch is None:
                batch = OrderBatch(
                    order_id=order.id,
                    station_id=station_id,
                    status="PENDING"
                )
                db.add(batch)
                db.flush()
                db.add(KitchenTicket(
                    batch_id=batch.id,
                    station_id=station_id,
                    status="WAITING"
                ))
            else:
                batch.status = "PENDING"
                ticket = db.query(KitchenTicket).filter(KitchenTicket.batch_id == batch.id).first()
                if ticket:
                    ticket.status = "WAITING"
                else:
                    db.add(KitchenTicket(
                        batch_id=batch.id,
                        station_id=station_id,
                        status="WAITING"
                    ))

            batches[station_key] = batch
            station_names[station_key] = source.station.name if source.station else "Cocina"

        if not prepayment_required:
            db.add(KitchenQueue(
                station_id=station_id,
                order_item_id=item.id,
                status="WAITING"
            ))

    # ======================================================
    # 9. GUARDAR TODO
    # ======================================================

    db.commit()
    db.refresh(order)

    # ======================================================
    # 10. RESPUESTA
    # ======================================================

    return {
        "message": (
            "Comanda creada. Esta mesa requiere pago anticipado; lleva la comanda a Caja para autorizar la preparación."
            if prepayment_required
            else "Pedido agregado correctamente a la comanda."
        ),

        "order_id": str(order.id),

        "session_id": str(session.id),

        "table_id": str(session.table_id),

        "stations": [
            {
                "id": str(batch.station_id),
                "name": station_names.get(
                    str(batch.station_id),
                    "Cocina"
                )
            }
            for batch in batches.values()
        ],

        "status": order.status,

        "prepayment_required": prepayment_required,

        "payment_pending": prepayment_required,

        # Solo se entrega al mesero para imprimirlo en la comanda.
        "confirmation_code": order.confirmation_code if prepayment_required else None
    }

def _new_comanda_confirmation_code(db: Session) -> str:
    """Genera un código numérico de 6 dígitos para una comanda pendiente."""
    for _ in range(20):
        code = f"{secrets.randbelow(1_000_000):06d}"
        exists = db.query(Order.id).filter(
            Order.confirmation_code == code,
            Order.status == "PENDING_PAYMENT"
        ).first()
        if not exists:
            return code
    raise HTTPException(500, "No fue posible generar el código de la comanda.")


# ==========================================================
# PEDIDOS ACTIVOS
# ==========================================================

@router.get("/orders/active")
def active_waiter_orders(

    db: Session = Depends(get_db),

    current_user=Depends(
        get_current_user
    ),
):

    rows = (

        db.query(
            Order,
            RestaurantSession,
            Table
        )

        .join(
            RestaurantSession,
            RestaurantSession.id == Order.session_id
        )

        .join(
            Table,
            Table.id == RestaurantSession.table_id
        )

        .filter(

            RestaurantSession.waiter_id
            == current_user.id,

            RestaurantSession.status
            == "OPEN",

            Order.status.in_(
                [
                    "OPEN",
                    "PREPARING",
                    "READY",
                    "SERVED",
                    "PENDING_PAYMENT"
                ]
            )
        )

        .order_by(
            Order.created_at.desc()
        )

        .all()
    )

    result = []

    for order, session, table in rows:

        items = (

            db.query(OrderItem)

            .options(

                joinedload(
                    OrderItem.dish
                ),

                joinedload(
                    OrderItem.product
                )
            )

            .filter(
                OrderItem.order_id
                == order.id
            )

            .order_by(
                OrderItem.id.asc()
            )

            .all()
        )

        serialized_items = []

        for item in items:

            source = (
                item.dish
                or
                item.product
            )

            serialized_items.append({

                "id": str(
                    item.id
                ),

                "product_id": str(item.product_id) if item.product_id else None,
                "dish_id": str(item.dish_id) if item.dish_id else None,

                "name": (
                    source.name
                    if source
                    else "Producto"
                ),

                "quantity": item.quantity,

                "notes": item.notes,
                "waiter_managed": waiter_managed(item),
                "soup_status": item.soup_status,
                "soup_name": item.soup_name,
                "soup_ready_method": item.soup_ready_method,
                "soup_preparation_minutes": item.soup_preparation_minutes,

                "status": item.status,

                "unit_price": float(
                    item.unit_price
                ),

                "total": float(
                    item.total
                )
            })

        total = sum(
            float(item.total or 0)
            for item in items
        )

        all_ready = (
            bool(items)
            and all(
                item.status == "READY"
                for item in items
            )
        )

        has_preparing = any(
            item.status in (
                "PENDING",
                "PREPARING"
            )
            for item in items
        )

        # ==================================================
        # CALCULAR ESTADO REAL
        # ==================================================

        if order.status == "PENDING_PAYMENT":
            order_status = "PENDING_PAYMENT"
        elif order.served_at:

            order_status = "SERVED"

        elif all_ready:

            order_status = "READY"

        elif has_preparing:

            order_status = "PREPARING"

        else:

            order_status = order.status

        # ==================================================
        # TIEMPO DE SESIÓN
        # ==================================================

        session_opened_at = (
            session.opened_at
        )

        result.append({

            "id": str(
                order.id
            ),

            "session_id": str(
                session.id
            ),

            "table_id": table.id,

            "table_number": table.number,

            "table_name": table.name,

            "prepayment_required": bool(table.prepayment_required),

            "comanda_print_priority": table.comanda_print_priority or 2,

            "payment_pending": order.status == "PENDING_PAYMENT",

            "confirmation_code": order.confirmation_code if table.prepayment_required else None,

            "status": order_status,

            "created_at": order.created_at,

            "closed_at": order.closed_at,

            "served_at": order.served_at,

            "session_opened_at": (
                session_opened_at
            ),

            "total": total,

            "items": serialized_items
        })

    return result


# ==========================================================
# ENTREGAR PEDIDO
# ==========================================================

@router.patch("/orders/{order_id}/items/{item_id}/serve")
def serve_order_item(
    order_id: str,
    item_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Entrega un plato confirmado o una bebida disponible directamente."""
    order = (
        db.query(Order)
        .join(RestaurantSession, RestaurantSession.id == Order.session_id)
        .filter(
            Order.id == order_id,
            RestaurantSession.waiter_id == current_user.id,
            RestaurantSession.status == "OPEN"
        ).first()
    )
    if not order:
        raise HTTPException(404, "No se encontró el pedido.")

    item = db.query(OrderItem).filter(
        OrderItem.id == item_id,
        OrderItem.order_id == order.id
    ).first()
    if not item:
        raise HTTPException(404, "Producto de la comanda no encontrado.")
    if item.status == "SERVED":
        return {"message": "Producto ya entregado.", "item_id": str(item.id), "status": "SERVED"}
    if order.status == "PENDING_PAYMENT":
        raise HTTPException(409, "Caja todavía no ha autorizado el pedido.")
    if order.status in ("CANCELLED", "CLOSED"):
        raise HTTPException(409, "El pedido ya está cerrado o cancelado.")
    if item.soup_status and item.soup_status != "SERVED":
        raise HTTPException(409, "Entrega la sopa antes del plato fuerte.")
    direct_service = waiter_managed(item)
    if item.status != "READY" and not (direct_service and item.status in ("PENDING", "PREPARING")):
        raise HTTPException(400, "Este producto todavía no está listo en cocina.")

    item.status = "SERVED"

    # La salida de cocina la da el mesero. Cuando confirma que este
    # producto ya fue entregado, la estación deja de mostrarlo y queda
    # bloqueado para nuevas acciones de cocina.
    queues = db.query(KitchenQueue).filter(
        KitchenQueue.order_item_id == item.id,
        KitchenQueue.status.in_(["READY", "WAITING", "PREPARING"] if direct_service else ["READY"])
    ).all()
    for queue in queues:
        queue.status = "CLOSED"
        if not queue.finished_at:
            queue.finished_at = datetime.utcnow()

    db.commit()
    return {"message": "Producto entregado y cerrado en la estación.", "item_id": str(item.id), "status": "SERVED"}


@router.patch("/orders/{order_id}/serve")
def serve_order(
    order_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Confirma que toda la comanda ya fue entregada. No entrega productos por sí sola."""
    order = (
        db.query(Order)
        .join(RestaurantSession, RestaurantSession.id == Order.session_id)
        .filter(
            Order.id == order_id,
            RestaurantSession.waiter_id == current_user.id,
            RestaurantSession.status == "OPEN"
        ).first()
    )
    if not order:
        raise HTTPException(404, "No se encontró el pedido.")
    items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
    items = [item for item in items if item.status != "CANCELLED"]
    if not items:
        raise HTTPException(400, "El pedido no tiene productos.")
    pending = [item for item in items if item.status != "SERVED"]
    if pending:
        raise HTTPException(400, "Entrega primero todos los productos listos y luego confirma la entrega total.")

    served_at = datetime.now(timezone.utc)
    order.status = "SERVED"
    order.served_at = served_at

    # La confirmación del mesero es la salida definitiva de las estaciones.
    # Cocina ya marcó LISTO; aquí se cierra la cola para que no vuelva a tocarse.
    order_item_ids = [item.id for item in items]
    queues = db.query(KitchenQueue).filter(
        KitchenQueue.order_item_id.in_(order_item_ids),
        KitchenQueue.status == "READY"
    ).all()
    for queue in queues:
        queue.status = "CLOSED"

    db.commit()
    db.refresh(order)
    return {"message": "Toda la comanda fue entregada correctamente.", "order_id": str(order.id), "status": "SERVED", "served_at": order.served_at}


# ==========================================================
# CERRAR / LIBERAR MESA
# ==========================================================

@router.patch("/sessions/{session_id}/clean")
def mark_table_clean(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """El mesero solo marca la mesa como LIMPIA. Nunca la libera."""

    # La autorización de pago pertenece a Caja.
    # El mesero puede marcar como limpia cualquier mesa pagada que esté
    # atendiendo; NO puede liberarla. La liberación sigue siendo exclusiva
    # de Caja. No exigimos que el waiter_id coincida porque el panel de
    # mesas muestra las mesas del salón y una mesa puede ser atendida por
    # otro mesero durante el servicio.
    session = (
        db.query(RestaurantSession)
        .options(joinedload(RestaurantSession.table))
        .filter(
            RestaurantSession.id == session_id,
            RestaurantSession.status.in_(["OPEN", "PAID"])
        )
        .first()
    )

    if not session:
        raise HTTPException(
            status_code=404,
            detail="La mesa no está activa o el pago aún no fue autorizado por Caja."
        )

    prepayment_required = bool(
        session.table and session.table.prepayment_required
    )

    # En pago anticipado Caja registra el pago, pero la sesión continúa
    # en OPEN para que cocina y mesero puedan completar la atención.
    # Por eso aquí verificamos que exista un pago y que no queden
    # comandas esperando pago antes de permitir la liberación.
    if prepayment_required and session.status == "OPEN":
        has_payment = db.query(CashPayment.id).filter(
            CashPayment.session_id == session.id
        ).first() is not None
        pending_payment = db.query(Order.id).filter(
            Order.session_id == session.id,
            Order.status == "PENDING_PAYMENT"
        ).first() is not None
        if not has_payment or pending_payment:
            raise HTTPException(
                status_code=400,
                detail="Caja todavía no ha confirmado el pago anticipado de esta mesa."
            )
    # Para una mesa normal, el mesero puede marcarla como limpia después
    # de 30 minutos comiendo y cuando todos los pedidos ya fueron entregados.
    # El pago NO bloquea la limpieza: Caja sigue siendo quien libera la mesa.
    if not prepayment_required:
        # Reconciliar primero los estados históricos para que una entrega real
        # no siga bloqueando al mesero por un served_at que quedó vacío.
        sync_fully_served_orders(db, session.id)
        pending_delivery = db.query(Order.id).filter(
            Order.session_id == session.id,
            Order.status != "CANCELLED",
            Order.served_at.is_(None)
        ).first()
        if pending_delivery:
            raise HTTPException(
                status_code=400,
                detail="Todavía hay pedidos por entregar. La mesa no puede marcarse como limpia."
            )

        first_served_at = (
            db.query(Order.served_at)
            .filter(
                Order.session_id == session.id,
                Order.served_at.isnot(None),
                Order.status != "CANCELLED"
            )
            .order_by(Order.served_at.asc())
            .limit(1)
            .scalar()
        )
        if not first_served_at:
            raise HTTPException(
                status_code=400,
                detail="La mesa todavía no tiene una entrega registrada."
            )

        meal_elapsed = elapsed_seconds(first_served_at)
        if meal_elapsed < MEAL_TIME_LIMIT_SECONDS:
            remaining = MEAL_TIME_LIMIT_SECONDS - meal_elapsed
            raise HTTPException(
                status_code=400,
                detail=f"La limpieza se habilita después de 30 minutos de comida. Faltan aproximadamente {remaining // 60} min y {remaining % 60} s."
            )

    # El mesero marca la mesa como limpia, pero NUNCA la libera.
    # Caja continúa siendo la autoridad final.
    session.status = "CLEAN"
    message = "Mesa marcada como limpia. Caja puede liberarla."
    response_status = "CLEAN"

    db.commit()
    db.refresh(session)

    return {
        "message": message,
        "session_id": str(session.id),
        "table_id": session.table_id,
        "status": response_status
    }


# Ruta antigua: se conserva para evitar errores de clientes antiguos, pero
# deliberadamente ya no permite que el mesero libere la mesa.
@router.patch("/sessions/{session_id}/close")
def waiter_close_disabled(
    session_id: str,
    current_user=Depends(get_current_user),
):
    raise HTTPException(
        status_code=403,
        detail="El mesero no puede liberar la mesa. Debe marcarla como limpia; Caja realiza la liberación."
    )


# ==========================================================
# HISTORIAL DE PEDIDOS
# ==========================================================

@router.get("/orders/history")
def waiter_order_history(

    db: Session = Depends(get_db),

    current_user=Depends(
        get_current_user
    ),
):

    rows = (

        db.query(
            Order,
            RestaurantSession,
            Table
        )

        .join(
            RestaurantSession,
            RestaurantSession.id == Order.session_id
        )

        .join(
            Table,
            Table.id == RestaurantSession.table_id
        )

        .filter(

            RestaurantSession.waiter_id
            == current_user.id,

            Order.status.in_(
                [
                    "SERVED",
                    "CLOSED"
                ]
            )
        )

        .order_by(
            Order.created_at.desc()
        )

        .all()
    )

    result = []

    for order, session, table in rows:

        items = (

            db.query(OrderItem)

            .options(

                joinedload(
                    OrderItem.dish
                ),

                joinedload(
                    OrderItem.product
                )
            )

            .filter(
                OrderItem.order_id
                == order.id
            )

            .all()
        )

        total = sum(
            float(item.total or 0)
            for item in items
        )

        result.append({

            "id": str(
                order.id
            ),

            "session_id": str(
                session.id
            ),

            "table_id": table.id,

            "table_number": table.number,

            "table_name": table.name,

            "status": order.status,

            "created_at": order.created_at,

            "served_at": order.served_at,

            "closed_at": order.closed_at,

            "total": total,

            "items": [

                {

                    "id": str(
                        item.id
                    ),

                    "name": (
                        item.dish.name
                        if item.dish
                        else (
                            item.product.name
                            if item.product
                            else "Producto"
                        )
                    ),

                    "quantity": item.quantity,

                    "unit_price": float(
                        item.unit_price
                    ),

                    "total": float(
                        item.total
                    ),

                    "notes": item.notes
                }

                for item in items
            ]
        })

    return result

def _owned_item(db, user, order_id, item_id):
    order = db.query(Order).join(RestaurantSession, RestaurantSession.id == Order.session_id).filter(
        Order.id == order_id, RestaurantSession.waiter_id == user.id, RestaurantSession.status == "OPEN"
    ).first()
    if not order:
        raise HTTPException(404, "Comanda no encontrada.")
    if order.status in ("PENDING_PAYMENT", "CANCELLED", "CLOSED"):
        raise HTTPException(409, "La comanda no está autorizada.")
    item = db.query(OrderItem).filter(OrderItem.id == item_id, OrderItem.order_id == order.id).with_for_update().first()
    if not item:
        raise HTTPException(404, "Producto no encontrado.")
    return item

@router.patch("/orders/{order_id}/items/{item_id}/ready")
def ready_beverage(order_id: str, item_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    item = _owned_item(db, current_user, order_id, item_id)
    if not waiter_managed(item):
        raise HTTPException(403, "Solo cocina puede marcar este plato listo.")
    if item.status not in ("PENDING", "PREPARING", "READY"):
        raise HTTPException(409, "El producto ya fue resuelto.")
    item.status = "READY"
    for queue in db.query(KitchenQueue).filter(KitchenQueue.order_item_id == item.id, KitchenQueue.status.in_(["WAITING", "PREPARING"])).all():
        queue.status = "READY"
        queue.finished_at = datetime.utcnow()
    db.commit()
    return {"status": item.status}

@router.patch("/orders/{order_id}/items/{item_id}/serve-soup")
def serve_soup(order_id: str, item_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    item = _owned_item(db, current_user, order_id, item_id)
    if item.soup_status not in ("READY", "SERVED"):
        raise HTTPException(409, "La sopa aún no está lista.")
    item.soup_status = "SERVED"
    db.commit()
    return {"soup_status": "SERVED"}
