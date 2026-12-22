import uuid

from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.modules.categories.model import Category

from .model import Dish
from .repository import DishRepository
from .schemas import DishCreate


class DishService:

    def __init__(self):

        self.repository = DishRepository()


    # ======================================================
    # CREAR
    # ======================================================

    def create(
        self,
        db: Session,
        data: DishCreate
    ):

        category = db.query(Category).filter(
            Category.id == data.category_id,
            Category.active == True
        ).first()

        if not category:

            raise HTTPException(
                400,
                "La categoría no existe o está inactiva."
            )


        dish = Dish(

            id=uuid.uuid4(),

            name=data.name,

            price=data.price,

            category_id=data.category_id,

            station_id=data.station_id,

            preparation_time=data.preparation_time,

            portion=data.portion,

            image=data.image,

            featured=data.featured,

            available=data.available,

            customization=[g.model_dump() for g in data.customization],
            soup_first=data.soup_first,
            soup_preparation_time=data.soup_preparation_time,
            soup_auto_ready=data.soup_auto_ready,
            active=True

        )


        return self.repository.create(
            db,
            dish
        )


    # ======================================================
    # LISTAR
    # ======================================================

    def list(
        self,
        db: Session
    ):

        dishes = self.repository.list(db)

        result = []


        for dish in dishes:

            result.append({

                "id": dish.id,

                "name": dish.name,

                "price": dish.price,

                "category_id": dish.category_id,

                "station_id": dish.station_id,

                "preparation_time": dish.preparation_time,

                "portion": dish.portion,

                "image": dish.image,

                "featured": dish.featured,

                "available": dish.available,

                "active": dish.active,
                "customization": dish.customization,
                "soup_first": dish.soup_first,
                "soup_preparation_time": dish.soup_preparation_time,
                "soup_auto_ready": dish.soup_auto_ready,

                "category_name": (
                    dish.category.name
                    if dish.category
                    else None
                ),

                "station_name": (
                    dish.station.name
                    if dish.station
                    else None
                )

            })


        return result


    # ======================================================
    # OBTENER
    # ======================================================

    def get(
        self,
        db: Session,
        dish_id
    ):

        return self.repository.get(
            db,
            dish_id
        )


    # ======================================================
    # ACTUALIZAR
    # ======================================================

    def update(
        self,
        db: Session,
        dish_id,
        data: DishCreate
    ):

        dish = self.repository.get(
            db,
            dish_id
        )


        if not dish:

            return None


        category = db.query(Category).filter(
            Category.id == data.category_id,
            Category.active == True
        ).first()


        if not category:

            raise HTTPException(
                400,
                "La categoría no existe o está inactiva."
            )


        dish.name = data.name

        dish.price = data.price

        dish.category_id = data.category_id

        dish.station_id = data.station_id

        dish.preparation_time = data.preparation_time

        dish.portion = data.portion

        dish.image = data.image

        dish.featured = data.featured

        dish.available = data.available
        # Older clients may edit ordinary fields without touching configuration.
        if "customization" in data.model_fields_set:
            dish.customization = [g.model_dump() for g in data.customization]
        if "soup_first" in data.model_fields_set:
            dish.soup_first = data.soup_first
        if "soup_preparation_time" in data.model_fields_set:
            dish.soup_preparation_time = data.soup_preparation_time
        if "soup_auto_ready" in data.model_fields_set:
            dish.soup_auto_ready = data.soup_auto_ready


        return self.repository.update(
            db,
            dish
        )


    # ======================================================
    # ELIMINAR
    # ======================================================

    def delete(
        self,
        db: Session,
        dish_id
    ):

        dish = self.repository.get(
            db,
            dish_id
        )


        if not dish:

            return None


        return self.repository.delete(
            db,
            dish
        )