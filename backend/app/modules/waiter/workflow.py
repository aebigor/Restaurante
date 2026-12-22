"""Rules shared by waiter, cashier and kitchen."""
from decimal import Decimal
import unicodedata
import re
from datetime import datetime, timezone
from fastapi import HTTPException

TAKEAWAY_FEE = Decimal("1000")

def is_beverage_category_name(name):
    normalized = "".join(c for c in unicodedata.normalize("NFKD", (name or "").casefold()) if not unicodedata.combining(c))
    words = re.findall(r"[a-z]+", normalized)
    return any(word.startswith("bebida") for word in words) or normalized.strip() in {"gaseosas", "jugos", "cervezas", "refrescos", "agua", "gaseosa", "jugo", "cerveza", "refresco"}

def is_beverage(source):
    return is_beverage_category_name(getattr(getattr(source, "category", None), "name", ""))

def waiter_managed(item):
    if item.waiter_managed is not None:
        return item.waiter_managed
    return is_beverage(item.dish or item.product)

def preparation_minutes(item):
    if item.preparation_minutes is not None:
        return item.preparation_minutes
    return int(getattr(item.dish or item.product, "preparation_time", 0) or 0)

def resolve_selection(groups, selections, notes=None):
    """Validate names against current configuration and compute price on server."""
    selections = selections or {}
    if set(selections) - {g["name"] for g in groups}:
        raise HTTPException(400, "Las opciones del plato cambiaron. Actualiza el menú.")
    extra = Decimal("0")
    parts = []
    for group in groups:
        chosen = selections.get(group["name"], [])
        options = {o["name"]: o for o in group["options"]}
        if len(set(chosen)) != len(chosen) or any(o not in options for o in chosen):
            raise HTTPException(400, f"Opción inválida en {group['name']}. Actualiza el menú.")
        if (group["required"] and not chosen) or (not group["multiple"] and len(chosen) > 1):
            raise HTTPException(400, f"Selecciona una opción válida en {group['name']}.")
        if chosen:
            parts.append(f"{group['name']}: {', '.join(chosen)}")
            extra += sum((Decimal(str(options[o]["extra"])) for o in chosen), Decimal("0"))
    if notes:
        parts.append(notes.strip())
    combined = " · ".join(parts)
    if len(combined) > 300:
        raise HTTPException(400, "Las indicaciones del plato superan 300 caracteres.")
    return extra, combined or None


DEFAULT_SOUP_OPTIONS = ("Sopa de verduras", "Sopa de pasta")

def is_soup_group(name):
    return (name or "").strip().casefold() in ("sopa", "sopas", "tipo de sopa")

def effective_customization(source):
    """Add a required single-choice soup group to soup-first dishes, retaining the daily options."""
    groups = list(getattr(source, "customization", None) or [])
    if not getattr(source, "soup_first", False):
        return groups
    soup_groups = [g for g in groups if is_soup_group(g["name"])]
    if soup_groups:
        chosen = dict(soup_groups[0], required=True, multiple=False)
    else:
        chosen = {"name": "Sopa", "required": True, "multiple": False,
                  "options": [{"name": value, "extra": 0} for value in DEFAULT_SOUP_OPTIONS]}
    return [chosen] + [g for g in groups if not is_soup_group(g["name"])]

def selected_soup(groups, selections):
    for group in groups:
        if is_soup_group(group["name"]):
            return next(iter((selections or {}).get(group["name"], [])), None)
    return None

def soup_minutes(item):
    if item.soup_preparation_minutes is not None:
        return item.soup_preparation_minutes
    return int(getattr(item.dish, "soup_preparation_time", 2) or 2)

def soup_automatic(item):
    if item.soup_auto_ready is not None:
        return item.soup_auto_ready
    return bool(getattr(item.dish, "soup_auto_ready", True))

def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def soup_due(item, arrived_at, now=None):
    if item.soup_status != "PENDING" or not soup_automatic(item) or not arrived_at:
        return False
    return (utc(now or datetime.now(timezone.utc)) - utc(arrived_at)).total_seconds() >= soup_minutes(item) * 60

def release_soup(item, method, now=None):
    if item.soup_status != "PENDING":
        return False
    item.soup_status = "READY"
    item.soup_ready_at = now or datetime.now(timezone.utc)
    item.soup_ready_method = method
    return True
