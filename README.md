# Harry's Book Store

A [Universal Commerce Protocol (UCP)](https://github.com/Universal-Commerce-Protocol/ucp) merchant server for an online bookstore — fiction, non-fiction, and children's books.

Built with FastAPI. Deployed on Google Cloud Run.

**Live:** https://harrys-bookstore-us3xiidh7q-uc.a.run.app

## UCP Compliance

Implements **UCP v2026-01-23** with the following capabilities:

| Capability | Description |
|---|---|
| `dev.ucp.shopping.checkout` | Full checkout lifecycle (create, read, update, complete, cancel) |
| `dev.ucp.shopping.fulfillment` | Ship-to-home fulfillment with flat-rate shipping options |
| `dev.ucp.shopping.order` | Order retrieval with fulfillment events |

Schemas referenced: https://github.com/Universal-Commerce-Protocol/ucp/tree/main/source/schemas/shopping

No `ucp-sdk` dependency — all UCP models are defined as lightweight Pydantic classes in `models.py`.

## Catalog

10 books with in-memory stock tracking:

**Fiction**

| ID | Title | Price |
|---|---|---|
| `great-gatsby` | The Great Gatsby — F. Scott Fitzgerald | $14.99 |
| `to-kill-a-mockingbird` | To Kill a Mockingbird — Harper Lee | $15.99 |
| `1984-orwell` | 1984 — George Orwell | $12.99 |
| `dune-herbert` | Dune — Frank Herbert | $18.99 |

**Non-Fiction**

| ID | Title | Price |
|---|---|---|
| `sapiens-harari` | Sapiens: A Brief History of Humankind — Yuval Noah Harari | $21.99 |
| `atomic-habits` | Atomic Habits — James Clear | $19.99 |
| `thinking-fast-slow` | Thinking, Fast and Slow — Daniel Kahneman | $20.99 |

**Children**

| ID | Title | Price |
|---|---|---|
| `where-wild-things` | Where the Wild Things Are — Maurice Sendak | $12.99 |
| `harry-potter-philosophers-stone` | Harry Potter and the Philosopher's Stone — J.K. Rowling | $16.99 |
| `charlotte-web` | Charlotte's Web — E.B. White | $11.99 |

## API Endpoints

All checkout and order endpoints require these UCP headers:

```
UCP-Agent: profile="https://your-agent/profile"
Idempotency-Key: <unique-key>
Request-Id: <unique-id>
Request-Signature: <signature>
```

### Discovery

```
GET /.well-known/ucp
```

Returns the merchant's UCP discovery profile.

**Response:**

```json
{
  "version": "2026-01-23",
  "merchant": {
    "name": "Harry's Book Store",
    "description": "Your neighborhood online bookstore. Fiction, non-fiction, and children's books at great prices.",
    "url": "https://harrys-bookstore-us3xiidh7q-uc.a.run.app"
  },
  "services": [
    {
      "type": "dev.ucp.shopping",
      "transport": "REST",
      "capabilities": [
        {
          "type": "dev.ucp.shopping.checkout",
          "version": "2026-01-23",
          "endpoints": {
            "create": "/checkout-sessions",
            "read": "/checkout-sessions/{id}",
            "update": "/checkout-sessions/{id}",
            "complete": "/checkout-sessions/{id}/complete",
            "cancel": "/checkout-sessions/{id}/cancel"
          }
        },
        {
          "type": "dev.ucp.shopping.fulfillment",
          "version": "2026-01-23",
          "config": {
            "supported_methods": ["shipping"],
            "shipping": { "flat_rate": true, "domestic_only": true }
          }
        },
        {
          "type": "dev.ucp.shopping.order",
          "version": "2026-01-23",
          "endpoints": { "read": "/orders/{id}" }
        }
      ]
    }
  ],
  "payment": {
    "handlers": [
      {
        "id": "mock_payment",
        "type": "mock",
        "supported_methods": ["card"]
      }
    ]
  }
}
```

### Catalog

```
GET /catalog
GET /catalog?category=fiction
GET /catalog?category=non-fiction
GET /catalog?category=children
```

Browse books. Filter by `fiction`, `non-fiction`, or `children`. The category parameter is normalized (spaces become hyphens, case-insensitive).

**Response:**

```json
[
  {
    "id": "atomic-habits",
    "title": "Atomic Habits — James Clear",
    "price": 1999,
    "quantity_available": 30,
    "description": "Proven framework for building good habits and breaking bad ones. Over 10 million copies sold.",
    "category": "non-fiction",
    "image_url": "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c"
  }
]
```

### Create Checkout

```
POST /checkout-sessions
```

**Request:**

```json
{
  "currency": "USD",
  "line_items": [
    { "item": { "id": "atomic-habits" }, "quantity": 1 },
    { "item": { "id": "great-gatsby" }, "quantity": 2 }
  ]
}
```

**Response (201):** Returns a checkout session with `status: "incomplete"`, fulfillment methods with available shipping options, and `destinations: []` / `selected_destination_id: null` / `selected_option_id: null` awaiting agent selections.

### Update Checkout

```
PUT /checkout-sessions/{id}
```

Use this to set the buyer, shipping address, and shipping option. You can update all at once or in separate calls.

**Request — Set buyer, shipping address, and shipping option:**

```json
{
  "buyer": {
    "full_name": "Harry Potter",
    "email": "harry@hogwarts.edu"
  },
  "fulfillment": {
    "methods": [
      {
        "id": "ship_to_home",
        "type": "shipping",
        "destinations": [
          {
            "id": "home_address",
            "first_name": "Harry",
            "last_name": "Potter",
            "street_address": "4 Privet Drive",
            "address_locality": "Little Whinging",
            "address_region": "Surrey",
            "postal_code": "GU1 1AA",
            "address_country": "GB"
          }
        ],
        "selected_destination_id": "home_address",
        "groups": [
          {
            "id": "group_all",
            "selected_option_id": "standard_shipping"
          }
        ]
      }
    ]
  }
}
```

**Key fields:**

| Field | Purpose |
|---|---|
| `fulfillment.methods[].destinations[]` | Add shipping address(es) — each needs a unique `id` |
| `fulfillment.methods[].selected_destination_id` | Select which destination to ship to (must match a destination `id`) |
| `fulfillment.methods[].groups[].selected_option_id` | Select shipping speed: `standard_shipping` or `express_shipping` |

**Response (200):** When buyer, line items, destination, and shipping option are all set, the session transitions to `status: "ready_for_complete"` and totals include the selected shipping cost.

### Complete Checkout

```
POST /checkout-sessions/{id}/complete
```

**Request:**

```json
{
  "payment": {
    "selected_instrument_id": "card_1",
    "instruments": [
      {
        "id": "card_1",
        "handler_id": "mock_payment",
        "type": "card",
        "credential": { "type": "token", "token": "tok_visa_success" },
        "display": { "brand": "Visa", "last_digits": "4242" }
      }
    ]
  }
}
```

Processes payment, reserves stock, and creates an order. Returns the checkout session with `status: "completed"` and an `order` object containing the order ID and permalink.

### Cancel Checkout

```
POST /checkout-sessions/{id}/cancel
```

No body required. Transitions session to `cancelled`.

### Get Order

```
GET /orders/{id}
```

Returns the order with line items, totals, and fulfillment events.

**Response:**

```json
{
  "ucp": { "version": "2026-01-23", "payment_handlers": {} },
  "id": "99320378-9c18-4d18-a42f-ac037c0da477",
  "checkout_id": "c1bd0078-9403-4fd5-8a07-197b013fa835",
  "status": "confirmed",
  "line_items": [...],
  "totals": [
    { "type": "subtotal", "amount": 4997 },
    { "type": "tax", "amount": 399 },
    { "type": "shipping", "amount": 999 },
    { "type": "total", "amount": 6395 }
  ],
  "fulfillment": {
    "events": [
      {
        "type": "order_confirmed",
        "timestamp": "2026-02-17T00:48:42.427951+00:00",
        "description": "Order confirmed and payment accepted."
      }
    ]
  }
}
```

## Checkout Flow

```
1. POST /checkout-sessions          → status: "incomplete"
   (create with line items)

2. PUT /checkout-sessions/{id}      → status: "ready_for_complete"
   (set buyer + destination + shipping option)

3. POST /checkout-sessions/{id}/complete  → status: "completed"
   (submit payment → order created)
```

## Fulfillment

All books ship from a single warehouse. Two flat-rate options:

| Option | Carrier | Delivery | Cost |
|---|---|---|---|
| `standard_shipping` | USPS | 5-7 business days | $9.99 |
| `express_shipping` | UPS | 2-3 business days | $19.99 |

Per the [UCP fulfillment spec](https://ucp.dev/latest/specification/fulfillment/):

1. **Create** — merchant returns available shipping methods and options (`destinations: []`, `selected_destination_id: null`)
2. **Update** — agent provides a shipping address in `destinations[]`, sets `selected_destination_id`, and sets `selected_option_id` on the group
3. **Complete** — shipping cost is included in the order total

Validation:
- `selected_destination_id` must reference a valid `id` in `destinations[]`
- `selected_option_id` must reference a valid `id` in `options[]`
- New destinations are merged with existing ones (not replaced)

## Mock Payment

Handler ID: `mock_payment`

| Token | Result |
|---|---|
| `fail_token` | Payment declined (HTTP 402) |
| Any other token | Payment accepted |

## Project Structure

```
├── main.py                  # FastAPI app, all routes
├── models.py                # UCP-compliant Pydantic models
├── catalog.py               # Product catalog + stock tracking
├── store.py                 # SQLite persistence (aiosqlite)
├── discovery_profile.json   # /.well-known/ucp merchant profile
├── requirements.txt
├── Dockerfile
└── .dockerignore
```

## Run Locally

```bash
pip install -r requirements.txt
uvicorn main:app --port 8080
```

## Deploy to Cloud Run

```bash
gcloud run deploy harrys-bookstore \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8080
```
