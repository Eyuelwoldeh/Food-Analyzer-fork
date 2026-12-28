# Plan: logins and subscriptions on free plans

Status: approved 2026-12-28. Setup steps are in [deploy.md](deploy.md).

## Goal

People open the food analyzer on their phone, sign in with Google, start a one-month
free trial, and then pay monthly. They can cancel by themselves. The fixed cost is $0
until there are paying customers.

**Not included:** saved meals, email/password login, desktop sync, app store apps,
yearly plans, coupons, an admin page (the Supabase and Stripe dashboards cover it).

## Approaches considered

| Approach | Trade-off |
|---|---|
| **Supabase + Stripe (chosen)** | Login and database in one place. Free to build on, $25/month later. |
| Turso + Stripe | Cheaper database, but login must be added separately. Being acquired by Supabase. |
| Stripe + Google login, no database | Fewest parts, but no place for daily limits or saved meals later. |

## What a customer sees

```
Home page ──> Continue with Google ──> Start free trial ──> Stripe's card page ──> Food analyzer
(price, privacy)                       (skipped if already subscribed)              (Manage subscription, Sign out)
```

- Trial or subscription ended: they see "Subscribe" instead of the analyzer.
- Daily limit reached: "You've used today's 30 meal checks. Come back tomorrow."
- Cancelling: "Manage subscription" opens Stripe's page. Access lasts until the period ends.

## How it fits together

- **Render** runs the Python app.
- **Supabase** handles Google sign-in and stores one row per subscriber.
- **Stripe** takes cards, charges monthly, sends the trial reminder and handles cancelling.
  Card details never reach our app or database.
- **Stripe tells our app** when a subscription changes. The app then asks Stripe for the
  subscription's current state and saves that. Repeated or out-of-order messages therefore
  do no harm, and no table of past events is needed.

## Database

One table and one function, in `database/schema.sql`:

| Column | Purpose |
|---|---|
| `user_id` | Supabase login ID (primary key) |
| `email` | To recognise the customer |
| `stripe_customer_id` | Link to Stripe |
| `status` | `none`, `trialing`, `active`, `past_due`, `canceled`, ... |
| `trial_used` | Stops a second free trial on the same login |
| `access_ends_at` | End of the trial or paid period |
| `cancelling` | They cancelled, but the period has not ended |
| `checks_today`, `checks_date` | Daily limit |

`use_check(user_id, limit)` confirms the subscription and counts the check in one step, so
two quick taps cannot get past the limit. Row Level Security is on with no public
access: only our server, using the secret key, can read or change the table.

## Code changes

| File | Change |
|---|---|
| `web.py` (new) | Hosted version: home, privacy, login, checkout and Stripe message routes, with the analyzer at `/app`. Refuses to start if a setting is missing, so it can never run without login by accident. |
| `food_analyzer/accounts.py` (new) | Google sign-in through Supabase, and the subscriber row |
| `food_analyzer/billing.py` (new) | Stripe checkout, manage page, and reading subscription state |
| `database/schema.sql` (new) | The table and function above |
| `food_analyzer/ui.py` | Checks access before each meal or photo; adds account links; hides Settings when hosted |
| `food_analyzer/usda.py` | Prefers USDA's generic foods over branded ones (fixes Coke at 0 g sugar) |
| `food_analyzer/config.py`, `.env.example`, `requirements.txt`, `README.md` | New settings, packages (`supabase`, `stripe`, `itsdangerous`) and setup steps |
| `.python-version` (new) | Keeps Render on Python 3.12, the version tested here |
| `render.yaml`, `docs/deploy.md` (new) | Hosting settings and setup steps, so any computer can deploy it |
| `tests/` | Tests listed below |

`python app.py` keeps working on your own computer exactly as now, without login.

## Security

- Sign-in sets a signed, HTTPS-only cookie. It holds the login ID, never a Supabase key.
- Access is checked on the server for every meal and photo, not only by hiding the page.
- Stripe messages are rejected unless their signature is valid.
- Secret keys live only in Render's settings, never in GitHub.
- Meals and photos are not saved by us. They still pass through OpenAI, and food names go to
  USDA; the privacy page must say so.

## Steps

Work happens on a new branch, `subscriptions`, starting from `phone-scanner`.

1. **Fix food matching.** Done when typed "coke", "banana" and "rice" give sensible values
   from the live USDA service.
2. **Login and database.** Done when a signed-out visitor is blocked from the page, uploads
   and meal checks, and a real Google account can sign in and out.
3. **Payments, in Stripe's test mode.** Done when trial, payment, failed payment and
   cancellation each change access correctly, using Stripe's test cards.
4. **Access and daily limit.** Done when an ended trial blocks both typed meals and photos.
5. **Put it online.** Done when the whole journey works on an iPhone and an Android phone,
   including a real barcode and a real meal photo.
6. **Go live.** Privacy page checked, Stripe switched to live mode, one real payment made
   and refunded.

Automated tests cover: signed-out blocking, expired and active access, the daily limit,
fake Stripe messages, repeated and out-of-order Stripe messages, no second trial, and food
matching. Existing tests must keep passing.

## What you need to set up

I'll give exact clicks for each when we reach it. Enter keys yourself, not in chat.

| Account | Needed for | At step |
|---|---|---|
| USDA API key (free) | Food lookups; the shared demo key runs out quickly | 1 |
| Supabase project | Login and database | 2 |
| Google Cloud project | "Continue with Google" | 2 |
| Stripe | Payments. Going live needs the owner's business and bank details | 3 |
| Render, connected to GitHub | Hosting | 5 |
| OpenAI key with a monthly spending limit | Reading meals | 5 |

Whoever will own the business should own these accounts.

## Limits of the free version

- Render's free server sleeps after 15 quiet minutes and takes about a minute to wake.
  Render says not to use it for production, so it is for building and early testers.
- Free Supabase has no backups and pauses after a week without activity.
- Google's sign-in page shows a `supabase.co` address. Showing our own name and logo needs
  Google's brand check; our own address there needs a paid Supabase plan and add-on.
- OpenAI usage always costs money.

**Before charging real customers:** move Render to Starter (about $7/month) and Supabase to
Pro ($25/month). No code changes are expected for either.

## Already checked

In a temporary copy with the planned library versions:

- With login attached, signed-out requests to the page, its settings, uploads and meal checks
  were all refused (401), and a signed-in request got through.
- The app plus the new libraries peaked at 186 MB on a Mac; Render's free server has 512 MB.
  Large photos and several users at once were not measured.
- Supabase's Python library builds a correct-looking Google sign-in link. A real sign-in is
  untested until the accounts exist.

## Decisions to confirm

| Decision | Default if you just say "go" |
|---|---|
| Price | $5/month as a placeholder in test mode; you choose before going live |
| Card needed to start the trial? | Yes. It limits throwaway sign-ups that cost OpenAI money, but fewer people will start |
| Meal checks per day | 30 |
| Trial reminder | Stripe's email 7 days before the end; no 24-hour one |
| Payment fails | Keep access while Stripe retries, then block |
| Deleting an account | By email request at first |
