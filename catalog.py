"""Hardcoded product catalog for Harry's Book Store."""

from __future__ import annotations

PRODUCTS: dict[str, dict] = {
    "great-gatsby": {
        "id": "great-gatsby",
        "title": "The Great Gatsby — F. Scott Fitzgerald",
        "price": 1499,
        "quantity_available": 20,
        "description": "A classic tale of wealth, love, and the American Dream set in the Jazz Age. Paperback edition.",
        "category": "fiction",
        "image_url": "https://images.unsplash.com/photo-1544947950-fa07a98d237f",
    },
    "to-kill-a-mockingbird": {
        "id": "to-kill-a-mockingbird",
        "title": "To Kill a Mockingbird — Harper Lee",
        "price": 1599,
        "quantity_available": 15,
        "description": "Pulitzer Prize-winning novel about racial injustice in the Deep South, seen through the eyes of young Scout Finch.",
        "category": "fiction",
        "image_url": "https://images.unsplash.com/photo-1512820790803-83ca734da794",
    },
    "1984-orwell": {
        "id": "1984-orwell",
        "title": "1984 — George Orwell",
        "price": 1299,
        "quantity_available": 25,
        "description": "Dystopian masterpiece about totalitarianism, surveillance, and the power of language. Paperback.",
        "category": "fiction",
        "image_url": "https://images.unsplash.com/photo-1543002588-bfa74002ed7e",
    },
    "dune-herbert": {
        "id": "dune-herbert",
        "title": "Dune — Frank Herbert",
        "price": 1899,
        "quantity_available": 10,
        "description": "Epic science fiction saga of politics, religion, and ecology on the desert planet Arrakis. Hardcover.",
        "category": "fiction",
        "image_url": "https://images.unsplash.com/photo-1531988042231-d39a9cc12a9a",
    },
    "sapiens-harari": {
        "id": "sapiens-harari",
        "title": "Sapiens: A Brief History of Humankind — Yuval Noah Harari",
        "price": 2199,
        "quantity_available": 12,
        "description": "A groundbreaking narrative of humanity's creation and evolution. International bestseller. Paperback.",
        "category": "non-fiction",
        "image_url": "https://images.unsplash.com/photo-1589998059171-988d887df646",
    },
    "atomic-habits": {
        "id": "atomic-habits",
        "title": "Atomic Habits — James Clear",
        "price": 1999,
        "quantity_available": 30,
        "description": "Proven framework for building good habits and breaking bad ones. Over 10 million copies sold.",
        "category": "non-fiction",
        "image_url": "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c",
    },
    "thinking-fast-slow": {
        "id": "thinking-fast-slow",
        "title": "Thinking, Fast and Slow — Daniel Kahneman",
        "price": 2099,
        "quantity_available": 8,
        "description": "Nobel laureate's exploration of the two systems that drive the way we think. Paperback.",
        "category": "non-fiction",
        "image_url": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d",
    },
    "where-wild-things": {
        "id": "where-wild-things",
        "title": "Where the Wild Things Are — Maurice Sendak",
        "price": 1299,
        "quantity_available": 18,
        "description": "Beloved picture book about Max's imaginative journey to the land of Wild Things. Hardcover.",
        "category": "children",
        "image_url": "https://images.unsplash.com/photo-1629992101753-56d196c8adf7",
    },
    "harry-potter-philosophers-stone": {
        "id": "harry-potter-philosophers-stone",
        "title": "Harry Potter and the Philosopher's Stone — J.K. Rowling",
        "price": 1699,
        "quantity_available": 25,
        "description": "The book that started a global phenomenon. Join Harry on his first year at Hogwarts. Paperback.",
        "category": "children",
        "image_url": "https://images.unsplash.com/photo-1626618012641-bfbca5a31239",
    },
    "charlotte-web": {
        "id": "charlotte-web",
        "title": "Charlotte's Web — E.B. White",
        "price": 1199,
        "quantity_available": 20,
        "description": "Timeless story of friendship between a pig named Wilbur and a spider named Charlotte. Paperback.",
        "category": "children",
        "image_url": "https://images.unsplash.com/photo-1524578271613-d550eacf6090",
    },
}

# In-memory stock tracker (mutated at runtime)
_stock: dict[str, int] = {pid: p["quantity_available"] for pid, p in PRODUCTS.items()}


def list_products(category: str | None = None) -> list[dict]:
    """Return catalog items, optionally filtered by category."""
    items = []
    for p in PRODUCTS.values():
        if category and p["category"] != category:
            continue
        items.append({**p, "quantity_available": _stock[p["id"]]})
    return items


def get_product(product_id: str) -> dict | None:
    p = PRODUCTS.get(product_id)
    if p is None:
        return None
    return {**p, "quantity_available": _stock[product_id]}


def reserve_stock(product_id: str, qty: int) -> bool:
    """Decrement stock. Returns False if insufficient."""
    if _stock.get(product_id, 0) < qty:
        return False
    _stock[product_id] -= qty
    return True


def release_stock(product_id: str, qty: int) -> None:
    """Return stock on cancellation."""
    if product_id in _stock:
        _stock[product_id] += qty
