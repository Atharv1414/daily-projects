# Architecture

One Node process serves the pages, the API and the kitchen's screen, and keeps everything in one SQLite file. That suits a single café: there is one thing to host, one thing to back up and nothing to pay for beyond the server.

## Decisions

**The same rules run in the browser and on the server.** Prices, bowl limits, collection times and form checks are plain functions in `src/lib`. The browser uses them to respond at once. The server runs them again on its own menu, and never reads a price sent to it.

**A collection time is held before payment.** Placing an order checks it and takes its place in one write transaction, so two people cannot take the last one. The hold lasts 12 minutes. When it lapses, the server closes the Stripe session *first* and only then frees the time. If Stripe says the session was already paid, the order is confirmed instead.

**Payment is confirmed three ways, and counted once.** The signed webhook is the main route. The customer's order page also asks Stripe directly, in case the webhook is late. The sweep that frees lapsed holds checks too. Whichever arrives first moves the order from pending to paid, and the others then do nothing. Money that arrives after a hold was released is honoured, even though that time may then be one order over.

**Nobody pays twice.** Each checkout attempt carries an id, so a retry after a dropped connection returns the same order. If someone paid but lost the page, their next attempt shows the paid order.

**Refund first, then cancel.** If the refund fails the order stays as it was and staff are told, so an order is never marked refunded when it wasn't.

**Unknown allergens are shown as unknown.** Allergens start as `null`, which is different from an empty list. If anything in an order is unknown, the whole order says so, because a partial list reads as a complete one. Staff have to tick "none" on purpose.

**The café's status is enforced, not remembered.** `src/lib/launch.js` lists what is outstanding. The owner's page shows it and the server refuses `SITE_STATUS=live` until it is empty. In `concept`, live Stripe keys are refused and every response asks search engines not to index it.

**Pages are rendered on the server.** The menu, hours and prices are in the HTML, so they appear quickly and can be read without JavaScript. The page also carries the data it was drawn from, so the browser starts from the same state.

**The food is drawn in code.** About 40 cut-paper pieces are defined once as SVG and stamped with `<use>`. A recipe lists what is in each dish, and a seeded generator arranges it the same way every time. There are no images to load, and a salad added on the staff screen gets a plain green heap until it has a recipe.

**`node:sqlite` instead of a package.** It needs no compiling and nothing extra to install. Node still marks it as experimental, so its use is limited to `server/` and the start scripts silence only that warning.

## Security and privacy

- Staff share one password. Sessions are random tokens in an `HttpOnly`, `SameSite=Strict` cookie, stored only as hashes and ended after 14 hours. Sign-in and ordering are rate limited.
- Changes need a JSON content type, which other websites cannot send here. A strict content security policy allows only the site's own scripts.
- Order pages are reached by a random 128-bit link and never show the phone number.
- Names, phone numbers and notes are wiped 30 days after collection. Card details never touch this server.

## Limits

- One instance only, because of the file database and in-memory rate limits.
- No confirmation email or text. The customer keeps the order page open or bookmarked. Stripe can email receipts if that is switched on in its dashboard.
- One shared staff password, so there is no record of who changed what.
- Closing dates and the number of bowls per collection time are set in code.
- Stripe is tested against a stand-in. Before launch, make a real payment and refund with Stripe's test keys.
