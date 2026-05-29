"""Seed the local development MongoDB with deterministic fixture data.

Idempotent: each run drops and recreates the target database so the
resulting state is identical regardless of prior runs.

The fixtures are hand-rolled (not a real-world sample) and deliberately
exercise the rendering paths tongo will need:

* nested documents and arrays (truncate-and-expand in the table view),
* the BSON types tongo formats specially: ``ObjectId``, ISO datetimes,
  ``Decimal128``, ``Binary``,
* a collection large enough to make cursor pagination observable.

Run from the dev container::

    uv run python scripts/seed_dev_data.py

The target URI defaults to ``mongodb://mongo:27017`` (the compose
service name) and can be overridden with ``TONGO_DEV_MONGO_URI``.
"""

from __future__ import annotations

import os
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from bson import Binary, Decimal128, ObjectId
from pymongo import MongoClient
from pymongo.database import Database

DEFAULT_URI: str = "mongodb://mongo:27017"
DEFAULT_DB: str = "tongo_dev"
URI_ENV_VAR: str = "TONGO_DEV_MONGO_URI"
DB_ENV_VAR: str = "TONGO_DEV_MONGO_DB"

USERS_COUNT: int = 20
PRODUCTS_COUNT: int = 50
ORDERS_COUNT: int = 5_000
POSTS_COUNT: int = 30

RANDOM_SEED: int = 42
EPOCH: datetime = datetime(2024, 1, 1, tzinfo=UTC)

TAGS: tuple[str, ...] = ("alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta")
CITIES: tuple[str, ...] = ("Milan", "Berlin", "Lisbon", "Tokyo", "Austin", "Oslo")
PRODUCT_CATEGORIES: tuple[str, ...] = ("books", "electronics", "kitchen", "outdoor", "toys")
ORDER_STATUSES: tuple[str, ...] = ("pending", "paid", "shipped", "delivered", "cancelled")


def main() -> None:
    """Connect, reset the target DB, and load all fixtures."""
    uri = os.environ.get(URI_ENV_VAR, DEFAULT_URI)
    db_name = os.environ.get(DB_ENV_VAR, DEFAULT_DB)

    print(f"Connecting to {uri} …")
    client: MongoClient[dict[str, Any]] = MongoClient(uri, serverSelectionTimeoutMS=5_000)
    client.admin.command("ping")
    print(f"Resetting database '{db_name}' …")
    client.drop_database(db_name)
    db = client[db_name]

    rng = random.Random(RANDOM_SEED)
    user_ids = seed_users(db, rng)
    product_ids = seed_products(db, rng)
    seed_orders(db, rng, user_ids, product_ids)
    seed_posts(db, rng, user_ids)

    print("Done. Collections:")
    for name in sorted(db.list_collection_names()):
        print(f"  - {name}: {db[name].estimated_document_count()} docs")
    client.close()


def seed_users(db: Database[dict[str, Any]], rng: random.Random) -> list[ObjectId]:
    """Insert ``USERS_COUNT`` users with nested addresses and tag arrays."""
    docs: list[dict[str, Any]] = []
    for i in range(USERS_COUNT):
        docs.append(
            {
                "_id": ObjectId(),
                "username": f"user_{i:03d}",
                "email": f"user_{i:03d}@example.com",
                "created_at": EPOCH + timedelta(days=rng.randint(0, 500)),
                "address": {
                    "city": rng.choice(CITIES),
                    "zip": f"{rng.randint(10_000, 99_999)}",
                    "geo": {"lat": rng.uniform(-90, 90), "lng": rng.uniform(-180, 180)},
                },
                "tags": rng.sample(TAGS, k=rng.randint(1, 3)),
                "active": rng.random() > 0.1,
            }
        )
    db["users"].insert_many(docs)
    return [doc["_id"] for doc in docs]


def seed_products(db: Database[dict[str, Any]], rng: random.Random) -> list[ObjectId]:
    """Insert ``PRODUCTS_COUNT`` products with ``Decimal128`` prices and ``Binary`` thumbnails."""
    docs: list[dict[str, Any]] = []
    for i in range(PRODUCTS_COUNT):
        price_cents = rng.randint(199, 49_999)
        docs.append(
            {
                "_id": ObjectId(),
                "sku": f"SKU-{i:05d}",
                "name": f"Product {i}",
                "category": rng.choice(PRODUCT_CATEGORIES),
                "price": Decimal128(f"{price_cents / 100:.2f}"),
                "in_stock": rng.randint(0, 500),
                "thumbnail": Binary(rng.randbytes(32)),
                "attributes": {
                    "weight_g": rng.randint(50, 5_000),
                    "dimensions_cm": [rng.randint(1, 100) for _ in range(3)],
                },
            }
        )
    db["products"].insert_many(docs)
    return [doc["_id"] for doc in docs]


def seed_orders(
    db: Database[dict[str, Any]],
    rng: random.Random,
    user_ids: list[ObjectId],
    product_ids: list[ObjectId],
) -> None:
    """Insert ``ORDERS_COUNT`` orders — sized for cursor pagination demos."""
    batch: list[dict[str, Any]] = []
    batch_size = 500
    for i in range(ORDERS_COUNT):
        line_count = rng.randint(1, 5)
        lines = [
            {
                "product_id": rng.choice(product_ids),
                "qty": rng.randint(1, 4),
                "unit_price": Decimal128(f"{rng.randint(199, 49_999) / 100:.2f}"),
            }
            for _ in range(line_count)
        ]
        batch.append(
            {
                "_id": ObjectId(),
                "order_number": f"ORD-{i:07d}",
                "user_id": rng.choice(user_ids),
                "status": rng.choice(ORDER_STATUSES),
                "placed_at": EPOCH + timedelta(seconds=rng.randint(0, 60 * 60 * 24 * 500)),
                "lines": lines,
                "total": Decimal128(f"{sum(rng.randint(199, 49_999) for _ in lines) / 100:.2f}"),
            }
        )
        if len(batch) >= batch_size:
            db["orders"].insert_many(batch)
            batch.clear()
    if batch:
        db["orders"].insert_many(batch)


def seed_posts(
    db: Database[dict[str, Any]],
    rng: random.Random,
    user_ids: list[ObjectId],
) -> None:
    """Insert ``POSTS_COUNT`` posts with deeply nested comment threads."""
    docs: list[dict[str, Any]] = []
    for i in range(POSTS_COUNT):
        docs.append(
            {
                "_id": ObjectId(),
                "author_id": rng.choice(user_ids),
                "title": f"Post #{i}",
                "body": f"Lorem ipsum body for post {i}.",
                "published_at": EPOCH + timedelta(days=rng.randint(0, 500)),
                "comments": _build_comment_tree(rng, user_ids, depth=rng.randint(1, 4)),
                "meta": {
                    "views": rng.randint(0, 10_000),
                    "reactions": {
                        "like": rng.randint(0, 500),
                        "love": rng.randint(0, 200),
                        "wow": rng.randint(0, 50),
                    },
                },
            }
        )
    db["posts"].insert_many(docs)


def _build_comment_tree(
    rng: random.Random,
    user_ids: list[ObjectId],
    depth: int,
) -> list[dict[str, Any]]:
    """Build a recursive comment tree up to ``depth`` levels deep."""
    if depth <= 0:
        return []
    return [
        {
            "author_id": rng.choice(user_ids),
            "text": f"Comment at depth {depth}, branch {i}",
            "at": EPOCH + timedelta(minutes=rng.randint(0, 60 * 24 * 30)),
            "replies": _build_comment_tree(rng, user_ids, depth - 1),
        }
        for i in range(rng.randint(1, 3))
    ]


if __name__ == "__main__":
    main()
