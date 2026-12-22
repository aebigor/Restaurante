from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DishOption(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    extra: int = Field(default=0, ge=0, le=1000000)


class DishOptionGroup(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    required: bool = False
    multiple: bool = False
    options: list[DishOption] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def unique_options(self):
        if len({o.name.strip().casefold() for o in self.options}) != len(self.options):
            raise ValueError("Las opciones del grupo deben ser únicas.")
        return self



# ==========================================================
# CREAR PLATO
# ==========================================================

class DishCreate(BaseModel):

    name: str

    price: Decimal

    category_id: UUID

    station_id: UUID

    preparation_time: int = 10

    portion: str | None = "1 porción"

    image: str | None = None

    featured: bool = False

    available: bool = True

    customization: list[DishOptionGroup] = Field(default_factory=list, max_length=12)
    soup_first: bool = False
    soup_preparation_time: int = Field(default=2, ge=1, le=999)
    soup_auto_ready: bool = True

    @model_validator(mode="after")
    def unique_groups(self):
        if self.soup_first and sum(g.name.strip().casefold() in ("sopa", "sopas", "tipo de sopa") for g in self.customization)>1:
            raise ValueError("Usa un único grupo de tipo Sopa.")
        if len({g.name.strip().casefold() for g in self.customization}) != len(self.customization):
            raise ValueError("Los grupos deben tener nombres únicos.")
        return self


# ==========================================================
# RESPUESTA
# ==========================================================

class DishResponse(BaseModel):

    id: UUID

    name: str

    price: Decimal

    category_id: UUID

    station_id: UUID

    preparation_time: int

    portion: str | None

    image: str | None

    featured: bool

    available: bool

    active: bool
    customization: list[DishOptionGroup] = Field(default_factory=list)
    soup_first: bool = False
    soup_preparation_time: int = Field(default=2, ge=1, le=999)
    soup_auto_ready: bool = True

    # ------------------------------------------------------
    # INFORMACIÓN PARA MOSTRAR EN EL DASHBOARD
    # ------------------------------------------------------

    category_name: str | None = None

    station_name: str | None = None

    model_config = ConfigDict(
        from_attributes=True
    )