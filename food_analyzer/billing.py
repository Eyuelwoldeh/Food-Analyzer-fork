"""Trials, payments and cancelling, through Stripe's own pages."""

from datetime import UTC, datetime
from functools import cache

import stripe

from . import accounts, config

HAS_ENDED = {"none", "canceled", "incomplete_expired"}


def subscribe_url(subscriber: dict) -> str:
    """Stripe's page for starting a subscription, or managing an existing one."""
    if subscriber["status"] not in HAS_ENDED:
        return manage_url(subscriber)
    order = {
        "mode": "subscription",
        "customer": _customer_id(subscriber),
        "line_items": [{"price": config.STRIPE_PRICE_ID, "quantity": 1}],
        "success_url": f"{config.PUBLIC_URL}/account/return",
        "cancel_url": config.PUBLIC_URL,
    }
    if not subscriber["trial_used"]:
        order["subscription_data"] = {"trial_period_days": config.TRIAL_DAYS}
    return _stripe().v1.checkout.sessions.create(order).url


def manage_url(subscriber: dict) -> str:
    """Stripe's page for changing card, seeing receipts and cancelling."""
    return _stripe().v1.billing_portal.sessions.create({
        "customer": subscriber["stripe_customer_id"],
        "return_url": f"{config.PUBLIC_URL}/account/return",
    }).url  # fmt: skip


def handle_message(body: bytes, signature: str) -> None:
    """Act on a message from Stripe. Raises SignatureVerificationError on fakes."""
    event = _stripe().construct_event(body, signature, config.STRIPE_WEBHOOK_SECRET)
    if event.type.startswith("customer.subscription."):
        refresh(event.data.object["customer"])


def refresh(customer_id: str) -> None:
    """Save what Stripe says now.

    Messages can repeat or arrive out of order, so their contents are not trusted.
    """
    found = _stripe().v1.subscriptions.list(
        {"customer": customer_id, "status": "all", "limit": 20}
    ).data
    if not found:
        return
    # Newest first, but one that still runs beats a newer one that has ended.
    current = next((s for s in found if s["status"] not in HAS_ENDED), found[0]).to_dict()
    ends = current.get("cancel_at") or current["items"]["data"][0]["current_period_end"]
    accounts.save_subscription(customer_id, {
        "status": current["status"],
        "trial_used": any(s.to_dict().get("trial_start") for s in found),
        "access_ends_at": datetime.fromtimestamp(ends, UTC).isoformat(),
        "cancelling": bool(current.get("cancel_at") or current.get("cancel_at_period_end")),
    })  # fmt: skip


@cache
def price_label() -> str:
    """The price as set in Stripe, such as "$5 a month"."""
    price = _stripe().v1.prices.retrieve(config.STRIPE_PRICE_ID)
    amount = f"{price.unit_amount / 100:.2f}".removesuffix(".00")
    money = f"${amount}" if price.currency == "usd" else f"{amount} {price.currency.upper()}"
    return f"{money} a {price.recurring.interval}"


def _customer_id(subscriber: dict) -> str:
    if subscriber["stripe_customer_id"]:
        return subscriber["stripe_customer_id"]
    customer = _stripe().v1.customers.create(
        {"email": subscriber["email"]},
        # Two quick taps must not create two customers.
        {"idempotency_key": f"customer-{subscriber['user_id']}"},
    )
    accounts.link_stripe_customer(subscriber["user_id"], customer.id)
    return customer.id


@cache
def _stripe() -> stripe.StripeClient:
    return stripe.StripeClient(config.STRIPE_SECRET_KEY)
