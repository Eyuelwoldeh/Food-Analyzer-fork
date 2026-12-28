"""Sign-in with Google or email, and the subscriber table, all through Supabase."""

from functools import cache

from supabase import Client, ClientOptions, create_client
from supabase_auth import SyncMemoryStorage, User
from supabase_auth.errors import AuthError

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
    return _record(user)


def email_code(email: str) -> None:
    """Email a code to this address, for a new account or a forgotten password.

    Both work the same way, so the page never reveals who has an account.
    """
    _email_login().sign_in_with_otp({"email": email})


def set_password(email: str, code: str, password: str) -> str:
    """Set the password of whoever received the emailed code, and return their ID.

    A password is only ever set here, so nobody can set one on another
    person's address.
    """
    auth = _email_login()
    user = auth.verify_otp({"email": email, "token": code, "type": "email"}).user
    try:
        auth.update_user({"password": password})
    except AuthError as error:
        if error.code != "same_password":  # they remembered it after all
            raise
    return _record(user)


def password_sign_in(email: str, password: str) -> str:
    """Return the user's ID. Raises AuthError if the email or password is wrong."""
    login = {"email": email, "password": password}
    return _record(_email_login().sign_in_with_password(login).user)


def _record(user: User) -> str:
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


def _email_login():
    # ponytail: Supabase limits attempts per address, and sees all of ours as coming
    # from this server. If customers hit that, forward theirs with Sb-Forwarded-For.
    return _login_client(SyncMemoryStorage(), flow="implicit").auth


def _login_client(storage: SyncMemoryStorage, flow: str = "pkce") -> Client:
    # A client remembers who signed in, so each sign-in gets its own.
    options = ClientOptions(flow_type=flow, storage=storage, auto_refresh_token=False)
    return create_client(config.SUPABASE_URL, config.SUPABASE_PUBLISHABLE_KEY, options)


@cache
def _database() -> Client:
    return create_client(config.SUPABASE_URL, config.SUPABASE_SECRET_KEY)


def _table():
    return _database().table("subscribers")
