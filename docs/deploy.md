# Putting the app online

You can do all of this in a browser, on any computer. Put keys straight into Render's
settings, never into GitHub or a chat. Menu names may differ slightly from these.

Stay in Stripe's test mode until the last section.

## 1. Supabase: database and login

1. Create a project at [supabase.com](https://supabase.com).
2. Open **SQL Editor**, paste all of `database/schema.sql`, and run it.
3. Under **Settings > API Keys**, copy the publishable key (`sb_publishable_...`) and the
   secret key (`sb_secret_...`). Also copy the project URL (`https://....supabase.co`).

## 2. Google: the sign-in button

1. In Supabase, open **Authentication > Sign In / Providers > Google** and copy the
   callback URL shown there.
2. At [console.cloud.google.com/auth](https://console.cloud.google.com/auth), create a
   project, fill in the app name and support email, and choose **External** users.
3. Under **Clients**, create a **Web application** client. Paste the callback URL into
   **Authorized redirect URIs**.
4. Copy the client ID and secret into the Supabase Google page, and turn Google on.
5. Under **Audience**, choose **Publish app** so anyone can sign in.

## 3. Email: sign-in codes

People without Google get a code by email, then choose a password. Supabase's own email
service only writes to members of your Supabase team, so connect a real one.

1. To start, use a Gmail account made for the app. Turn on 2-Step Verification, then create
   an app password at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
2. In Supabase, open **Authentication > Emails > SMTP Settings** and turn on custom SMTP. Use
   the Gmail address as both sender and username, host `smtp.gmail.com`, port `587`, and the
   app password without spaces.
3. Under **Authentication > Emails > Templates**, change both **Confirm signup** and
   **Magic Link** to the subject `Your Food Analyzer code` and this message:

   ```html
   <h2>Your Food Analyzer code</h2>
   <p style="font-size: 28px"><b>{{ .Token }}</b></p>
   <p>Type this code on the page you have open. If you didn't ask for it, ignore this email.</p>
   ```

4. Under **Authentication > Sign In / Providers > Email**, check that Email and
   **Confirm email** are on.

Supabase then sends up to 30 emails an hour. Raise that under **Authentication > Rate Limits**.

## 4. Stripe: payments

1. Create a product with a **monthly recurring** price. Copy the price ID (`price_...`),
   not the product ID. The app shows whatever price you set here.
2. Copy the secret key (`sk_test_...`) from **Developers > API keys**.
3. Under **Settings > Billing > Customer portal**, allow customers to cancel **at the end of
   the billing period** and to update their card, then save.
4. Under **Settings > Billing > Subscriptions and emails**, turn on the reminder sent 7 days
   before a trial ends, and choose to cancel a subscription when all payment retries fail.
5. In Stripe's Checkout settings, limit customers to one subscription.

## 5. Render: the website

1. At [render.com](https://render.com), choose **New > Blueprint** and pick this repository.
2. Fill in the values it asks for. You don't have the Stripe webhook secret yet, so type
   `later` for `STRIPE_WEBHOOK_SECRET`. `CONTACT_EMAIL` appears on the contact and privacy pages.
3. When it finishes, copy the address (`https://....onrender.com`).

## 6. Connect them

1. **Supabase > Authentication > URL Configuration:** set the Site URL to the Render address,
   and add `https://<your address>/auth/callback` to the redirect URLs.
2. **Stripe > Developers > Webhooks:** add the endpoint `https://<your address>/stripe/webhook`
   with the events `customer.subscription.created`, `customer.subscription.updated` and
   `customer.subscription.deleted`.
3. Copy the webhook's signing secret (`whsec_...`) into `STRIPE_WEBHOOK_SECRET` in Render.

## 7. Try it

On a phone, create an account with an email address that isn't in your Supabase team, and
start a trial with Stripe's test card `4242 4242 4242 4242`, any
future date and any CVC. Then check a typed meal, a barcode and a meal photo, cancel from
**Manage subscription**, and confirm the row in Supabase's `subscribers` table changed.

If something fails, visitors see a plain message and the cause is in Render's **Logs**.

## Before charging real customers

- [ ] Render on **Starter** (change `plan` in `render.yaml`). The free server sleeps, and
      Render says not to use it for production.
- [ ] Supabase on **Pro**, for daily backups and no pausing.
- [ ] Sign-in codes sent from your own domain, through a service such as Resend, so they don't
      land in spam.
- [ ] A monthly spending limit set in OpenAI.
- [ ] The privacy page (`food_analyzer/pages.py`) reviewed by whoever owns the business.
- [ ] Stripe in live mode. The product, portal, email settings and webhook must be set up
      again there. Replace `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID` and
      `STRIPE_WEBHOOK_SECRET` in Render, and delete test rows from `subscribers`.
- [ ] One real payment made and refunded.

## Deleting a customer's account

Cancel their subscription in Stripe, then delete them under **Authentication > Users** in
Supabase. Their row in `subscribers` goes with them.

## Running the hosted version on your own computer

Fill in the settings in `.env`, add `http://localhost:8000/auth/callback` to Supabase's
redirect URLs, and run `python web.py`. Then open http://localhost:8000.
