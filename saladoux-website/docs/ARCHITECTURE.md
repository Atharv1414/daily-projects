# Architecture

One Node process serves the pages, the API and the kitchen's screen, and keeps everything in one SQLite file. That suits a single café: there is one thing to host, one thing to back up and nothing to pay for beyond the server.

## Decisions

**The same rules run in the browser and on the server.** Prices, bowl limits, collection times and form checks are plain functions in `src/lib`. The browser uses them to respond at once. The server runs them again on its own menu, and never reads a price sent to it.

**A collection time is held before payment.** Placing an order checks it and takes its place in one write transaction, so two people cannot take the last one. The hold lasts 12 minutes. When it lapses, the server closes the Stripe session *first* and only then frees the time. If Stripe says the session was already paid, the order is confirmed instead.

**Payment is confirmed three ways, and counted once.** The signed webhook is the main route. The customer's order page also asks Stripe directly, in case the webhook is late. The sweep that frees lapsed holds checks too. Whichever arrives first moves the order from pending to paid, and the others then do nothing. Money that arrives after a hold was released is honoured, even though that time may then be one order over.

**Nobody pays twice.** Each checkout attempt carries an id, so a retry after a dropped connection returns the same order. If someone paid but lost the page, their next attempt shows the paid order.

**Refund first, then cancel.** If the refund fails the order stays as it was and staff are told, so an order is never marked refunded when it wasn't.

**Unknown allergens are shown as unknown.** Allergens start as `null`, which is different from an empty list. If anything in an order is unknown, the whole order says so, because a partial list reads as a complete one. Staff have to tick "none" on purpose.

**Customers agree to what they saw.** An order carries the total and allergens its page was showing. If the café has changed either since, the server refuses it and says what changed, so nobody pays a new price or gets a new ingredient without knowing.

**Orders are confirmed in writing.** UK law asks for that by the time an online order is collected, and a page can be closed. Emails are queued in the same transaction as the change they describe, sent by a loop that keeps trying for about four hours, and sent once. Any SMTP server works. Until the site is live they all go to the person looking after it, so a public demo can't be used to email strangers.

**The kitchen can't miss an order quietly.** A tablet can lose its sound, its wi-fi or its battery. The screen says when it has lost either of the first two, repeats the chime while an order is overdue, and tells the server whenever it is showing. If it hasn't shown for five minutes and an order is nearly due, the café is emailed the order.

**The café's status is enforced, not remembered.** `src/lib/launch.js` lists what is outstanding. The owner's page and the staff screen show it, and the server refuses `SITE_STATUS=live` until it is empty. In `concept`, live Stripe keys are refused, the café's own details stay private and every response asks search engines not to index it.

**The café's facts live in the database, not the code.** Its phone number, limits, closing days and prices are set on the staff screen. Once live, none of them can be blanked, so a site that has started can always start again.

**The launch is rehearsed, then checked for real.** `e2e/launch.spec.js` takes the site from demo to live behind a stand-in host, Stripe and mail server, then orders, emails and refunds. What stand-ins can't show, such as a wrong key or a webhook with an event missing, `server/preflight.js` checks on the real accounts. On Fly.io a short version runs before each update and stops it if anything is wrong.

**Pages are rendered on the server.** The menu, hours and prices are in the HTML, so they appear quickly and can be read without JavaScript. The page also carries the data it was drawn from, so the browser starts from the same state.

**The food is drawn in code.** About 40 cut-paper pieces are defined once as SVG and stamped with `<use>`. A recipe lists what is in each dish, and a seeded generator arranges it the same way every time. There are no images to load, and a salad added on the staff screen gets a plain green heap until it has a recipe.

**`node:sqlite` instead of a package.** It needs no compiling and nothing extra to install. Node still marks it as experimental, so its use is limited to `server/` and the start scripts silence only that warning.

## Security and privacy

- Staff share one password. Sessions are random tokens in an `HttpOnly`, `SameSite=Strict` cookie, stored only as hashes and ended after 14 hours. Sign-in and ordering are rate limited.
- Changes need a JSON content type, which other websites cannot send here. A strict content security policy allows only the site's own scripts.
- Order pages are reached by a random 128-bit link and never show the phone number.
- Names, email addresses, phone numbers and notes are wiped 30 days after collection, and overwritten in the file rather than only unlinked. `server/person.js` shows or wipes one person's sooner, if they ask. Card details never touch this server.
- Logs leave out names and shorten order links, because a link is all it takes to see an order.
- The container starts as root only to take over the data disk, then runs the site as an ordinary user.

## Backups

SQLite writes a whole copy of the database once a day, kept for a week, and one before any change to its structure. The host copies the disk as well. Putting a copy back means placing it beside the database as `restore.db` and restarting. A damaged one is set aside and the site carries on. An older version of the code can run on a newer database, so an update can be undone.

## Limits

- One instance only, because of the file database and in-memory rate limits.
- An update takes the site down for a moment, for the same reason.
- One shared staff password, so there is no record of who changed what.
- An order can be cancelled but not changed. The kitchen agrees changes by phone.
- Cards, Apple Pay and Google Pay only. Slower ways to pay could settle after lunch.
- Opening hours are set in code, in `src/lib/hours.js`.
- The tests use stand-ins for Stripe, the mail server and the host, and CI checks the requests against Stripe's own mock. `npm run preflight` is what tries the real ones.
