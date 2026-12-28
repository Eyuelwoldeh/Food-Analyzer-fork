"""The plain pages around the analyzer: home and privacy."""

from html import escape

from . import config

STYLE = """
:root { --page: #fff; --ink: #141414; --soft: #555; }
@media (prefers-color-scheme: dark) { :root { --page: #1b1b1a; --ink: #f2f2f0; --soft: #b4b4b0; } }
body { background: var(--page); color: var(--ink); font: 1.1rem/1.5 "Atkinson Hyperlegible", system-ui, sans-serif;
  max-width: 620px; margin: 0 auto; padding: 44px 20px 32px; }
h1 { font-size: 2.3rem; line-height: 1.15; margin: 0 0 .6rem; }
h2 { font-size: 1.3rem; border-top: 5px solid var(--ink); padding-top: 12px; margin: 32px 0 .3rem; }
a { color: inherit; }
.action { display: inline-block; font: inherit; font-weight: 700; background: var(--ink); color: var(--page);
  border: 0; padding: 14px 22px; text-decoration: none; cursor: pointer; }
.link { font: inherit; background: none; border: 0; padding: 8px 0; color: inherit; text-decoration: underline; cursor: pointer; }
.action:hover { text-decoration: underline; text-underline-offset: 3px; }
:focus-visible { outline: 3px solid var(--ink); outline-offset: 2px; }
.notice { border: 2px solid var(--ink); padding: 12px 14px; }
.soft, footer { color: var(--soft); font-size: 1rem; }
footer { margin-top: 40px; }
"""

PROBLEMS = {
    "login": "We couldn't sign you in. Please try again.",
    "payment": "We couldn't open the payment page. Please try again in a few minutes.",
}

# Shown above the analyzer, inside the Gradio page.
ACCOUNT_LINKS = """
<form method="post"><button formaction="/manage">Manage subscription</button>
<button formaction="/logout">Sign out</button></form>"""


def home(price: str, subscriber: dict | None = None, problem: str = "") -> str:
    trial = f"Free for {config.TRIAL_DAYS} days, then {price} until you cancel."
    if subscriber is None:
        action = '<a class="action" href="/login">Continue with Google</a>'
        terms = f"{trial} You'll need a card to start the trial."
    else:
        if subscriber["trial_used"]:
            label, terms = "Subscribe", f"{price[:1].upper()}{price[1:]} until you cancel."
        else:
            label, terms = "Start free trial", f"{trial} You can cancel at any time before then."
        action = f"""
<form method="post"><button class="action" formaction="/subscribe">{label}</button>
<p class="soft">Signed in as {escape(subscriber["email"])}.
<button class="link" formaction="/logout">Sign out</button></p></form>"""
    notice = PROBLEMS.get(problem, "")
    if notice:
        notice = f'<p class="notice" role="alert">{notice}</p>'
    return _page("Diabetes food analyzer", f"""{notice}
<h1>See how a meal may affect your blood sugar</h1>
<p>Type what you're eating, scan a barcode or take a photo. You'll see the carbs, sugar
and glycemic load of each food, and which one matters most.</p>
<p>{escape(terms)}</p>
{action}
<p class="soft">Results are estimates, not medical advice. Don't use them to dose insulin.</p>""")


def privacy() -> str:
    contact = escape(config.CONTACT_EMAIL)
    return _page("Privacy", f"""
<h1>Privacy</h1>
<h2>What we keep</h2>
<p>Your email address, your subscription status, and how many meals you checked on the last
day you used the app. We don't save your meals or photos.</p>
<h2>Who else handles your information</h2>
<ul>
<li>OpenAI receives the meals you type and your meal photos, to identify the food. Barcodes
are read by our own server. Location details are removed from photos before they are sent.</li>
<li>The US Department of Agriculture receives food names and barcode numbers, without
anything that identifies you.</li>
<li>Google confirms who you are when you sign in.</li>
<li>Stripe handles your card and payments. We never see your card number.</li>
<li>Supabase stores your account, and Render runs the website.</li>
</ul>
<h2>Cookies</h2>
<p>We use one cookie, to keep you signed in.</p>
<h2>Deleting your account</h2>
<p>Email <a href="mailto:{contact}">{contact}</a> and we'll cancel any subscription and
delete your account.</p>""")


def unavailable() -> str:
    return _page("Something went wrong", """
<h1>This page isn't working right now</h1>
<p>Please try again in a few minutes.</p>""")


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&display=swap">
<style>{STYLE}</style></head>
<body><main>{body}</main>
<footer><a href="/">Home</a> &nbsp; <a href="/privacy">Privacy</a></footer></body></html>"""
