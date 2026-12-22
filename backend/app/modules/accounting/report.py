"""Pure reporting rules for a cash-basis restaurant ledger (COP)."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

BOGOTA = timezone(timedelta(hours=-5), name="America/Bogota")
ZERO = Decimal("0.00")
METHOD_LABELS = {
    "CASH": "Efectivo", "CARD": "Tarjeta", "TRANSFER": "Transferencia",
    "TRANSFER_NEQUI": "Nequi", "TRANSFER_BANCOLOMBIA": "Bancolombia", "TRANSFER_LLAVES": "Llaves",
}


def money(value):
    return Decimal(str(value)) if value is not None else ZERO


def local_datetime(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BOGOTA)


def week_bounds(day=None):
    day = day or datetime.now(BOGOTA).date()
    monday = day - timedelta(days=day.weekday())
    end = monday + timedelta(days=7)
    return monday, end - timedelta(days=1), datetime.combine(monday, time.min, BOGOTA).astimezone(timezone.utc), datetime.combine(end, time.min, BOGOTA).astimezone(timezone.utc)


def in_window(value, start, end):
    return value is not None and start <= local_datetime(value) < end


def method_group(value):
    value = str(value or "").upper()
    if value == "CASH":
        return "cash"
    if value == "CARD":
        return "card"
    if value.startswith("TRANSFER"):
        return "transfer"
    return "other"


def totals(rows):
    result = {key: ZERO for key in ("total", "cash", "card", "transfer", "other")}
    result["count"] = 0
    for row in rows:
        amt = money(row["amount"])
        result["total"] += amt
        result[method_group(row.get("method"))] += amt
        result["count"] += 1
    return result


def serialize_payment(p):
    session = p.session
    order = p.order
    return {
        "id": str(p.id), "register_id": str(p.cash_register_id),
        "register_status": p.cash_register.status if p.cash_register else None,
        "session_id": str(p.session_id) if p.session_id else None,
        "order_id": str(p.order_id) if p.order_id else None,
        "channel": ("Para llevar" if session.takeaway else "Mesa") if session else {"ONLINE": "Online", "DOMICILIO": "Domicilio"}.get(getattr(order, "order_type", None), "Otro"),
        "table": session.table.number if session and session.table else None,
        "cashier": p.cashier.full_name if p.cashier else None,
        "paid_at": local_datetime(p.paid_at),
        "method": p.method or "OTHER", "method_label": METHOD_LABELS.get(p.method, p.method or "Otro"),
        "amount": money(p.amount), "received": money(p.received_amount), "change": money(p.change_amount),
        "reference": p.reference,
    }


def serialize_movement(m):
    return {
        "id": str(m.id), "register_id": str(m.cash_register_id),
        "type": m.movement_type, "amount": money(m.amount),
        "created_at": local_datetime(m.created_at),
        "cashier": m.cashier.full_name if m.cashier else None,
        "recipient": m.recipient_name, "reason": m.reason,
    }


def sum_withdrawals(rows):
    return sum((money(row["amount"]) for row in rows if row["type"] == "WITHDRAWAL"), ZERO)


def closure_summary(register, payments, movements, week_payments):
    all_totals = totals(payments)
    in_week_totals = totals(week_payments)
    opening = money(register.opening_amount)
    withdrawals = sum_withdrawals(movements)
    expected = money(register.expected_cash) if register.expected_cash is not None else None
    counted = money(register.closing_amount) if register.closing_amount is not None else None
    difference = money(register.difference) if register.difference is not None else None
    calculated_expected = opening + all_totals["cash"] - withdrawals
    return {
        "id": str(register.id), "cashier": register.opened_by_user.full_name if register.opened_by_user else None,
        "opened_at": local_datetime(register.opened_at), "closed_at": local_datetime(register.closed_at),
        "opening_amount": opening, "withdrawals": withdrawals,
        "expected_cash": expected, "counted_cash": counted, "difference": difference,
        "computed_expected": calculated_expected,
        "reconciliation_difference": (expected - calculated_expected) if expected is not None else None,
        "edited_at": local_datetime(register.closing_amount_edited_at),
        "edited_by": register.closing_amount_edited_by_user.full_name if register.closing_amount_edited_by_user else None,
        "edit_reason": register.closing_amount_edit_reason,
        **all_totals, "week_total": in_week_totals["total"], "week_count": in_week_totals["count"],
    }


def daily_summary(rows, monday):
    by_date = defaultdict(list)
    for row in rows:
        by_date[row["paid_at"].date()].append(row)
    return [{"date": monday+timedelta(days=i), **totals(by_date[monday+timedelta(days=i)])} for i in range(7)]


def summarize_methods(rows):
    by_method = defaultdict(list)
    for row in rows:
        by_method[row["method"]].append(row)
    return [{"method": code, "label": METHOD_LABELS.get(code, code), "amount": totals(items)["total"], "count": len(items)} for code, items in sorted(by_method.items())]
