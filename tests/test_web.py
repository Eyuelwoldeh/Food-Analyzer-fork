"""Sign-in, subscriptions and access. No network: Stripe and Supabase are faked."""

import hashlib
import hmac
import json
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import stripe
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError

import web
from food_analyzer import accounts, billing, config, ui

SETTINGS = {
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
    "SUPABASE_SECRET_KEY": "sb_secret_test",
    "STRIPE_SECRET_KEY": "sk_test_x",
    "STRIPE_WEBHOOK_SECRET": "whsec_test",
    "STRIPE_PRICE_ID": "price_1",
    "SESSION_SECRET": "s" * 32,
    "CONTACT_EMAIL": "help@example.com",
    "PUBLIC_URL": "http://testserver",
}


class FakeStripe(stripe.HTTPClient):
    """Answers the real Stripe library, so its requests are tested too."""

    name = "fake"

    def __init__(self):
        super().__init__()
        self.subscriptions, self.requests = [], []

    def request(self, method, url, headers, post_data=None):
        path = url.split("/v1/")[1].split("?")[0]
        self.requests.append((path, parse_qs(post_data or "")))
        reply = {
            "customers": {"object": "customer", "id": "cus_1"},
            "subscriptions": {"object": "list", "data": self.subscriptions},
            "checkout/sessions": {"id": "cs_1", "url": "https://stripe.test/checkout"},
            "billing_portal/sessions": {"id": "bps_1", "url": "https://stripe.test/portal"},
            "prices/price_1": {
                "id": "price_1", "unit_amount": 500, "currency": "usd",
                "recurring": {"interval": "month"},
            },
        }[path]  # fmt: skip
        return json.dumps(reply), 200, {}

    def close(self):
        pass

    def sent(self, path):
        return [data for sent_path, data in self.requests if sent_path == path]


def subscription(status, **changes):
    item = {"current_period_end": 1800000000}
    return {
        "id": "sub_1", "object": "subscription", "status": status, "customer": "cus_1",
        "trial_start": None, "cancel_at": None, "cancel_at_period_end": False,
        "items": {"object": "list", "data": [item]}, **changes,
    }  # fmt: skip


class WebTest(unittest.TestCase):
    def setUp(self):
        self.row = {
            "user_id": "u1", "email": "a@example.com", "stripe_customer_id": None,
            "status": "none", "has_access": False, "trial_used": False,
        }  # fmt: skip
        self.stripe = FakeStripe()
        client = stripe.StripeClient("sk_test_x", http_client=self.stripe, max_network_retries=0)
        billing.price_label.cache_clear()
        for change in (
            patch.multiple(config, **SETTINGS),
            patch.object(billing, "_stripe", return_value=client),
            patch.object(accounts, "get_subscriber", side_effect=lambda user_id: self.row),
            patch.object(accounts, "save_subscription", side_effect=self.save),
            patch.object(accounts, "link_stripe_customer", side_effect=self.link),
        ):
            change.start()
            self.addCleanup(change.stop)
        self.web = TestClient(
            web.create_app(), follow_redirects=False, raise_server_exceptions=False
        )
        self.web.__enter__()
        self.addCleanup(self.web.__exit__, None, None, None)

    def save(self, customer_id, changes):
        self.assertEqual(customer_id, self.row["stripe_customer_id"])
        has_access = changes["status"] in ("trialing", "active", "past_due")
        self.row = {**self.row, **changes, "has_access": has_access}

    def link(self, user_id, customer_id):
        self.row = {**self.row, "stripe_customer_id": customer_id}

    def sign_in(self):
        with patch.object(accounts, "finish_google_sign_in", return_value="u1") as finish:
            google = self.web.get("/login/google").headers["location"]
            self.assertIn("provider=google", google)
            self.assertIn("code_challenge=", google)
            self.web.get("/auth/callback?code=abc")
            self.assertGreater(len(finish.call_args.args[1]), 40)  # the sign-in secret

    def message(self, kind="customer.subscription.updated", secret="whsec_test"):
        body = json.dumps({
            "id": "evt_1", "object": "event", "type": kind,
            # Deliberately stale: only the customer should be used.
            "data": {"object": subscription("active")},
        })  # fmt: skip
        now = int(time.time())
        digest = hmac.new(secret.encode(), f"{now}.{body}".encode(), hashlib.sha256)
        headers = {"stripe-signature": f"t={now},v1={digest.hexdigest()}"}
        return self.web.post("/stripe/webhook", content=body, headers=headers).status_code

    def test_signed_out_visitors_are_blocked(self):
        self.assertEqual(self.web.get("/app/").headers["location"], "/")
        self.assertEqual(self.web.get("/app/config").status_code, 401)
        upload = self.web.post("/app/gradio_api/upload", files={"files": ("a.jpg", b"x")})
        self.assertEqual(upload.status_code, 401)
        check = self.web.post("/app/gradio_api/queue/join", json={"data": [], "fn_index": 0})
        self.assertEqual(check.status_code, 401)
        self.assertEqual(self.web.post("/subscribe").headers["location"], "/")
        self.assertIn("Free for 30 days, then $5 a month", self.web.get("/").text)

    def test_cancelled_sign_in(self):
        self.assertIn("problem=login", self.web.get("/auth/callback").headers["location"])
        # A code that was not requested from this browser must not sign anyone in.
        reply = self.web.get("/auth/callback?code=stolen")
        self.assertIn("problem=login", reply.headers["location"])

    def test_email_account(self):
        send = lambda email: self.web.post("/code/send", data={"email": email}).headers["location"]
        finish = lambda **form: self.web.post("/code", data=form).headers["location"]
        with (
            patch.object(accounts, "email_code") as email_code,
            patch.object(accounts, "set_password", return_value="u1") as set_password,
        ):
            self.assertEqual(finish(code="123456", password="long enough"), "/signup")
            self.assertIn("problem=email", send("not an email"))
            email_code.assert_not_called()
            self.assertEqual(send(" a@example.com "), "/code")
            self.assertIn("a@example.com", self.web.get("/code").text)
            email_code.side_effect = AuthApiError("x", 429, "over_email_send_rate_limit")
            self.assertEqual(send("a@example.com"), "/code?problem=wait")

            # Neither of these may use up the code.
            self.assertIn("problem=weak", finish(code="123456", password="short"))
            self.assertIn("problem=weak", finish(code="123456", password="é" * 37))
            self.assertIn("problem=code", finish(code="", password="long enough"))
            set_password.assert_not_called()
            set_password.side_effect = AuthApiError("x", 403, "otp_expired")
            self.assertIn("problem=code", finish(code="000000", password="long enough"))
            self.assertEqual(self.web.get("/app/config").status_code, 401)
            set_password.side_effect = None
            self.assertEqual(finish(code="123 456", password="long enough"), "/")
            set_password.assert_called_with("a@example.com", "123456", "long enough")
        self.assertEqual(self.web.get("/app/config").status_code, 200)

    def test_password_sign_in(self):
        form = {"email": "a@example.com", "password": "secret words"}
        with patch.object(accounts, "password_sign_in") as sign_in:
            sign_in.side_effect = AuthApiError("x", 400, "invalid_credentials")
            page = self.web.post("/login", data=form, follow_redirects=True).text
            self.assertIn("don't match", page)
            self.assertIn('value="a@example.com"', page)
            self.assertNotIn("secret words", page)
            sign_in.side_effect = OSError("secret detail")
            with self.assertLogs(web.logger, "ERROR"):
                page = self.web.post("/login", data=form, follow_redirects=True).text
            self.assertIn("couldn't sign you in", page)
            self.assertNotIn("secret detail", page)
            sign_in.side_effect, sign_in.return_value = None, "u1"
            self.assertEqual(self.web.post("/login", data=form).headers["location"], "/")
        self.assertEqual(self.web.get("/app/config").status_code, 200)

    def test_trial_then_cancel_then_no_second_trial(self):
        self.sign_in()
        self.assertIn("Start free trial", self.web.get("/").text)
        self.assertEqual(self.web.get("/app/").headers["location"], "/")

        reply = self.web.post("/subscribe")
        self.assertEqual(reply.headers["location"], "https://stripe.test/checkout")
        order = self.stripe.sent("checkout/sessions")[0]
        self.assertEqual(order["subscription_data[trial_period_days]"], ["30"])
        self.assertEqual(order["line_items[0][price]"], ["price_1"])

        self.stripe.subscriptions = [subscription("trialing", trial_start=1)]
        self.web.get("/account/return")
        self.assertEqual(self.web.get("/").headers["location"], "/app/")
        self.assertIn("Manage subscription", self.web.get("/app/").text)

        # Subscribing again while subscribed must not create a second subscription.
        self.assertIn("portal", self.web.post("/subscribe").headers["location"])

        self.stripe.subscriptions = [subscription("trialing", trial_start=1, cancel_at=1800000000)]
        self.assertEqual(self.message(), 200)
        self.assertTrue(self.row["cancelling"] and self.row["has_access"])

        self.stripe.subscriptions = [subscription("canceled", trial_start=1)]
        self.assertEqual(self.message("customer.subscription.deleted"), 200)
        self.assertFalse(self.row["has_access"])
        page = self.web.get("/").text
        self.assertIn("Subscribe", page)
        self.assertNotIn("Free for", page)
        self.assertNotIn("days free", page)
        self.web.post("/subscribe")
        order = self.stripe.sent("checkout/sessions")[1]
        self.assertNotIn("subscription_data[trial_period_days]", order)
        self.assertEqual(len(self.stripe.sent("customers")), 1)

    def test_stripe_messages(self):
        self.row["stripe_customer_id"] = "cus_1"
        self.assertEqual(self.message(secret="whsec_wrong"), 400)
        self.assertEqual(self.row["status"], "none")
        # An old "active" message arriving late must not reopen a cancelled account.
        self.stripe.subscriptions = [subscription("canceled")]
        for _ in range(2):
            self.assertEqual(self.message(), 200)
            self.assertEqual(self.row["status"], "canceled")
        # A running subscription wins over a newer one that ended.
        self.stripe.subscriptions = [subscription("incomplete_expired"), subscription("past_due")]
        self.message()
        self.assertEqual(self.row["status"], "past_due")

    def test_stripe_failure_shows_a_plain_message(self):
        self.sign_in()
        error = stripe.APIConnectionError("sk_test_x failed")
        with patch.object(billing, "subscribe_url", side_effect=error):
            with self.assertLogs(web.logger, "ERROR"):
                page = self.web.post("/subscribe", follow_redirects=True).text
        self.assertIn("couldn't open the payment page", page)
        self.assertNotIn("sk_test", page)

    def test_database_failure_shows_a_plain_page(self):
        self.sign_in()
        with patch.object(accounts, "get_subscriber", side_effect=OSError("secret detail")):
            for path in ("/", "/app/"):
                reply = self.web.get(path)
                self.assertEqual(reply.status_code, 500)
                self.assertIn("try again", reply.text)
                self.assertNotIn("secret detail", reply.text)

    def test_pages_do_not_name_our_suppliers(self):
        self.row["has_access"] = True
        self.sign_in()
        for path in ("/privacy", "/contact", "/?problem=x", "/login", "/signup", "/app/", "/app/config"):
            page = self.web.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertNotRegex(page.text, r"(?i)openai|gpt-|ollama|supabase|stripe")

    def test_contact_page(self):
        self.assertIn('href="/contact"', self.web.get("/").text)
        page = self.web.get("/contact").text
        for text in ("BYNN Labs LLC", "tel:+16125995116", "mailto:help@example.com"):
            self.assertIn(text, page)

    def test_sign_out(self):
        self.row["has_access"] = True
        self.sign_in()
        self.assertEqual(self.web.get("/app/").status_code, 200)
        self.web.post("/logout")
        self.assertEqual(self.web.get("/app/config").status_code, 401)


class AccessTest(unittest.TestCase):
    def test_refused_checks_never_reach_the_ai(self):
        app = ui.build_app(refusal=web.refusal)
        steps = {block.fn.__name__: block.fn for block in app.fns.values() if block.fn}
        request = unittest.mock.Mock(username="u1")
        with (
            patch.object(ui, "analyze_meal") as meal,
            patch.object(ui, "analyze_photo") as photo,
            patch.object(ui, "analyze_barcode") as barcode,
            patch.object(ui, "open_photo"),
            patch.object(ui, "read_barcode", return_value="1"),
            patch.object(accounts, "use_check") as use_check,
        ):
            for answer, text in [("no_access", "isn't active"), ("limit", "midnight")]:
                use_check.return_value = answer
                shown = [
                    list(steps["check_text"]("rice", "gpt-4o-mini", request))[-1][0],
                    list(steps["check_photo"]("missing.jpg", request))[-1][0],
                    list(steps["check_barcode"]("missing.jpg", request))[-1][0],
                ]
                for html in shown:
                    self.assertIn(text.replace("'", "&#x27;"), html)
            use_check.side_effect = OSError("database down")  # must fail closed
            with self.assertLogs(web.logger, "ERROR"):
                list(steps["check_text"]("rice", "gpt-4o-mini", request))
            meal.assert_not_called()
            photo.assert_not_called()
            barcode.assert_not_called()

    def test_refuses_to_start_without_settings(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertIn("SUPABASE_SECRET_KEY", config.missing_for_web())


if __name__ == "__main__":
    unittest.main()
