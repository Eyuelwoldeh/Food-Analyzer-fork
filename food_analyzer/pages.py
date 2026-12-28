"""The plain pages around the analyzer: home, sign-in, privacy and contact."""

from html import escape
from pathlib import Path

from . import config

NAME = "Food Analyzer"
COMPANY = "BYNN Labs LLC"
PHONE = "612-599-5116"
STYLE = Path(__file__).with_name("pages.css").read_text(encoding="utf-8")

PROBLEMS = {
    "login": "We couldn't sign you in. Please try again.",
    "password": "That email and password don't match. Try again, or choose “Forgot password”.",
    "email": "That email address doesn't look right. Please check it.",
    "code": "That code is wrong or has expired. Check the newest email, or ask for a new code.",
    "weak": f"Please choose a longer password, with at least {config.MIN_PASSWORD_LENGTH} characters.",
    "wait": "Please wait a minute before asking for another code.",
    "busy": "Too many people are signing in right now. Please try again in a few minutes.",
    "payment": "We couldn't open the payment page. Please try again in a few minutes.",
}

# Shown above the analyzer, inside the Gradio page.
ACCOUNT_LINKS = f"""
<form method="post"><strong>{NAME}</strong><button formaction="/manage">Manage subscription</button>
<button formaction="/logout">Sign out</button></form>"""


# A real result from the analyzer, using USDA's figures.
EXAMPLE = """
<section class="facts" aria-label="Example result">
<div class="facts-title">Meal Facts</div>
<p class="meal">1 can of coke and 1 cup of rice</p>
<p class="small">Estimated for this meal</p>
<div class="total"><span>Glycemic load</span><b>49</b></div>
<p class="verdict">Likely to raise blood sugar sharply</p>
<div class="levels"><span style="--level:#3c8a4e">Low</span><span style="--level:#e0a526">Medium</span
><span style="--level:#d9652b">High</span><span style="--level:#b3261e">Very high</span></div>
<table><thead><tr><th>Food</th><th>Carbs</th><th>Sugar</th><th>Load</th></tr></thead>
<tbody><tr><th>Coke, 1 can</th><td>36.8 g</td><td>35.3 g</td><td>18.4</td></tr>
<tr><th>Rice, 1 cup</th><td>42.0 g</td><td>0.1 g</td><td>30.2</td></tr></tbody></table>
<p class="tip">With half the rice, the load would drop from 49 to 34.</p>
</section>"""

WAYS = """
<section class="wrap section" id="how"><h2>Three ways to check a meal</h2><div class="ways">
<div><svg aria-hidden="true" width="120" height="90"><path d="M8 26h104v38H8zM22 45h48M82 35v20"/></svg>
<h3>Type it</h3><p>“2 slices of toast and an orange juice” is enough. Add amounts if you know them.</p></div>
<div><svg aria-hidden="true" width="120" height="90"><path d="M12 18v54M35 18v54M58 18v54M81 18v54M105 18v54" stroke-width="8"/><path d="M22 18v54M46 18v54M69 18v54M92 18v54" stroke-width="3"/></svg>
<h3>Scan it</h3><p>Photograph the barcode on a package to look up that product.</p></div>
<div><svg aria-hidden="true" width="120" height="90"><circle cx="60" cy="45" r="36"/><circle cx="60" cy="45" r="22"/><path d="M8 14v62M112 14v62"/></svg>
<h3>Photograph it</h3><p>Take a picture of your plate. Then tap Less or More to match how much you ate.</p></div>
</div></section>"""

QUESTIONS = """
<section class="wrap section" id="questions"><h2>Questions</h2><div class="questions">
<div><h3>Where do the numbers come from?</h3><p>Carbs and sugar come from the US Department of
Agriculture's food database. Portions are typical sizes unless you give an amount.</p></div>
<div><h3>What is glycemic load?</h3><p>An estimate of how much a portion raises blood sugar. It
combines how fast the carbs are absorbed with how many grams you eat.</p></div>
<div><h3>Do you save my meals or photos?</h3><p>No. An LLM (a type of AI) identifies the food, then
we delete our copy of each photo. <a href="/privacy">Read more about privacy</a>.</p></div>
<div><h3>Can I use it to dose insulin?</h3><p>No. Results are estimates, not medical advice. Talk to
your care team about dosing.</p></div>
</div></section>"""


def home(price: str, subscriber: dict | None = None, problem: str = "") -> str:
    days = config.TRIAL_DAYS
    price = escape(price)
    trial_used = bool(subscriber and subscriber["trial_used"])
    if trial_used:
        heading, terms = f"One plan, {price}", "Welcome back. Pay monthly and cancel any time."
        summary = f"{price[:1].upper()}{price[1:]}. Cancel any time."
    else:
        heading = f"Free for {days} days, then {price}"
        terms = "You'll need a card to start the trial. Cancel before it ends and you won't be charged."
        summary = f"{days} days free, then {price}. Cancel any time."

    if subscriber:
        label = "Subscribe" if trial_used else "Start free trial"
        first = second = (
            f'<form method="post" action="/subscribe"><button class="action">{label}</button></form>'
        )
        account = '<form method="post" action="/logout"><button class="link account">Sign out</button></form>'
        summary += f"<br>Signed in as {escape(subscriber['email'])}."
    else:
        first = f'<a class="action" href="/signup">Try it free for {days} days</a>'
        second = '<a class="action" href="/signup">Create your account</a>'
        account = '<a class="account" href="/login">Sign in</a>'

    notice = _notice(problem)
    if notice:
        notice = f'<div class="wrap">{notice}</div>'
    nav = f"""<nav><a href="#how">How it works</a><a href="#price">Price</a>
<a href="#questions">Questions</a>{account}</nav>"""
    return _page(
        f"{NAME}: check how a meal may affect your blood sugar",
        f"""{notice}<div class="cloth"><div class="wrap split">
<section class="pitch"><h1>A nutrition label for whatever is on your plate</h1>
<p class="lead">See the carbs, sugar and glycemic load of a meal before you eat it. Made for
people watching their blood sugar.</p>{first}<p class="soft">{summary}</p></section>
{EXAMPLE}</div></div>{WAYS}
<section class="price" id="price"><div class="wrap split"><div><h2>{heading}</h2><p>{terms}</p>{second}</div>
<ul><li>Typed meals, barcodes and meal photos</li><li>Up to {config.DAILY_CHECKS} checks a day</li>
<li>Meals and photos aren't saved</li><li>Cancel yourself, online</li></ul></div></section>{QUESTIONS}""",
        nav,
    )


def login(email: str = "", problem: str = "") -> str:
    return _sign_in_page("Sign in", problem, f"""{GOOGLE}
<form method="post" action="/login">{_email_field(email)}
{_password_field("Password", "current-password")}
<button class="action">Sign in</button></form>
<p><a href="/forgot">Forgot password</a></p>
<p>New here? <a href="/signup">Create an account</a></p>""")


def signup(email: str = "", problem: str = "") -> str:
    return _sign_in_page("Create your account", problem, f"""{GOOGLE}
<form method="post" action="/code/send">{_email_field(email)}
<p class="soft">We'll email you a code. Then you choose a password.</p>
<button class="action">Email me a code</button></form>
<p>Already have an account? <a href="/login">Sign in</a></p>""")


def forgot(email: str = "") -> str:
    return _sign_in_page("Forgot your password?", "", f"""
<p>We'll email you a code. Then you choose a new password.</p>
<form method="post" action="/code/send">{_email_field(email)}
<button class="action">Email me a code</button></form>
<p><a href="/login">Back to sign in</a></p>""")


def enter_code(email: str, problem: str = "") -> str:
    email = escape(email)
    return _sign_in_page("Check your email", problem, f"""
<p>We sent a code to <b>{email}</b>. It can take a minute. If you don't see it, look in your
spam folder.</p>
<form method="post" action="/code"><input class="hidden" type="email" autocomplete="username"
value="{email}" readonly tabindex="-1" aria-hidden="true">
<label for="code">Code from the email</label>
<input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="20" required>
{_password_field("Choose a password", "new-password")}
<p class="soft">At least {config.MIN_PASSWORD_LENGTH} characters. A few words together are easy to remember.</p>
<button class="action">Save password and continue</button></form>
<form method="post" action="/code/send"><input type="hidden" name="email" value="{email}">
<button class="link">Send a new code</button></form>
<p><a href="/signup">Use a different email</a></p>""")


GOOGLE = """<a class="action google" href="/login/google">Continue with Google</a>
<p class="or">or use your email</p>"""


def _email_field(email: str) -> str:
    return f"""<label for="email">Email address</label>
<input id="email" name="email" type="email" autocomplete="username" maxlength="254" required value="{escape(email)}">"""


def _password_field(label: str, kind: str) -> str:
    shortest = f'minlength="{config.MIN_PASSWORD_LENGTH}"' if kind == "new-password" else ""
    return f"""<label for="password">{label}</label>
<input id="password" name="password" type="password" autocomplete="{kind}" {shortest} maxlength="72" required>
<label class="show"><input type="checkbox"
onchange="document.getElementById('password').type = this.checked ? 'text' : 'password'"> Show password</label>"""


def _sign_in_page(heading: str, problem: str, body: str) -> str:
    return _page(f"{heading}: {NAME}", f"""<div class="cloth"><div class="wrap">
<section class="pitch sign-in"><h1>{heading}</h1>{_notice(problem)}{body}</section></div></div>""")


def _notice(problem: str) -> str:
    text = PROBLEMS.get(problem)
    return f'<p class="notice" role="alert">{text}</p>' if text else ""


def privacy() -> str:
    contact = escape(config.CONTACT_EMAIL)
    return _page(f"Privacy: {NAME}", f"""<div class="wrap document">
<h1>Privacy</h1>
<p>{NAME} is run by {COMPANY}.</p>
<h2>What we keep</h2>
<p>Your email address, your subscription status, and how many meals you checked on the last
day you used the app. We don't save your meals or photos.</p>
<h2>How your information is used</h2>
<p>We use outside companies to run the app. We share only what each one needs to do its job:</p>
<ul>
<li>Identifying food: the meals you type and your meal photos are processed by an outside AI
service. We remove location details from photos first, and don't send your name or email.</li>
<li>Looking up nutrition: food names and barcode numbers, without anything that identifies you.</li>
<li>Signing in: your email address. If you choose a password, only a scrambled version is
stored, which we can't read.</li>
<li>Payments: a payment company handles your card. We never see your card number.</li>
<li>Hosting: storing your account and running the website.</li>
</ul>
<h2>Cookies</h2>
<p>We use one cookie, to keep you signed in.</p>
<h2>Deleting your account</h2>
<p>Email <a href="mailto:{contact}">{contact}</a> and we'll cancel any subscription and
delete your account.</p></div>""")


def contact() -> str:
    email = escape(config.CONTACT_EMAIL)
    return _page(f"Contact: {NAME}", f"""<div class="wrap document contact">
<h1>Contact us</h1>
<p>{NAME} is run by <b>{COMPANY}</b>.</p>
<h2>Phone</h2>
<p><a href="tel:+1{PHONE.replace("-", "")}">{PHONE}</a></p>
<h2>Email</h2>
<p><a href="mailto:{email}">{email}</a></p></div>""")


def unavailable() -> str:
    return _page("Something went wrong", """<div class="wrap document">
<h1>This page isn't working right now</h1>
<p>Please try again in a few minutes.</p></div>""")


def _page(title: str, body: str, nav: str = "") -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="See the carbs, sugar and glycemic load of a meal by typing it, scanning a barcode or taking a photo.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath fill='%23141414' d='M0 0h32v32H0z'/%3E%3Cpath fill='%23fff' d='M5 5h22v7H5zM5 15h22v3H5zM5 21h22v2H5zM5 26h14v2H5z'/%3E%3C/svg%3E">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@900&family=Atkinson+Hyperlegible:wght@400;700&display=swap">
<style>{STYLE}</style></head>
<body><header class="top"><div class="wrap"><a class="brand" href="/">{NAME}</a>{nav}</div></header>
<main>{body}</main>
<footer><div class="wrap"><span>{NAME} by {COMPANY}. Estimates only, not medical advice.</span>
<nav><a href="/privacy">Privacy</a><a href="/contact">Contact</a></nav></div></footer></body></html>"""
