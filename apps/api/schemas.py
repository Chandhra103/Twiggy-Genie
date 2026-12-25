"""Pydantic request/response schemas for the Commerce API (Phase 2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Diet = Literal["veg", "nonveg", "jain", "eggetarian"]


def _normalize_allergens(values: list[str]) -> list[str]:
    """Lowercase/strip allergens and drop blanks/duplicates, keeping order."""
    result: list[str] = []
    for value in values or []:
        cleaned = str(value).strip().lower()
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


class SignupRequest(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)
    address: str | None = None
    city: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int | None = Field(default=None, ge=0)

    @field_validator("email", mode="after")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("allergens", mode="after")
    @classmethod
    def _clean_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergens(value)


class LoginRequest(BaseModel):
    email: str
    password: str

    @field_validator("email", mode="after")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class SignupResponse(BaseModel):
    user_id: int
    token: str


class LoginResponse(BaseModel):
    token: str


class EvalTokenRequest(BaseModel):
    """Body for POST /api/eval/token. All fields optional (sensible defaults)."""

    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str | None = None
    budget: int | None = Field(default=None, ge=0)

    @field_validator("allergens", mode="after")
    @classmethod
    def _clean_allergens(cls, value: list[str]) -> list[str]:
        return _normalize_allergens(value)


class EvalTokenResponse(BaseModel):
    token: str


class DishPreview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str | None = None
    price: int | None = None
    veg_type: str | None = None


class DishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str | None = None
    veg_type: str | None = None
    jain_friendly: bool
    spice_level: int | None = None
    allergens: list[str] = Field(default_factory=list)
    price: int | None = None
    prep_minutes: int | None = None
    rating: float | None = None


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str | None = None
    city: str | None = None
    cuisine: str | None = None
    rating: float | None = None
    is_open: bool
    price_band: int | None = None
    lat: float | None = None
    lng: float | None = None


class RestaurantSearchOut(RestaurantOut):
    eta_minutes: int
    dish_preview: list[DishPreview] = Field(default_factory=list)


class RestaurantInfoOut(RestaurantOut):
    description: str | None = None
    open_hours: str | None = None


class MenuOut(RestaurantInfoOut):
    """Restaurant info (flat, plus nested under ``restaurant``) with its dishes."""

    restaurant: RestaurantInfoOut
    dishes: list[DishOut]


# --------------------------------------------------------------------------- #
# Phase 3: cart / orders
# --------------------------------------------------------------------------- #
class AddToCartRequest(BaseModel):
    dish_id: str
    qty: int = Field(default=1, ge=1)


class UpdateCartItemRequest(BaseModel):
    qty: int = Field(ge=0)


class PlaceOrderRequest(BaseModel):
    # Optional at the schema level so a missing id yields our clean domain
    # 400 ("requires a valid confirmation_id") instead of a raw 422.
    confirmation_id: str | None = None


class CartItemOut(BaseModel):
    dish_id: str
    name: str | None = None
    veg_type: str | None = None
    qty: int
    unit_price: int
    line_total: int


class CartOut(BaseModel):
    cart_id: int | None = None
    user_id: int | None = None
    restaurant_id: str | None = None
    status: str = "open"
    items: list[CartItemOut] = Field(default_factory=list)
    total: int = 0


class PreviewOut(CartOut):
    eta_minutes: int | None = None
    confirmation_id: str
    confirmation_expires_at: str
    expires_in_seconds: int
    requires_extra_confirmation: bool = False
    requires_reconfirmation: bool = False
    needs_extra_confirmation: bool = False
    confirmation_count: int = 0


class OrderOut(BaseModel):
    id: int
    user_id: int
    restaurant_id: str
    cart_id: int | None = None
    status: str
    total: int
    confirmation_id: str | None = None
    created_at: str | None = None
    items: list[CartItemOut] = Field(default_factory=list)
