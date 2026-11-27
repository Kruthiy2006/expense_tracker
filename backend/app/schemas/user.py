from datetime import datetime

from pydantic import PositiveInt

from app.schemas.common import Currency, Money, Name, ReadSchema, UpdateSchema, WriteSchema


class UserCreate(WriteSchema):
    name: Name
    city: Name
    monthly_income: Money
    currency: Currency


class UserUpdate(UpdateSchema):
    name: Name | None = None
    city: Name | None = None
    monthly_income: Money | None = None


class UserRead(UserCreate, ReadSchema):
    id: PositiveInt
    created_at: datetime
