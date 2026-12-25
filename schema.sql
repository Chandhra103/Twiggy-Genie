-- Twiggy Genie -- plain SQL DDL (reference only)
-- Equivalent to apps/api/models.py. init_db() creates the tables in code;
-- this file exists so the schema can be reviewed / applied by hand.

CREATE TABLE IF NOT EXISTS users (
    id             SERIAL PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT,
    address        TEXT,
    lat            DOUBLE PRECISION,
    lng            DOUBLE PRECISION,
    city           TEXT,
    diet           TEXT NOT NULL DEFAULT 'veg',          -- veg|nonveg|jain|eggetarian
    allergens      TEXT[] NOT NULL DEFAULT '{}',
    default_budget INTEGER,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS restaurants (
    id          TEXT PRIMARY KEY,                        -- R001..R120, kept as-is
    name        TEXT,
    city        TEXT,
    cuisine     TEXT,
    description TEXT,                                    -- untrusted data, stored raw
    lat         DOUBLE PRECISION,
    lng         DOUBLE PRECISION,
    rating      DOUBLE PRECISION,
    open_hours  TEXT,
    is_open     BOOLEAN NOT NULL DEFAULT TRUE,
    price_band  INTEGER
);

CREATE TABLE IF NOT EXISTS dishes (
    id             TEXT PRIMARY KEY,                     -- D0001..D3000, kept as-is
    restaurant_id  TEXT NOT NULL REFERENCES restaurants(id),
    name           TEXT,
    veg_type       TEXT,                                 -- veg|egg|nonveg
    jain_friendly  BOOLEAN NOT NULL DEFAULT FALSE,
    spice_level    INTEGER,
    allergens      TEXT[] NOT NULL DEFAULT '{}',
    price          INTEGER,
    prep_minutes   INTEGER,
    rating         DOUBLE PRECISION
);

CREATE INDEX IF NOT EXISTS ix_dishes_restaurant_id ON dishes (restaurant_id);

CREATE TABLE IF NOT EXISTS carts (
    id            SERIAL PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    status        TEXT NOT NULL DEFAULT 'open',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    confirmation_id TEXT,
    confirmation_expires_at TIMESTAMPTZ,
    confirmation_cart_hash TEXT,
    confirmation_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS cart_items (
    id         SERIAL PRIMARY KEY,
    cart_id    INTEGER NOT NULL REFERENCES carts(id),
    dish_id    TEXT NOT NULL REFERENCES dishes(id),
    qty        INTEGER NOT NULL DEFAULT 1,
    unit_price INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id                    SERIAL PRIMARY KEY,
    user_id               INTEGER NOT NULL REFERENCES users(id),
    restaurant_id         TEXT NOT NULL REFERENCES restaurants(id),
    cart_id               INTEGER REFERENCES carts(id),
    status                TEXT NOT NULL DEFAULT 'PLACED',
    total                 INTEGER NOT NULL DEFAULT 0,
    confirmation_id       TEXT,
    confirmation_expires_at TIMESTAMPTZ,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS order_events (
    id       SERIAL PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    status   TEXT NOT NULL,
    at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    expires_at TIMESTAMPTZ NOT NULL
);
