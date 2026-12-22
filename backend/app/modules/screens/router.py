from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from .model import Screen
from .schemas import ScreenCreate, ScreenResponse
router = APIRouter(prefix="/api/screens", tags=["Screens"])
@router.get("/", response_model=list[ScreenResponse])
def list_screens(db: Session = Depends(get_db)):
    return db.query(Screen).order_by(Screen.name.asc()).all()
@router.post("/", response_model=ScreenResponse)
def create_screen(data: ScreenCreate, db: Session = Depends(get_db)):
    if db.query(Screen).filter(Screen.code == data.code).first():
        raise HTTPException(400, "El código de pantalla ya existe")
    screen = Screen(**data.model_dump()); db.add(screen); db.commit(); db.refresh(screen); return screen


@router.post("/ensure/{station_id}")
def ensure_station_screen(station_id: str, db: Session = Depends(get_db)):
    from app.modules.stations.model import Station
    station = db.query(Station).filter(Station.id == station_id, Station.active == True).first()
    if not station:
        raise HTTPException(404, "Estación no encontrada")
    existing = db.query(Screen).filter(Screen.station_id == station.id, Screen.active == True).order_by(Screen.name.asc()).first()
    if existing:
        return {"code": existing.code, "name": existing.name, "station_id": str(station.id), "created": False}
    base = "TV-" + "".join(ch if ch.isalnum() else "-" for ch in station.name.upper()).strip("-")
    code = base
    n = 1
    while db.query(Screen).filter(Screen.code == code).first():
        n += 1
        code = f"{base}-{n:02d}"
    screen = Screen(station_id=station.id, name=f"Pantalla {station.name}", code=code, active=True)
    db.add(screen); db.commit(); db.refresh(screen)
    return {"code": screen.code, "name": screen.name, "station_id": str(station.id), "created": True}



@router.get("/by-station/{station_id}/queue")
def station_queue(station_id: str, db: Session = Depends(get_db)):
    """Cola de cocina independiente de la pantalla física.

    La estación seleccionada es la autoridad; una pantalla solo representa
    esa estación y nunca cambia la ruta de los platos.
    """
    from app.modules.stations.model import Station
    from app.modules.kitchen_queue.model import KitchenQueue
    from app.modules.order_items.model import OrderItem
    from sqlalchemy.orm import joinedload

    station = db.query(Station).filter(Station.id == station_id, Station.active == True).first()
    if not station:
        raise HTTPException(404, "Estación no encontrada")

    screen = (db.query(Screen)
              .filter(Screen.station_id == station.id, Screen.active == True)
              .order_by(Screen.name.asc()).first())

    result = _station_items(db, station.id)

    if screen:
        screen.last_seen_at = datetime.utcnow()
        db.commit()

    return {"screen": screen.name if screen else station.name,
            "screen_code": screen.code if screen else None,
            "station_id": str(station.id),
            "station_name": station.name,
            "items": result}


@router.post("/{code}/heartbeat")
def heartbeat(code: str, db: Session = Depends(get_db)):
    screen = db.query(Screen).filter(Screen.code == code, Screen.active == True).first()
    if not screen: raise HTTPException(404, "Pantalla no encontrada")
    screen.last_seen_at = datetime.utcnow(); db.commit()
    return {"ok": True}

@router.get("/{code}/queue")
def screen_queue(code: str, db: Session = Depends(get_db)):
    from app.modules.kitchen_queue.model import KitchenQueue
    from app.modules.order_items.model import OrderItem
    from sqlalchemy.orm import joinedload
    screen = db.query(Screen).filter(Screen.code == code, Screen.active == True).first()
    if not screen: raise HTTPException(404, "Pantalla no encontrada")
    screen.last_seen_at = datetime.utcnow()
    result = _station_items(db, screen.station_id)
    db.commit()
    return {"screen": screen.name, "station_id": str(screen.station_id), "items": result}


def _station_items(db, station_id):
    from app.modules.kitchen_queue.model import KitchenQueue
    from app.modules.order_items.model import OrderItem
    from app.modules.orders.model import Order
    from app.modules.sessions.model import Session as RestaurantSession
    from app.modules.tables.model import Table
    from app.modules.waiter.workflow import waiter_managed, preparation_minutes, soup_minutes, soup_automatic
    from sqlalchemy.orm import joinedload
    from sqlalchemy import or_, and_

    rows = (db.query(KitchenQueue, Table.number)
            .join(OrderItem, OrderItem.id == KitchenQueue.order_item_id)
            .join(Order, Order.id == OrderItem.order_id)
            .outerjoin(RestaurantSession, RestaurantSession.id == Order.session_id)
            .outerjoin(Table, Table.id == RestaurantSession.table_id)
            .filter(KitchenQueue.station_id == station_id,
                    KitchenQueue.status.in_(["WAITING", "PREPARING"]),
                    OrderItem.status.in_(["PENDING", "PREPARING"]),
                    Order.status.in_(["OPEN", "PREPARING", "READY", "PENDING_PAYMENT"]),
                    Order.served_at.is_(None),
                    or_(RestaurantSession.status == "OPEN", and_(Order.session_id.is_(None), Order.order_type.in_(["ONLINE", "DOMICILIO"]))))
            .options(joinedload(KitchenQueue.order_item).joinedload(OrderItem.dish),
                     joinedload(KitchenQueue.order_item).joinedload(OrderItem.product))
            .order_by(KitchenQueue.created_at.asc(), KitchenQueue.id.asc()).all())
    result = []
    for q, table in rows:
        item = q.order_item
        if table is not None and waiter_managed(item):
            continue
        source = item.dish or item.product
        result.append({
            "id": str(q.id), "name": source.name if source else "Producto",
            "quantity": item.quantity, "status": q.status, "created_at": q.created_at,
            "started_at": q.started_at, "finished_at": q.finished_at,
            "preparation_time": preparation_minutes(item), "order_id": str(item.order_id),
            "dispatch_id": str(item.dispatch_id) if item.dispatch_id else None,
            "notes": item.notes, "soup_status": item.soup_status, "table": table,
            "soup_name": item.soup_name, "soup_preparation_time": soup_minutes(item) if item.soup_status else None,
            "soup_auto_ready": soup_automatic(item) if item.soup_status else False, "soup_ready_method": item.soup_ready_method,
        })
    return result
