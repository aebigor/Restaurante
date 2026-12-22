from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID
from sqlalchemy.exc import IntegrityError
from app.core.dependencies import get_current_user
from app.modules.categories.model import Category
from app.modules.waiter.workflow import is_beverage_category_name
from app.modules.stations.model import Station
from app.modules.inventory.model import InventoryItem
from .inventory_recipe_service import get_recipe, save_recipe
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db

from .model import Product
from .schemas import ProductCreate, ProductResponse

router = APIRouter(prefix="/api/products", tags=["Products"])


def require_admin(user=Depends(get_current_user)):
    if not user.role or user.role.name != "Administrador":
        raise HTTPException(403, "Solo Administración puede modificar productos.")
    return user


def serialize_product(product: Product, db=None):
    return {
        "id": product.id,
        "name": product.name,
        "code": product.code,
        "description": product.description,
        "price": product.price,
        "preparation_time": product.preparation_time,
        "stock": product.stock,
        "active": product.active,
        "category_id": product.category_id,
        "station_id": product.station_id,
        "category": product.category.name if product.category else None,
        "station": "Mesero · sin estación" if is_beverage_category_name(product.category.name if product.category else "") else (product.station.name if product.station else None),
        "waiter_managed": is_beverage_category_name(product.category.name if product.category else ""),
        "inventory_recipe": [{"inventory_item_id": r.inventory_item_id, "quantity_per_sale": r.quantity_per_sale} for r in get_recipe(db, product.id)] if db is not None else [],
    }


@router.post("/", response_model=ProductResponse)
def create(data: ProductCreate, db: Session = Depends(get_db), admin=Depends(require_admin)):
    return persist_product(db, Product(), data)


@router.get("/", response_model=list[ProductResponse])
def list_products(db: Session = Depends(get_db)):
    products = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.station))
        .filter(Product.archived.is_(False))
        .order_by(Product.name.asc())
        .all()
    )
    return [serialize_product(product) for product in products]


def find_product(db, product_id, lock=False):
    query = db.query(Product).filter(Product.id == product_id, Product.archived.is_(False))
    product = (query.with_for_update() if lock else query).first()
    if not product:
        raise HTTPException(404, "Producto no encontrado.")
    return product

def persist_product(db, product, data):
    if not data.name.strip():
        raise HTTPException(400, "Ingresa el nombre del producto.")
    category = db.query(Category).filter(Category.id == data.category_id).first()
    if not category:
        raise HTTPException(404, "Categoría no encontrada.")
    direct = is_beverage_category_name(category.name)
    if not direct and (not data.station_id or not db.query(Station).filter(Station.id == data.station_id, Station.active.is_(True)).first()):
        raise HTTPException(400, "Selecciona una estación activa para este producto.")
    values = data.model_dump(exclude={"inventory_recipe"})
    if direct:
        values["station_id"] = None
        values["preparation_time"] = 0
    values["name"] = data.name.strip()
    values["code"] = (data.code or "").strip() or None
    for key, value in values.items():
        setattr(product, key, value)
    try:
        db.add(product)
        db.flush()
        if data.inventory_recipe is not None:
            save_recipe(db, product.id, data.inventory_recipe)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "El código del producto ya existe o hay datos relacionados.")
    db.refresh(product)
    return serialize_product(product, db)

@router.get("/inventory-options")
def inventory_options(db: Session = Depends(get_db), admin=Depends(require_admin)):
    return [{"id": x.id, "name": x.name, "category": x.category, "quantity": x.quantity, "unit": x.unit,
             "status": "OK" if x.quantity > x.min_quantity else "BAJO"} for x in db.query(InventoryItem).filter(InventoryItem.active.is_(True)).order_by(InventoryItem.name).all()]

@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: UUID, db: Session = Depends(get_db), admin=Depends(require_admin)):
    return serialize_product(find_product(db, product_id), db)

@router.put("/{product_id}", response_model=ProductResponse)
def update_product(product_id: UUID, data: ProductCreate, db: Session = Depends(get_db), admin=Depends(require_admin)):
    return persist_product(db, find_product(db, product_id, lock=True), data)

@router.delete("/{product_id}")
def delete_product(product_id: UUID, db: Session = Depends(get_db), admin=Depends(require_admin)):
    product = find_product(db, product_id, lock=True)
    # Archive instead of deleting historical records / financial references.
    product.active = False
    product.archived = True
    db.commit()
    return {"message": "Producto eliminado del catálogo. Se conserva su historial."}
