from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.categories.model import Category
from app.modules.stations.model import Station

from .repository import ProductRepository
from .model import Product
from app.modules.waiter.workflow import is_beverage_category_name


repository = ProductRepository()


class ProductService:
    def create(self, db: Session, data):
        category = db.query(Category).filter(Category.id == data.category_id).first()
        if not category:
            raise HTTPException(status_code=404, detail="La categoría no existe.")

        direct = is_beverage_category_name(category.name)
        station = db.query(Station).filter(Station.id == data.station_id, Station.active.is_(True)).first() if not direct else None
        if not direct and not station:
            raise HTTPException(status_code=404, detail="La estación no existe o está inactiva.")

        product = Product(
            name=data.name.strip(),
            code=data.code.strip() if data.code else None,
            description=data.description.strip() if data.description else None,
            price=data.price,
            preparation_time=0 if direct else data.preparation_time,
            stock=data.stock,
            active=data.active,
            category_id=data.category_id,
            station_id=None if direct else data.station_id,
        )
        return repository.create(db, product)

    def list(self, db: Session):
        return repository.get_all(db)
