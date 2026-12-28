"""The hosted version: sign-in and subscriptions around the analyzer.

Run with: python web.py
"""

import logging
import re
from datetime import timedelta

import gradio as gr
import stripe
import uvicorn
from fastapi import FastAPI, Form, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from food_analyzer import accounts, billing, config, pages, ui

logger = logging.getLogger(__name__)

MAX_EMAIL_LENGTH = 254

REFUSALS = {
    "limit": "You've used all of today's meal checks. They reset at midnight UTC.",
    "no_access": "Your subscription isn't active. Reload this page to subscribe.",
}

# Supabase's error codes, and the message in pages.PROBLEMS that explains each.
SIGN_IN_PROBLEMS = {
    "invalid_credentials": "password",
    "otp_expired": "code",  # also means the code is wrong
    "weak_password": "weak",
    "email_address_invalid": "email",
    "over_email_send_rate_limit": "wait",
    "over_request_rate_limit": "busy",
}


def signed_in_user(request: Request) -> str | None:
    return request.session.get("user_id")


def current_subscriber(request: Request) -> dict | None:
    user_id = signed_in_user(request)
    return accounts.get_subscriber(user_id) if user_id else None


def refusal(user_id: str) -> str | None:
    """Count a meal check, or return why it is not allowed."""
    try:
        return REFUSALS.get(accounts.use_check(user_id))
    except Exception:
        logger.exception("Could not check a subscription")
        return "We can't check your subscription right now. Please try again in a few minutes."


def go(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def create_app() -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    callback_url = f"{config.PUBLIC_URL}/auth/callback"

    @app.middleware("http")
    async def send_visitors_home(request: Request, call_next):
        """Show the home page, not a bare error, to people without a subscription."""
        if request.url.path.rstrip("/") == "/app":
            subscriber = await run_in_threadpool(current_subscriber, request)
            if not (subscriber and subscriber["has_access"]):
                return go("/")
        return await call_next(request)

    # Added last so it runs first: the function above needs the session.
    app.add_middleware(
        SessionMiddleware,
        secret_key=config.SESSION_SECRET,
        max_age=int(timedelta(days=30).total_seconds()),
        https_only=config.PUBLIC_URL.startswith("https://"),
    )

    @app.exception_handler(Exception)
    def unexpected_problem(request: Request, error: Exception):
        return HTMLResponse(pages.unavailable(), status_code=500)  # the cause is logged

    @app.api_route("/health", methods=["GET", "HEAD"])
    def health():
        return PlainTextResponse("ok")

    @app.get("/")
    def home(request: Request, problem: str = ""):
        subscriber = current_subscriber(request)
        if subscriber and subscriber["has_access"] and not problem:
            return go("/app/")
        return HTMLResponse(pages.home(billing.price_label(), subscriber, problem))

    @app.get("/privacy")
    def privacy():
        return HTMLResponse(pages.privacy())

    def sign_in(request: Request, user_id: str) -> RedirectResponse:
        request.session.clear()
        request.session["user_id"] = user_id
        return go("/")

    def problem_with(error: Exception) -> str:
        problem = SIGN_IN_PROBLEMS.get(getattr(error, "code", None))
        if not problem:
            logger.error("Email sign-in failed", exc_info=error)
        return problem or "login"

    @app.get("/contact")
    def contact():
        return HTMLResponse(pages.contact())

    @app.get("/login")
    def login_page(request: Request, problem: str = ""):
        return HTMLResponse(pages.login(request.session.get("email", ""), problem))

    @app.post("/login")
    def login(request: Request, email: str = Form(""), password: str = Form("")):
        request.session["email"] = email = email.strip()[:MAX_EMAIL_LENGTH]
        if not (email and password):
            return go("/login?problem=password")
        try:
            return sign_in(request, accounts.password_sign_in(email, password))
        except Exception as error:
            return go(f"/login?problem={problem_with(error)}")

    @app.get("/signup")
    def signup_page(request: Request, problem: str = ""):
        return HTMLResponse(pages.signup(request.session.get("email", ""), problem))

    @app.get("/forgot")
    def forgot_page(request: Request):
        return HTMLResponse(pages.forgot(request.session.get("email", "")))

    @app.post("/code/send")
    def send_code(request: Request, email: str = Form("")):
        request.session["email"] = email = email.strip()[:MAX_EMAIL_LENGTH]
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return go("/signup?problem=email")
        try:
            accounts.email_code(email)
        except Exception as error:
            problem = problem_with(error)
            # "Wait" means a code went out moments ago, so they can still enter it.
            page = "/code" if problem == "wait" else "/signup"
            return go(f"{page}?problem={problem}")
        return go("/code")

    @app.get("/code")
    def code_page(request: Request, problem: str = ""):
        email = request.session.get("email")
        return HTMLResponse(pages.enter_code(email, problem)) if email else go("/signup")

    @app.post("/code")
    def finish_code(request: Request, code: str = Form(""), password: str = Form("")):
        email = request.session.get("email")
        if not email:  # they came back days later, or in another browser
            return go("/signup")
        # Checked first, because each code works only once. Supabase's limit is 72 bytes.
        if len(password) < config.MIN_PASSWORD_LENGTH or len(password.encode()) > 72:
            return go("/code?problem=weak")
        code = re.sub(r"\D", "", code)
        if not code:
            return go("/code?problem=code")
        try:
            return sign_in(request, accounts.set_password(email, code, password))
        except Exception as error:
            return go(f"/code?problem={problem_with(error)}")

    @app.get("/login/google")
    def google_login(request: Request):
        page, request.session["sign_in"] = accounts.start_google_sign_in(callback_url)
        return go(page)

    @app.get("/auth/callback")
    def finish_login(request: Request, code: str = ""):
        verifier = request.session.pop("sign_in", None)
        if not (code and verifier):  # they pressed Cancel, or the link is old
            return go("/login?problem=login")
        try:
            user_id = accounts.finish_google_sign_in(code, verifier, callback_url)
        except Exception:
            logger.exception("Sign-in failed")
            return go("/login?problem=login")
        return sign_in(request, user_id)

    @app.post("/logout")
    def logout(request: Request):
        request.session.clear()
        return go("/")

    @app.post("/subscribe")
    def subscribe(request: Request):
        return open_stripe(request, billing.subscribe_url)

    @app.post("/manage")
    def manage(request: Request):
        return open_stripe(request, billing.manage_url)

    def open_stripe(request: Request, get_url):
        subscriber = current_subscriber(request)
        if not subscriber:
            return go("/")
        try:
            return go(get_url(subscriber))
        except stripe.StripeError:
            logger.exception("Could not open a Stripe page")
            return go("/?problem=payment")

    @app.get("/account/return")
    def back_from_stripe(request: Request):
        """Read the new status now, in case Stripe's message is still on its way."""
        subscriber = current_subscriber(request)
        if subscriber and subscriber["stripe_customer_id"]:
            try:
                billing.refresh(subscriber["stripe_customer_id"])
            except stripe.StripeError:
                logger.exception("Could not refresh a subscription")
        return go("/")

    @app.post("/stripe/webhook")
    async def stripe_message(request: Request):
        signature = request.headers.get("stripe-signature", "")
        try:
            await run_in_threadpool(billing.handle_message, await request.body(), signature)
        except (ValueError, stripe.SignatureVerificationError):
            return PlainTextResponse("Invalid message", status_code=400)
        return PlainTextResponse("ok")

    return gr.mount_gradio_app(
        app,
        ui.build_app(refusal=refusal, header=pages.ACCOUNT_LINKS),
        path="/app",
        auth_dependency=signed_in_user,
        max_file_size="20mb",
        theme=ui.THEME,
        css_paths=ui.STYLE_FILE,
        head=ui.HEAD,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # logs user IDs in URLs
    if missing := config.missing_for_web():
        raise SystemExit(f"Set these first (see .env.example): {', '.join(missing)}")
    uvicorn.run(
        create_app(),
        host="0.0.0.0",
        port=config.PORT,
        # The host's proxy terminates HTTPS and passes on the visitor's address.
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
