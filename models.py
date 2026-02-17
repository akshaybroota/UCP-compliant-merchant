"""UCP-compliant Pydantic models (no SDK dependency)."""

from __future__ import annotations

from pydantic import BaseModel, Field


# --- Shared value objects ---

class Total(BaseModel):
    type: str  # "subtotal" | "tax" | "total" | "shipping"
    amount: int


class ItemRef(BaseModel):
    id: str
    title: str | None = None
    price: int | None = None
    category: str | None = None


class LineItem(BaseModel):
    id: str | None = None
    item: ItemRef
    quantity: int = 1
    totals: list[Total] = []


class Buyer(BaseModel):
    full_name: str | None = None
    email: str | None = None


class Credential(BaseModel):
    type: str  # "token"
    token: str


class DisplayInfo(BaseModel):
    brand: str | None = None
    last_digits: str | None = None


class PaymentInstrument(BaseModel):
    id: str
    handler_id: str
    type: str  # "card"
    credential: Credential | None = None
    display: DisplayInfo | None = None


class PaymentHandlerConfig(BaseModel):
    """Config block inside a payment handler entity."""
    supported_methods: list[str] = []


class PaymentHandler(BaseModel):
    """UCP payment handler entity (matches payment_handler.json#/$defs/base)."""
    id: str
    version: str
    config: PaymentHandlerConfig | None = None


class Payment(BaseModel):
    """Checkout payment — instruments only (handlers live in ucp object)."""
    instruments: list[PaymentInstrument] = []


class Link(BaseModel):
    """Legal / informational link (link.json)."""
    type: str  # privacy_policy | terms_of_service | refund_policy | etc.
    url: str
    title: str | None = None


class UcpMeta(BaseModel):
    """Top-level `ucp` object in checkout/order responses."""
    version: str
    payment_handlers: dict[str, list[PaymentHandler]] = {}


class OrderConfirmation(BaseModel):
    id: str
    permalink_url: str | None = None


# --- Fulfillment (UCP extension: dev.ucp.shopping.fulfillment) ---

class PostalAddress(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    street_address: str | None = None
    extended_address: str | None = None
    address_locality: str | None = None
    address_region: str | None = None
    address_country: str | None = None
    postal_code: str | None = None
    phone_number: str | None = None


class ShippingDestination(PostalAddress):
    id: str


class FulfillmentOption(BaseModel):
    id: str
    title: str
    description: str | None = None
    carrier: str | None = None
    earliest_fulfillment_time: str | None = None
    latest_fulfillment_time: str | None = None
    totals: list[Total] = []


class FulfillmentGroup(BaseModel):
    id: str
    line_item_ids: list[str] = []
    options: list[FulfillmentOption] = []
    selected_option_id: str | None = None


class FulfillmentMethod(BaseModel):
    id: str
    type: str  # "shipping" | "pickup"
    line_item_ids: list[str] = []
    destinations: list[ShippingDestination] = []
    selected_destination_id: str | None = None
    groups: list[FulfillmentGroup] = []


class FulfillmentAvailableMethod(BaseModel):
    type: str  # "shipping" | "pickup"
    line_item_ids: list[str] = []
    fulfillable_on: str | None = "now"
    description: str | None = None


class CheckoutFulfillment(BaseModel):
    """Fulfillment container on checkout (types/fulfillment.json)."""
    methods: list[FulfillmentMethod] = []
    available_methods: list[FulfillmentAvailableMethod] = []


# --- Order fulfillment (post-purchase tracking) ---

class OrderFulfillmentEvent(BaseModel):
    type: str
    timestamp: str
    description: str | None = None


class OrderFulfillment(BaseModel):
    events: list[OrderFulfillmentEvent] = []


# --- Checkout session ---

class CheckoutSession(BaseModel):
    ucp: UcpMeta
    id: str
    status: str = "incomplete"
    currency: str = "USD"
    line_items: list[LineItem] = []
    totals: list[Total] = []
    links: list[Link] = []
    payment: Payment = Field(default_factory=Payment)
    buyer: Buyer = Field(default_factory=Buyer)
    fulfillment: CheckoutFulfillment | None = None
    order: OrderConfirmation | None = None


# --- Order ---

class Order(BaseModel):
    ucp: UcpMeta
    id: str
    checkout_id: str
    status: str = "confirmed"
    line_items: list[LineItem] = []
    totals: list[Total] = []
    links: list[Link] = []
    fulfillment: OrderFulfillment = Field(default_factory=OrderFulfillment)


# --- Request models ---

class FulfillmentRequest(BaseModel):
    """Fulfillment data in create/update requests."""
    methods: list[FulfillmentMethod] = []


class CreateCheckoutRequest(BaseModel):
    currency: str = "USD"
    line_items: list[LineItem]
    buyer: Buyer | None = None
    payment: Payment | None = None
    fulfillment: FulfillmentRequest | None = None


class UpdateCheckoutRequest(BaseModel):
    line_items: list[LineItem] | None = None
    buyer: Buyer | None = None
    payment: Payment | None = None
    fulfillment: FulfillmentRequest | None = None


class CompletePayment(BaseModel):
    instruments: list[PaymentInstrument] = []
    selected_instrument_id: str | None = None


class CompleteCheckoutRequest(BaseModel):
    payment: CompletePayment
    risk_signals: dict | None = None
