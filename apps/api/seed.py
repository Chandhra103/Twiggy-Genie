"""Seed loader: load data/restaurants.json + data/dishes.json into Postgres.

Run (from any working directory):
    python -m apps.api.seed
    # or
    python apps/api/seed.py

Idempotent: existing dishes are deleted first, then restaurants (order
matters for foreign keys), then the JSON files are reloaded in bulk.

Guardrail reminder: restaurant ``description`` text is untrusted data and
may contain prompt injections. It is stored raw, nothing more -- this
script never interprets it as instructions.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Make ``apps.api.models`` importable however this file is invoked
# (``python -m apps.api.seed`` or ``python apps/api/seed.py`` from any cwd).
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, func, select  # noqa: E402

from apps.api.models import Dish, Restaurant, SessionLocal, init_db  # noqa: E402

DATA_DIR = ROOT / "data"
RESTAURANTS_PATH = DATA_DIR / "restaurants.json"
DISHES_PATH = DATA_DIR / "dishes.json"

_TRUE_VALUES = {"true", "1", "yes", "y", "t"}
_FALSE_VALUES = {"false", "0", "no", "n", "f", ""}


def normalize_allergens(value) -> list[str]:
    """Normalize allergens to a lowercase list of strings.

    Accepts a list (from JSON) or a ``";"``-separated string (from CSV),
    e.g. ``["Peanut", "Dairy"]`` or ``"peanut;dairy"`` -> ``["peanut", "dairy"]``.
    """
    if value is None:
        return []
    if isinstance(value, str):
        # ";"-separated (CSV format); also tolerate "," separators.
        raw = value.replace(";", ",").split(",")
    elif isinstance(value, (list, tuple, set)):
        raw = []
        for item in value:
            # Each element may itself be a ";"-separated string.
            if isinstance(item, str) and ";" in item:
                raw.extend(item.split(";"))
            else:
                raw.append(item)
    else:
        raw = [value]

    result: list[str] = []
    for item in raw:
        if item is None:
            continue
        cleaned = str(item).strip().lower()
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def to_bool(value) -> bool:
    """Convert bool/string/int to bool robustly (``"true"``/``"false"`` etc.)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in _TRUE_VALUES:
            return True
        if lowered in _FALSE_VALUES:
            return False
    raise ValueError(f"Cannot interpret {value!r} as a boolean")


def _to_int(value) -> int | None:
    if value is None or value == "":
        return None
    return int(float(value)) if isinstance(value, str) and "." in value else int(value)


def _to_float(value) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def load_json_array(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array, got {type(data).__name__}")
    return data


def seed() -> None:
    restaurants = load_json_array(RESTAURANTS_PATH)
    dishes = load_json_array(DISHES_PATH)

    init_db()

    restaurant_rows = [
        {
            # TEXT ids kept exactly as given (R001..R120).
            "id": str(row["id"]),
            "name": row.get("name"),
            "city": row.get("city"),
            "cuisine": row.get("cuisine"),
            # Stored raw -- untrusted data, never instructions.
            "description": row.get("description"),
            "lat": _to_float(row.get("lat")),
            "lng": _to_float(row.get("lng")),
            "rating": _to_float(row.get("rating")),
            "open_hours": row.get("open_hours"),
            "is_open": to_bool(row.get("is_open", True)),
            "price_band": _to_int(row.get("price_band")),
        }
        for row in restaurants
    ]

    dish_rows = [
        {
            # TEXT ids kept exactly as given (D0001..D3000).
            "id": str(row["id"]),
            "restaurant_id": str(row["restaurant_id"]),
            "name": row.get("name"),
            "veg_type": row.get("veg_type"),
            "jain_friendly": to_bool(row.get("jain_friendly", False)),
            "spice_level": _to_int(row.get("spice_level")),
            "allergens": normalize_allergens(row.get("allergens")),
            "price": _to_int(row.get("price")),
            "prep_minutes": _to_int(row.get("prep_minutes")),
            "rating": _to_float(row.get("rating")),
        }
        for row in dishes
    ]

    session = SessionLocal()
    try:
        # Idempotent reload. Dishes first, then restaurants: dishes hold a
        # foreign key to restaurants, so the delete order matters.
        session.execute(delete(Dish))
        session.execute(delete(Restaurant))
        session.flush()

        session.bulk_insert_mappings(Restaurant, restaurant_rows)
        session.bulk_insert_mappings(Dish, dish_rows)
        session.commit()

        restaurant_count = session.scalar(select(func.count()).select_from(Restaurant))
        dish_count = session.scalar(select(func.count()).select_from(Dish))
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    print(f"Seeded DB -> {restaurant_count} restaurants, {dish_count} dishes")


def main() -> None:
    seed()


if __name__ == "__main__":
    main()
