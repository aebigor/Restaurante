"""Advance soup service at the deadline even when no kitchen TV is open."""
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.modules.kitchen_queue.model import KitchenQueue
from app.modules.order_items.model import OrderItem
from app.modules.orders.model import Order
from app.modules.sessions.model import Session as RestaurantSession
from .workflow import soup_due, release_soup


def release_due_soups(db, now=None):
    now = now or datetime.now(timezone.utc)
    # Lock the item, not the queue. Both the manual action and waiter delivery
    # serialize on this row; repeated scanner ticks cannot release it twice.
    rows = (
        db.query(OrderItem, KitchenQueue.created_at)
        .join(KitchenQueue, KitchenQueue.order_item_id == OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .join(RestaurantSession, RestaurantSession.id == Order.session_id)
        .filter(
            OrderItem.soup_status == "PENDING",
            OrderItem.status.in_(["PENDING", "PREPARING"]),
            KitchenQueue.status.in_(["WAITING", "PREPARING"]),
            Order.status.in_(["OPEN", "PREPARING", "READY"]),
            Order.served_at.is_(None),
            RestaurantSession.status == "OPEN",
        )
        .with_for_update(of=OrderItem, skip_locked=True)
        .all()
    )
    count = 0
    for item, arrived_at in rows:
        if soup_due(item, arrived_at, now):
            count += int(release_soup(item, "AUTO", now))
    db.commit()
    return count


def scan_soups():
    db = SessionLocal()
    try:
        return release_due_soups(db)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
