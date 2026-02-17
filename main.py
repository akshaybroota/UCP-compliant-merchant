"""UCP Merchant Server — Harry's Book Store."""

from __future__ import annotations

import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

import catalog
import store
from models import (
    Buyer,
    CheckoutFulfillment,
    CheckoutSession,
    CompleteCheckoutRequest,
    CreateCheckoutRequest,
    FulfillmentAvailableMethod,
    FulfillmentGroup,
    FulfillmentMethod,
    FulfillmentOption,
    LineItem,
    ItemRef,
    Link,
    Order,
    OrderConfirmation,
    OrderFulfillment,
    OrderFulfillmentEvent,
    Payment,
    PaymentHandler,
    PaymentHandlerConfig,
    ShippingDestination,
    Total,
    UcpMeta,
    UpdateCheckoutRequest,
)

DISCOVERY_PROFILE = json.loads(Path("discovery_profile.json").read_text())

UCP_VERSION = "2026-01-23"

MOCK_HANDLER = PaymentHandler(
    id="mock_payment",
    version=UCP_VERSION,
    config=PaymentHandlerConfig(supported_methods=["card"]),
)

MERCHANT_LINKS = [
    Link(type="privacy_policy", url="https://harrys-bookstore.example.com/privacy", title="Privacy Policy"),
    Link(type="terms_of_service", url="https://harrys-bookstore.example.com/terms", title="Terms of Service"),
    Link(type="refund_policy", url="https://harrys-bookstore.example.com/refunds", title="Refund Policy"),
]

# Flat-rate shipping options
SHIPPING_OPTIONS = [
    FulfillmentOption(
        id="standard_shipping",
        title="Standard Shipping",
        description="Arrives in 5-7 business days via USPS",
        carrier="USPS",
        totals=[Total(type="shipping", amount=999)],
    ),
    FulfillmentOption(
        id="express_shipping",
        title="Express Shipping",
        description="Arrives in 2-3 business days via UPS",
        carrier="UPS",
        totals=[Total(type="shipping", amount=1999)],
    ),
]


def checkout_ucp_meta() -> UcpMeta:
    """Build the `ucp` envelope for checkout responses."""
    return UcpMeta(
        version=UCP_VERSION,
        payment_handlers={"mock_payment": [MOCK_HANDLER]},
    )


def order_ucp_meta() -> UcpMeta:
    """Build the `ucp` envelope for order responses (no payment_handlers needed)."""
    return UcpMeta(version=UCP_VERSION)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await store.init_db()
    yield


app = FastAPI(
    title="Harry's Book Store — UCP Merchant",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def validate_ucp_headers(
    ucp_agent: str | None,
    idempotency_key: str | None,
    request_id: str | None,
) -> None:
    missing = []
    if not ucp_agent:
        missing.append("UCP-Agent")
    if not idempotency_key:
        missing.append("Idempotency-Key")
    if not request_id:
        missing.append("Request-Id")
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required UCP headers: {', '.join(missing)}",
        )


def build_line_item(raw: LineItem) -> LineItem:
    """Enrich a line item from the catalog and compute totals."""
    product = catalog.get_product(raw.item.id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product not found: {raw.item.id}")
    if product["quantity_available"] < raw.quantity:
        raise HTTPException(
            status_code=409,
            detail=f"Insufficient stock for {raw.item.id}: requested {raw.quantity}, available {product['quantity_available']}",
        )
    line_total = product["price"] * raw.quantity
    return LineItem(
        id=raw.item.id,
        item=ItemRef(
            id=product["id"],
            title=product["title"],
            price=product["price"],
            category=product["category"],
        ),
        quantity=raw.quantity,
        totals=[Total(type="subtotal", amount=line_total)],
    )


def get_selected_shipping_cost(fulfillment: CheckoutFulfillment | None) -> int:
    """Extract shipping cost from the selected fulfillment option."""
    if not fulfillment:
        return 0
    for method in fulfillment.methods:
        if method.type != "shipping":
            continue
        for group in method.groups:
            if group.selected_option_id:
                for opt in group.options:
                    if opt.id == group.selected_option_id:
                        for t in opt.totals:
                            if t.type == "shipping":
                                return t.amount
    return 0


def compute_totals(line_items: list[LineItem], fulfillment: CheckoutFulfillment | None = None) -> list[Total]:
    subtotal = sum(t.amount for li in line_items for t in li.totals if t.type == "subtotal")
    shipping = get_selected_shipping_cost(fulfillment)
    tax = int(subtotal * 0.08)  # 8% mock tax
    totals = [
        Total(type="subtotal", amount=subtotal),
        Total(type="tax", amount=tax),
        Total(type="shipping", amount=shipping),
        Total(type="total", amount=subtotal + tax + shipping),
    ]
    return totals


def build_fulfillment(line_item_ids: list[str], incoming: CheckoutFulfillment | None = None) -> CheckoutFulfillment:
    """Build fulfillment with shipping method, preserving agent selections."""
    # Preserve agent-supplied destination & selected option if present
    destinations: list[ShippingDestination] = []
    selected_destination_id: str | None = None
    selected_option_id: str | None = None

    if incoming:
        for method in incoming.methods:
            if method.type == "shipping":
                destinations = method.destinations
                selected_destination_id = method.selected_destination_id
                for group in method.groups:
                    if group.selected_option_id:
                        selected_option_id = group.selected_option_id

    now = datetime.now(timezone.utc)
    options_with_dates = []
    for opt in SHIPPING_OPTIONS:
        if opt.id == "standard_shipping":
            earliest = now + timedelta(days=5)
            latest = now + timedelta(days=7)
        else:
            earliest = now + timedelta(days=2)
            latest = now + timedelta(days=3)
        options_with_dates.append(FulfillmentOption(
            id=opt.id,
            title=opt.title,
            description=opt.description,
            carrier=opt.carrier,
            earliest_fulfillment_time=earliest.isoformat(),
            latest_fulfillment_time=latest.isoformat(),
            totals=opt.totals,
        ))

    shipping_method = FulfillmentMethod(
        id="ship_to_home",
        type="shipping",
        line_item_ids=line_item_ids,
        destinations=destinations,
        selected_destination_id=selected_destination_id,
        groups=[
            FulfillmentGroup(
                id="group_all",
                line_item_ids=line_item_ids,
                options=options_with_dates,
                selected_option_id=selected_option_id,
            ),
        ],
    )

    return CheckoutFulfillment(
        methods=[shipping_method],
        available_methods=[
            FulfillmentAvailableMethod(
                type="shipping",
                line_item_ids=line_item_ids,
                fulfillable_on="now",
                description="All books ship from our warehouse.",
            ),
        ],
    )


def apply_fulfillment_update(session: CheckoutSession, incoming_methods: list[FulfillmentMethod]) -> None:
    """Apply agent fulfillment selections (destination, shipping option) onto the session.

    Per UCP spec (dev.ucp.shopping.fulfillment):
    - destinations[] holds the shipping addresses the agent has provided
    - selected_destination_id must reference a valid id in destinations[]
    - groups[].selected_option_id must reference a valid id in groups[].options[]
    """
    if not session.fulfillment:
        return

    for incoming_method in incoming_methods:
        for existing_method in session.fulfillment.methods:
            if existing_method.id != incoming_method.id:
                continue

            # 1. Merge destinations — add new ones, keep existing
            if incoming_method.destinations:
                existing_ids = {d.id for d in existing_method.destinations}
                for dest in incoming_method.destinations:
                    if dest.id in existing_ids:
                        # Replace existing destination with updated data
                        existing_method.destinations = [
                            dest if d.id == dest.id else d
                            for d in existing_method.destinations
                        ]
                    else:
                        existing_method.destinations.append(dest)

            # 2. Validate and set selected_destination_id
            if incoming_method.selected_destination_id is not None:
                valid_dest_ids = {d.id for d in existing_method.destinations}
                if incoming_method.selected_destination_id not in valid_dest_ids:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid destination: {incoming_method.selected_destination_id}. "
                               f"Must be one of: {', '.join(sorted(valid_dest_ids)) or '(none)'}",
                    )
                existing_method.selected_destination_id = incoming_method.selected_destination_id

            # 3. Validate and set selected_option_id on groups
            for incoming_group in incoming_method.groups:
                for existing_group in existing_method.groups:
                    if existing_group.id != incoming_group.id:
                        continue
                    if incoming_group.selected_option_id is not None:
                        valid_option_ids = {o.id for o in existing_group.options}
                        if incoming_group.selected_option_id not in valid_option_ids:
                            raise HTTPException(
                                status_code=400,
                                detail=f"Invalid fulfillment option: {incoming_group.selected_option_id}. "
                                       f"Must be one of: {', '.join(sorted(valid_option_ids))}",
                            )
                        existing_group.selected_option_id = incoming_group.selected_option_id


def is_fulfillment_ready(fulfillment: CheckoutFulfillment | None) -> bool:
    """Check if fulfillment has a destination and a selected shipping option."""
    if not fulfillment:
        return False
    for method in fulfillment.methods:
        if method.type != "shipping":
            continue
        if not method.selected_destination_id:
            return False
        if not method.destinations:
            return False
        for group in method.groups:
            if not group.selected_option_id:
                return False
    return True


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

@app.get("/.well-known/ucp")
async def discovery():
    return DISCOVERY_PROFILE


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

@app.get("/catalog")
async def list_catalog(category: str | None = Query(None)):
    if category:
        category = category.strip().lower().replace(" ", "-")
    if category and category not in ("fiction", "non-fiction", "children"):
        raise HTTPException(status_code=400, detail="Invalid category. Use 'fiction', 'non-fiction', or 'children'.")
    return catalog.list_products(category)


# ---------------------------------------------------------------------------
# Checkout Sessions
# ---------------------------------------------------------------------------

@app.post("/checkout-sessions", status_code=201)
async def create_checkout(
    body: CreateCheckoutRequest,
    ucp_agent: str | None = Header(None, alias="UCP-Agent"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    request_id: str | None = Header(None, alias="Request-Id"),
    request_signature: str | None = Header(None, alias="Request-Signature"),
):
    validate_ucp_headers(ucp_agent, idempotency_key, request_id)

    enriched_items = [build_line_item(li) for li in body.line_items]
    line_item_ids = [li.id for li in enriched_items]

    # Build fulfillment with any agent-supplied data
    incoming_fulfillment = None
    if body.fulfillment:
        incoming_fulfillment = CheckoutFulfillment(methods=body.fulfillment.methods)
    fulfillment = build_fulfillment(line_item_ids, incoming_fulfillment)

    totals = compute_totals(enriched_items, fulfillment)

    session = CheckoutSession(
        ucp=checkout_ucp_meta(),
        id=str(uuid.uuid4()),
        status="incomplete",
        currency=body.currency,
        line_items=enriched_items,
        totals=totals,
        links=MERCHANT_LINKS,
        payment=Payment(),
        buyer=body.buyer or Buyer(),
        fulfillment=fulfillment,
    )

    await store.save_checkout(session.id, session.status, session.model_dump())
    return session.model_dump()


@app.get("/checkout-sessions/{session_id}")
async def get_checkout(
    session_id: str,
    ucp_agent: str | None = Header(None, alias="UCP-Agent"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    request_id: str | None = Header(None, alias="Request-Id"),
    request_signature: str | None = Header(None, alias="Request-Signature"),
):
    validate_ucp_headers(ucp_agent, idempotency_key, request_id)

    data = await store.get_checkout(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    return data


@app.put("/checkout-sessions/{session_id}")
async def update_checkout(
    session_id: str,
    body: UpdateCheckoutRequest,
    ucp_agent: str | None = Header(None, alias="UCP-Agent"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    request_id: str | None = Header(None, alias="Request-Id"),
    request_signature: str | None = Header(None, alias="Request-Signature"),
):
    validate_ucp_headers(ucp_agent, idempotency_key, request_id)

    data = await store.get_checkout(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Checkout session not found")

    session = CheckoutSession(**data)

    if session.status not in ("incomplete", "ready_for_complete"):
        raise HTTPException(status_code=409, detail=f"Cannot update session in status: {session.status}")

    if body.line_items is not None:
        session.line_items = [build_line_item(li) for li in body.line_items]
        line_item_ids = [li.id for li in session.line_items]
        session.fulfillment = build_fulfillment(line_item_ids, session.fulfillment)

    if body.buyer is not None:
        session.buyer = body.buyer

    if body.payment is not None:
        session.payment = Payment(instruments=body.payment.instruments)

    # Apply agent fulfillment selections (destination, shipping option)
    if body.fulfillment and body.fulfillment.methods:
        apply_fulfillment_update(session, body.fulfillment.methods)

    # Recompute totals with shipping
    session.totals = compute_totals(session.line_items, session.fulfillment)

    # Transition to ready_for_complete if buyer, line items, AND fulfillment are set
    if (session.buyer.full_name and session.buyer.email
            and session.line_items
            and is_fulfillment_ready(session.fulfillment)):
        session.status = "ready_for_complete"
    else:
        session.status = "incomplete"

    await store.save_checkout(session.id, session.status, session.model_dump())
    return session.model_dump()


@app.post("/checkout-sessions/{session_id}/complete")
async def complete_checkout(
    session_id: str,
    body: CompleteCheckoutRequest,
    ucp_agent: str | None = Header(None, alias="UCP-Agent"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    request_id: str | None = Header(None, alias="Request-Id"),
    request_signature: str | None = Header(None, alias="Request-Signature"),
):
    validate_ucp_headers(ucp_agent, idempotency_key, request_id)

    data = await store.get_checkout(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Checkout session not found")

    session = CheckoutSession(**data)

    if session.status == "completed":
        # Idempotent — return existing result
        return session.model_dump()

    if session.status not in ("incomplete", "ready_for_complete"):
        raise HTTPException(status_code=409, detail=f"Cannot complete session in status: {session.status}")

    # Validate payment instrument
    selected_id = body.payment.selected_instrument_id
    instrument = None
    for inst in body.payment.instruments:
        if inst.id == selected_id:
            instrument = inst
            break

    if instrument is None:
        raise HTTPException(status_code=400, detail="Selected payment instrument not found in provided instruments")

    if instrument.handler_id != "mock_payment":
        raise HTTPException(status_code=400, detail=f"Unknown payment handler: {instrument.handler_id}")

    # Mock payment processing
    if instrument.credential and instrument.credential.token == "fail_token":
        raise HTTPException(status_code=402, detail="Payment declined")

    # Reserve stock
    for li in session.line_items:
        if not catalog.reserve_stock(li.item.id, li.quantity):
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock for {li.item.id}",
            )

    # Create order
    now = datetime.now(timezone.utc).isoformat()
    order = Order(
        ucp=order_ucp_meta(),
        id=str(uuid.uuid4()),
        checkout_id=session.id,
        status="confirmed",
        line_items=session.line_items,
        totals=session.totals,
        links=MERCHANT_LINKS,
        fulfillment=OrderFulfillment(events=[
            OrderFulfillmentEvent(
                type="order_confirmed",
                timestamp=now,
                description="Order confirmed and payment accepted.",
            ),
        ]),
    )

    await store.save_order(order.id, order.checkout_id, order.status, order.model_dump())

    # Update session
    session.status = "completed"
    session.payment = Payment(instruments=body.payment.instruments)
    session.order = OrderConfirmation(id=order.id, permalink_url=f"/orders/{order.id}")

    await store.save_checkout(session.id, session.status, session.model_dump())
    return session.model_dump()


@app.post("/checkout-sessions/{session_id}/cancel")
async def cancel_checkout(
    session_id: str,
    ucp_agent: str | None = Header(None, alias="UCP-Agent"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    request_id: str | None = Header(None, alias="Request-Id"),
    request_signature: str | None = Header(None, alias="Request-Signature"),
):
    validate_ucp_headers(ucp_agent, idempotency_key, request_id)

    data = await store.get_checkout(session_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Checkout session not found")

    session = CheckoutSession(**data)

    if session.status == "cancelled":
        return session.model_dump()

    if session.status == "completed":
        raise HTTPException(status_code=409, detail="Cannot cancel a completed session")

    session.status = "cancelled"
    await store.save_checkout(session.id, session.status, session.model_dump())
    return session.model_dump()


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

@app.get("/orders/{order_id}")
async def get_order(
    order_id: str,
    ucp_agent: str | None = Header(None, alias="UCP-Agent"),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    request_id: str | None = Header(None, alias="Request-Id"),
    request_signature: str | None = Header(None, alias="Request-Signature"),
):
    validate_ucp_headers(ucp_agent, idempotency_key, request_id)

    data = await store.get_order(order_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return data
