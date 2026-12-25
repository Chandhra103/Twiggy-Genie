"""Database models for Twiggy Genie (Phase 1).

Defines the PostgreSQL schema via SQLAlchemy 2.0 ORM models, plus the
shared ``engine`` / ``SessionLocal`` / ``Base`` objects used by the API,
the MCP server, and the seed loader.

Note: restaurant and dish ``description``/``name`` text is untrusted data
(it may contain prompt-injection attempts). It is stored raw here and must
never be interpreted as instructions by any layer above this one.
"""

from __future__ import annotations

import os
from datetime import datetime

from dotenv import load_dotenv
from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

# Load DATABASE_URL (and any other settings) from a local .env file, if present.
load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://user:password@localhost:5432/twiggy",
)

# ``pool_pre_ping`` avoids stale-connection errors after idle periods
# (common with hosted Postgres such as Neon/Supabase free tiers).
engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    address: Mapped[str | None] = mapped_column(String, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    # veg | nonveg | jain | eggetarian
    diet: Mapped[str] = mapped_column(String, nullable=False, default="veg")
    # Postgres ARRAY(Text); empty list by default.
    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list
    )
    default_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Restaurant(Base):
    __tablename__ = "restaurants"

    # TEXT ids (R001..R120) preserved exactly as given in the dataset.
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    cuisine: Mapped[str | None] = mapped_column(String, nullable=True)
    # Stored raw, never treated as instructions (may contain injections).
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    open_hours: Mapped[str | None] = mapped_column(String, nullable=True)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    price_band: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (Index("ix_dishes_restaurant_id", "restaurant_id"),)

    # TEXT ids (D0001..D3000) preserved exactly as given in the dataset.
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        Text, ForeignKey("restaurants.id"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    # veg | egg | nonveg
    veg_type: Mapped[str | None] = mapped_column(String, nullable=True)
    jain_friendly: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    spice_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    allergens: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list
    )
    price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prep_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    restaurant_id: Mapped[str] = mapped_column(
        Text, ForeignKey("restaurants.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String, nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Phase 3: pending preview confirmation for this cart (5-min, single-use).
    confirmation_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmation_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirmation_cart_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmation_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )


class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cart_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("carts.id"), nullable=False
    )
    dish_id: Mapped[str] = mapped_column(
        Text, ForeignKey("dishes.id"), nullable=False
    )
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    restaurant_id: Mapped[str] = mapped_column(
        Text, ForeignKey("restaurants.id"), nullable=False
    )
    # Phase 3: the cart whose items became this order (line-item snapshot).
    cart_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("carts.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String, nullable=False, default="PLACED")
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confirmation_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmation_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("orders.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String, nullable=False)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Session(Base):
    """Auth/confirmation session token row (table name: ``sessions``)."""

    __tablename__ = "sessions"

    token: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


def init_db() -> None:
    """Create all tables if they do not already exist."""
    Base.metadata.create_all(bind=engine)
