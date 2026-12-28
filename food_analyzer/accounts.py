"""Google sign-in and the subscriber table, both through Supabase."""

from functools import cache

from supabase import Client, ClientOptions, create_client
from supabase_auth import SyncMemoryStorage

from . import config


def start_google_sign_in(return_url: str) -> tuple[str, str]:
    """Return the page to send the visitor to, and a secret to finish with."""
    storage = SyncMemoryStorage()
    auth = _login_client(storage).auth
    page = auth.sign_in_with_oauth(
        {"provider": "google", "options": {"redirect_to": return_url}}
    ).url
    # The only thing stored at this point is the secret for this sign-in.
    (verifier,) = storage.storage.values()
    return page, verifier


def finish_google_sign_in(code: str, verifier: str, return_url: str) -> str:
    """Record the visitor as a user and return their ID."""
    auth = _login_client(SyncMemoryStorage()).auth
    user = auth.exchange_code_for_session(
        {"auth_code": code, "code_verifier": verifier, "redirect_to": return_url}
    ).user
    _table().upsert({"user_id": user.id, "email": user.email}).execute()
    return user.id


def get_subscriber(user_id: str) -> dict | None:
    rows = _table().select("*").eq("user_id", user_id).execute().data
    return rows[0] if rows else None


def link_stripe_customer(user_id: str, customer_id: str) -> None:
    _table().update({"stripe_customer_id": customer_id}).eq("user_id", user_id).execute()


def save_subscription(customer_id: str, changes: dict) -> None:
    _table().update(changes).eq("stripe_customer_id", customer_id).execute()


def use_check(user_id: str) -> str:
    """Count one meal check. Returns "ok", "limit" or "no_access"."""
    query = {"p_user_id": user_id, "p_limit": config.DAILY_CHECKS}
    return _database().rpc("use_check", query).execute().data


def _login_client(storage: SyncMemoryStorage) -> Client:
    # A client remembers who signed in, so each sign-in gets its own.
    options = ClientOptions(flow_type="pkce", storage=storage, auto_refresh_token=False)
    return create_client(config.SUPABASE_URL, config.SUPABASE_PUBLISHABLE_KEY, options)


@cache
def _database() -> Client:
    return create_client(config.SUPABASE_URL, config.SUPABASE_SECRET_KEY)


def _table():
    return _database().table("subscribers")
