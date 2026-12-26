from typing import Literal

from pydantic import BaseModel, Field

Diet = Literal['veg', 'jain', 'eggetarian', 'nonveg']
class Profile(BaseModel):
    diet: Diet = 'veg'
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = Field(default='Bengaluru', min_length=1, max_length=100)
    budget: float = Field(default=500, ge=0, le=100000)
    address: str = Field(default='', max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class Signup(Credentials):
    profile: Profile = Field(default_factory=Profile)

class CartBudget(BaseModel):
    max_total: float | None = Field(default=None, ge=0, allow_inf_nan=False)

class CartChange(CartBudget):
    restaurant_id: str
    dish_id: str
    qty: int = Field(default=1, ge=1, le=20)
    max_eta: int | None = Field(default=None, ge=0)

class Quantity(CartBudget):
    qty: int = Field(ge=0, le=20)

class SwapItem(CartBudget):
    old_dish_id: str
    restaurant_id: str
    dish_id: str
    max_eta: int | None = Field(default=None, ge=0)
class PlaceOrder(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=256)
    confirm_high_total: bool = False
