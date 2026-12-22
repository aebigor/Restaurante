"""Read-only queries; weekly receipts and full closed shifts are separate bases."""
from collections import defaultdict
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from app.modules.cashier.model import CashPayment, CashRegister, CashRegisterMovement
from app.modules.sessions.model import Session as RestaurantSession
from .report import (week_bounds, in_window, serialize_payment, serialize_movement, closure_summary,
                     totals, daily_summary, summarize_methods, sum_withdrawals)


def payments_query(db):
    return db.query(CashPayment).options(
        joinedload(CashPayment.session).joinedload(RestaurantSession.table),
        joinedload(CashPayment.order), joinedload(CashPayment.cashier), joinedload(CashPayment.cash_register)
    )


def movements_query(db):
    return db.query(CashRegisterMovement).options(joinedload(CashRegisterMovement.cashier))


def registers_query(db):
    return db.query(CashRegister).options(
        joinedload(CashRegister.opened_by_user), joinedload(CashRegister.closing_amount_edited_by_user)
    )


def load_week(db, day=None):
    monday, sunday, start, end = week_bounds(day)
    registers = registers_query(db).filter(
        CashRegister.status == "CLOSED", CashRegister.closed_at >= start, CashRegister.closed_at < end
    ).order_by(CashRegister.closed_at.asc(), CashRegister.id.asc()).all()
    ids = [r.id for r in registers]
    payments_filter = (CashPayment.paid_at >= start) & (CashPayment.paid_at < end)
    movements_filter = (CashRegisterMovement.created_at >= start) & (CashRegisterMovement.created_at < end)
    if ids:
        payments_filter = or_(payments_filter, CashPayment.cash_register_id.in_(ids))
        movements_filter = or_(movements_filter, CashRegisterMovement.cash_register_id.in_(ids))
    raw_payments = payments_query(db).filter(payments_filter).order_by(CashPayment.paid_at.asc(), CashPayment.id.asc()).all()
    raw_movements = movements_query(db).filter(movements_filter).order_by(CashRegisterMovement.created_at.asc(), CashRegisterMovement.id.asc()).all()
    payments = [serialize_payment(p) for p in raw_payments]
    movements = [serialize_movement(m) for m in raw_movements]
    weekly = [p for p in payments if in_window(p["paid_at"], start, end)]
    weekly_movements = [m for m in movements if in_window(m["created_at"], start, end)]
    id_set = {str(r.id) for r in registers}
    by_register = defaultdict(list)
    weekly_by_register = defaultdict(list)
    movement_by_register = defaultdict(list)
    for p in payments:
        by_register[p["register_id"]].append(p)
    for p in weekly:
        weekly_by_register[p["register_id"]].append(p)
    for m in movements:
        movement_by_register[m["register_id"]].append(m)
    closures = [
        closure_summary(r, by_register[str(r.id)], movement_by_register[str(r.id)], weekly_by_register[str(r.id)])
        for r in registers
    ]
    return {
        "start": monday, "end": sunday, "timezone": "America/Bogota",
        "totals": totals(weekly), "days": daily_summary(weekly, monday),
        "methods": summarize_methods(weekly), "payments": weekly,
        "movements": weekly_movements, "withdrawals": sum_withdrawals(weekly_movements),
        "closures": closures,
        "closure_payments": [dict(p, in_week=in_window(p["paid_at"], start, end)) for p in payments if p["register_id"] in id_set],
        "closure_movements": [dict(m, in_week=in_window(m["created_at"], start, end)) for m in movements if m["register_id"] in id_set],
    }


def load_closure(db, register_id, day=None):
    register = registers_query(db).filter(CashRegister.id == register_id, CashRegister.status == "CLOSED").first()
    if register is None:
        return None
    monday, sunday, start, end = week_bounds(day)
    payments = [serialize_payment(p) for p in payments_query(db).filter(
        CashPayment.cash_register_id == register_id
    ).order_by(CashPayment.paid_at.asc(), CashPayment.id.asc()).all()]
    movements = [serialize_movement(m) for m in movements_query(db).filter(
        CashRegisterMovement.cash_register_id == register_id
    ).order_by(CashRegisterMovement.created_at.asc(), CashRegisterMovement.id.asc()).all()]
    week_payments = [p for p in payments if in_window(p["paid_at"], start, end)]
    return {"start": monday, "end": sunday, "closure": closure_summary(register, payments, movements, week_payments),
            "payments": payments, "movements": movements}
