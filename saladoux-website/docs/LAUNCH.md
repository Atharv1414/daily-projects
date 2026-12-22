# Taking Saladoux live

Do these in order. No real money can move before step 6, and everything before it can be undone.

The site checks itself as you go. It won't start as a live site while anything the café has to settle is missing, and `preflight` tries the real Stripe account, mail server, disk and web address for you.

## 1. Agree it with the café

The site uses Saladoux's name, so until they say yes it stays a demo. When they do, agree:

- **Who owns the accounts.** Stripe has to be in the business's own name, because customers are paying them. The web address and hosting are best in their name too.
- **Who gets told when something breaks.** That address is `ALERT_EMAIL`.
- **Who answers customers**, by phone during opening hours and by email.

## 2. Put the demo online

This is done: the demo is at https://saladoux-demo.fly.dev. Skip to step 3 unless you're setting it up again, such as on the café's own account.

These steps use [Fly.io](https://docs.fly.io/flyctl/install), and [fly.toml](../fly.toml) has the settings for it. In London that comes to [about $4.34 a month](https://docs.fly.io/about/pricing) with the disk, which its [free plan](https://docs.fly.io/about/free-plan) covers while nothing else runs on the account. Add a card first, because without one Fly stops the site after five minutes. Any host will do if it runs a container, keeps a disk and stays on. [Another host](#another-host) says what to set. Run the commands in this project's folder.

```bash
fly auth signup
fly apps create saladoux-demo
fly secrets import --stage
fly deploy --ha=false
```

- The name says it's a demo because the café hasn't agreed to it yet. Customers never see it once the site has its own address. If it's taken, choose another and change `app` and `PUBLIC_URL` in `fly.toml`.
- `fly secrets import` waits for you to type. Enter `STAFF_PASSWORD=` and a password of 12 or more characters, such as four random words joined by hyphens, then press Return and Ctrl-D. Typing it here keeps it out of your shell's history.
- Keep it to **one machine**, which `--ha=false` makes sure of. A second one would have a separate database, and half the orders would go missing.

Check that it's all there:

```bash
fly ssh console -C "/app/server/entrypoint.sh node /app/server/preflight.js"
```

It should end with "Nothing to fix". Notes about Stripe and email are fine for now.

## 3. The café fills in its side

At `/staff`, under **Café**, there's a list of what's left. The café settles six of the eight things there and under **Counter**:

- **Allergens.** They have to come from the recipes and the labels on the ingredients, never from a guess or from the name of the dish. [The Food Standards Agency's guidance](https://www.gov.uk/government/publications/allergen-information-for-non-prepacked-foods-best-practice/allergen-information-for-non-prepacked-foods-best-practice) covers what customers have to be told before they order and when they collect.
- **Prices**, contact details, how many bowls the kitchen can make, and closing dates.
- **The ordering terms and privacy notice** at `/policies`. They're drafts, written from the rules for online sales and personal data. Someone qualified should read them, and the café should only agree to what it will really do.

The business may also have to [pay the Information Commissioner's data protection fee](https://ico.org.uk/for-organisations/data-protection-fee/). That page has a short test that tells them.

## 4. Give it a web address

Do this before Stripe and email, because both are set up for one address.

```bash
fly certs add example.co.uk
fly certs add www.example.co.uk
```

Each prints the DNS records to add where the address is registered. `fly certs check example.co.uk` says when it's ready. Then set both of these in `fly.toml` and run `fly deploy --ha=false`:

```toml
PUBLIC_URL = "https://example.co.uk"
REDIRECT_FROM = "www.example.co.uk, saladoux-demo.fly.dev"
```

## 5. Connect email and Stripe, with test payments

**Email.** Any mail service that offers SMTP will do. Send from the café's own address and add the SPF and DKIM records the service gives you. Without them [Gmail and others may refuse or hide the emails](https://support.google.com/a/answer/81126).

**Stripe.** In the café's Stripe account, stay in test mode. Copy the secret key. Then [add a webhook](https://docs.stripe.com/webhooks) that goes to `https://example.co.uk/api/stripe/webhook` and sends these four events, and copy its signing secret:

`checkout.session.completed`, `checkout.session.expired`, `charge.refunded`, `refund.failed`

Run `fly secrets import --stage` again and enter:

```text
SMTP_URL=smtps://user:password@mail.example.com:465
MAIL_FROM=Saladoux <orders@example.co.uk>
ALERT_EMAIL=you@example.com
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
```

Symbols in the mail password have to be URL-encoded, so `@` is `%40`. Now run `fly deploy --ha=false`, and the `preflight` command from step 2. This time it takes and refunds a test payment, sees Stripe's message arrive and sends you a sample order email. Look for that email, and check it isn't in junk.

Then try the whole thing by hand, with the kitchen's tablet set up as in [KITCHEN.md](KITCHEN.md). Order lunch with [a test card](https://docs.stripe.com/testing) (4242 4242 4242 4242), hear it arrive, make it, then order again and cancel. Until the site is live, all emails come to `ALERT_EMAIL`.

## 6. Go live

Choose a quiet time, with the café there. Under **Café**, only the Stripe account should be left.

1. In Stripe, switch to live mode. Add the same webhook there, because test and live are separate. Enter the live `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET` with `fly secrets import --stage`.
2. Set `SITE_STATUS = "live"` in `fly.toml` and run `fly deploy --ha=false`. If a key, the webhook or the mail server is wrong, this stops and the demo keeps running.
3. Run the `preflight` command. On a live key it opens a payment page and closes it again, so no money moves.
4. Order the cheapest thing on the menu with a real card. Check the tablet chimes and the email arrives, then cancel it on the tablet and see the refund in Stripe.

The demo's orders are deleted when the live site first starts. The menu and the café's details stay. The demo notice, the page for the owner and the instructions to search engines to stay away all go by themselves.

Afterwards, the café can add the ordering link to its Google and Instagram profiles, and you can give [Google Search Console](https://search.google.com/search-console/about) the address of `/sitemap.xml`.

## 7. Look after it

- **Watch it.** Point an uptime monitor at `/healthz` and have it text someone. The site emails `ALERT_EMAIL` when payments fail or something breaks, but it can't do that while it's off.
- **Update it outside opening hours.** `fly deploy --ha=false` takes the site down for a moment. Run `npm test` first.
- **Undo a bad update** by checking out the last good commit and deploying that. Database changes only ever add things, so older code still works.
- **Asked for someone's details, or to delete them?** Their rights are in the privacy notice. This shows what's held, and adding `--forget` after the address wipes it:

```bash
fly ssh console -C "/app/server/entrypoint.sh node /app/server/person.js priya@example.com"
```

### Backups

The site copies its database into `/data/backups` every day and keeps a week of copies, which covers mistakes. Fly copies the whole disk every day and keeps 14, which covers losing it. To go back to a copy:

```bash
fly ssh console -C "ls /data/backups"
fly ssh console -C "cp /data/backups/2027-01-05.db /data/restore.db"
fly apps restart saladoux-demo
```

What was replaced is kept in the same folder. Orders placed since the copy won't be in it, but Stripe has their payments. **Try this once on the demo**, so the first time isn't an emergency.

## When something goes wrong

| What you see | What to do |
|---|---|
| The site has to stop taking orders now | On the tablet, untick **Taking online orders**. It lasts until the end of the day. For longer, add the dates under **Café** |
| "Customers can't pay" by email | Look at [status.stripe.com](https://status.stripe.com), then run `preflight`. Nobody has been charged |
| "Order emails aren't reaching customers" on the tablet | Run `preflight`. Emails wait and are tried again for about four hours, and orders still work |
| A refund was turned down by the bank | The café is emailed the customer's number. Pay them back another way |
| The site won't start | `fly logs` says why in plain words |
| An update stops at the release command | The check found something wrong and the old version is still running. If Stripe or the mail service is just having a bad day, add `--skip-release-command` |

## Another host

Build the [Dockerfile](../Dockerfile) and give it a disk at `/data`. Run exactly one copy, always on, in the UK or EU. Set:

| Setting | Why |
|---|---|
| `CLIENT_IP_HEADER` | The header the host puts the visitor's address in. Without it, all customers share one limit on orders. `preflight` checks this |
| `PUBLIC_URL`, `STAFF_PASSWORD`, `SITE_STATUS` and the rest | [.env.example](../.env.example) explains each one |

The host has to allow outgoing SMTP, which some free plans block. If its disk isn't backed up every day, copy `/data/backups` somewhere else yourself.
