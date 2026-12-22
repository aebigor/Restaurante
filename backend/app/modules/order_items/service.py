from sqlalchemy.orm import Session
from fastapi import HTTPException
from .repository import OrderItemRepository
from .model import OrderItem
from app.modules.products.model import Product
from app.modules.dishes.model import Dish
from app.modules.order_batches.service import OrderBatchService
from app.modules.kitchen_queue.model import KitchenQueue
from app.modules.orders.model import Order
from app.modules.waiter.workflow import is_beverage

repository = OrderItemRepository()
batch_service = OrderBatchService()

class OrderItemService:
    def create(self, db: Session, data):
        if not data.dish_id and not data.product_id:
            raise HTTPException(400, "Debe seleccionar un plato")
        dish = db.query(Dish).filter(Dish.id == data.dish_id).first() if data.dish_id else None
        product = db.query(Product).filter(Product.id == data.product_id).first() if data.product_id else None
        if data.dish_id and not dish:
            raise HTTPException(404, "Plato no encontrado")
        if data.product_id and not product:
            raise HTTPException(404, "Producto no encontrado")
        source = dish or product
        station_id = source.station_id
        price = source.price
        order = db.query(Order).filter(Order.id == data.order_id).first()
        if not order:
            raise HTTPException(404, "Pedido no encontrado.")
        if is_beverage(source) and order.session_id is not None:
            item = OrderItem(order_id=data.order_id, product_id=data.product_id, dish_id=data.dish_id,
                             quantity=data.quantity, unit_price=price, total=price * data.quantity, notes=data.notes,
                             waiter_managed=True, preparation_minutes=0,
                             status="PENDING" if order.status == "PENDING_PAYMENT" else "READY")
            repository.create(db, item)
            return {"message": "Bebida disponible para el mesero", "batch": None, "queue": None, "item": str(item.id)}
        if not station_id:
            raise HTTPException(400, "Este producto no tiene estación de preparación.")
        batch = batch_service.get_or_create(db, data.order_id, station_id)
        item = OrderItem(order_id=data.order_id, product_id=data.product_id, dish_id=data.dish_id, quantity=data.quantity, unit_price=price, total=price * data.quantity, notes=data.notes)
        repository.create(db, item)
        queue = KitchenQueue(station_id=station_id, order_item_id=item.id)
        db.add(queue); db.commit(); db.refresh(item)
        return {"message": "Producto agregado", "batch": str(batch.id), "queue": str(queue.id), "item": str(item.id)}
    def list(self, db: Session):
        return repository.get_all(db)
