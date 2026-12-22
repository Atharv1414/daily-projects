import { CAFE } from '../src/lib/cafe.js'
import { businessLines } from '../src/lib/details.js'
import { longDate } from '../src/lib/hours.js'
import { money } from '../src/lib/money.js'
import { sayTime } from '../src/lib/slots.js'

/**
 * The wording of every email. Each is a list of blocks, turned into both plain text and HTML, so
 * the two versions always say the same thing:
 *   { h }  heading    { p }  paragraph    { small }  small print    { order }  what was ordered
 *   { link: [label, url] }
 */
const address = `${CAFE.street}, ${CAFE.town} ${CAFE.postcode}`
const when = (o) => `${longDate(o.collect_date)}, ${sayTime(o.collect_time)}`
const quantity = (l) => `${l.qty > 1 ? `${l.qty} × ` : ''}${l.name}`
const inside = (l) => [...l.salads, ...l.toppings].join(', ')
const allergens = (l) => (l.allergens === null ? 'Allergens not confirmed yet' : l.allergens.length ? `Contains ${l.allergens.join(', ')}` : 'None of the 14 allergens in the ingredients')

const WRITE = {
  /**
   * The customer's own copy. UK law (Consumer Contracts Regulations 2013, regulation 16) wants
   * the details of an online order given in writing by the time it is collected, so the small
   * print is here in full and not only behind a link.
   */
  confirmed: (o, { details, url }) => ({
    subject: `Your Saladoux order ${o.number}: ${when(o)}`,
    blocks: [
      { h: `Thanks${o.name ? `, ${o.name.split(' ')[0]}` : ''}. We’ve got your order` },
      { p: `Order ${o.number}. Collect it on ${longDate(o.collect_date)} at ${sayTime(o.collect_time)} from ${address}.` },
      { link: ['Follow your order', `${url}/order/${o.token}`] },
      { order: o },
      { p: `Need to change something? Call us on ${details.phone} before we start making it.` },
      { small: `Your order is with ${details.legalName ? `${details.legalName}, trading as ${CAFE.name}` : CAFE.name}, ${address}. Phone ${details.phone}${details.email ? `, email ${details.email}` : ''}. ${businessLines(details).join(' ')}`.trim() },
      { small: 'Fresh food spoils quickly, so the usual 14-day right to cancel an online order doesn’t apply. If something is wrong with your order, call, email or tell us at the counter and we’ll replace it or refund you. The food we sell has to match its description and be fit to eat, and nothing here affects your legal rights.' },
      { small: `Everything is made in one small kitchen, so traces of any allergen are possible. The full terms, and how we look after your details, are at ${url}/policies` },
    ],
  }),
  cancelled: (o, { details }) => ({
    subject: `Your Saladoux order ${o.number} is cancelled`,
    blocks: [
      { h: `Order ${o.number} is cancelled` },
      { p: `We won’t be making your order for ${when(o)}. We’ve refunded ${money(o.total)} to the card you paid with. It can take a few days to show.` },
      { p: `Weren’t expecting this? Call us on ${details.phone}.` },
      { order: o },
    ],
  }),
  /** For the café: an order is nearly due and no kitchen screen has been open to show it. */
  unseen: (o, { url }) => ({
    subject: `Order ${o.number} is due at ${sayTime(o.collect_time)} and the kitchen screen is off`,
    blocks: [
      { h: `Order ${o.number} is due at ${sayTime(o.collect_time)}` },
      { p: `${o.name} has paid, but nobody has started making it and no kitchen screen is open. Open the screen, sign in, and leave it on.` },
      { link: ['Open the kitchen screen', `${url}/staff`] },
      ...(o.notes ? [{ p: `Note from the customer: ${o.notes}` }] : []),
      { order: o },
      { p: `Their phone number is ${o.phone}.` },
    ],
  }),
  /** For the café: the bank turned a refund down after we had told the customer it was on its way. */
  refundFailed: (o) => ({
    subject: `The refund for order ${o.number} didn’t go through`,
    blocks: [
      { h: `The refund for order ${o.number} didn’t go through` },
      { p: `The customer’s bank turned down the ${money(o.total)} refund for the order due ${when(o)}. Stripe has put the money back in your balance.` },
      { p: `Call ${o.name || 'the customer'}${o.phone ? ` on ${o.phone}` : ''} and pay them back another way.` },
    ],
  }),
}
export const KINDS = Object.keys(WRITE)

const escape = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])

const text = (blocks) => blocks.map((b) => {
  if (b.link) return `${b.link[0]}: ${b.link[1]}`
  if (!b.order) return b.h ?? b.p ?? b.small
  const lines = b.order.lines.map((l) => [`${quantity(l)}: ${money(l.total)}`, inside(l), allergens(l)].filter(Boolean).join('\n  '))
  return [...lines, `Total paid: ${money(b.order.total)}, including any VAT`, b.order.notes ? `Your note: ${b.order.notes}` : ''].filter(Boolean).join('\n\n')
}).join('\n\n')

// Mail programs ignore style sheets, so every style is written on its element.
const FONT = 'font-family:Helvetica,Arial,sans-serif;color:#1b2616'
const cell = 'padding:12px 0;border-bottom:1px solid #cdd5bd;vertical-align:top'
const html = (subject, blocks) => {
  const body = blocks.map((b) => {
    if (b.h) return `<h1 style="margin:0 0 16px;font-size:26px;line-height:1.2">${escape(b.h)}</h1>`
    if (b.p) return `<p style="margin:0 0 16px;font-size:16px;line-height:1.5">${escape(b.p)}</p>`
    if (b.small) return `<p style="margin:0 0 12px;font-size:13px;line-height:1.5;color:#4a5542">${escape(b.small)}</p>`
    if (b.link) return `<p style="margin:0 0 24px"><a href="${escape(b.link[1])}" style="display:inline-block;padding:12px 22px;border-radius:99px;background:#7a1240;color:#ffffff;font-size:16px;font-weight:bold;text-decoration:none">${escape(b.link[0])}</a></p>`
    const rows = b.order.lines.map((l) => `<tr><td style="${cell}"><b>${escape(quantity(l))}</b>${inside(l) ? `<br>${escape(inside(l))}` : ''}<br><span style="font-size:14px;color:#4a5542">${escape(allergens(l))}</span></td><td style="${cell};text-align:right;white-space:nowrap">${money(l.total)}</td></tr>`)
    const total = `<tr><td style="padding:12px 0"><b>Total paid</b><br><span style="font-size:14px;color:#4a5542">including any VAT</span></td><td style="padding:12px 0;text-align:right;vertical-align:top"><b>${money(b.order.total)}</b></td></tr>`
    return `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 16px;font-size:16px;line-height:1.45;${FONT}">${rows.join('')}${total}</table>${b.order.notes ? `<p style="margin:0 0 16px;font-size:16px;line-height:1.5"><b>Your note:</b> ${escape(b.order.notes)}</p>` : ''}`
  }).join('\n')
  return `<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${escape(subject)}</title></head>
<body style="margin:0;background:#f1f4ea"><div role="article" aria-roledescription="email" aria-label="${escape(subject)}" lang="en-GB" style="max-width:560px;margin:0 auto;background:#ffffff;${FONT}">
<p style="margin:0;padding:18px 28px;background:#a9b394;font-size:24px;font-weight:bold">${CAFE.name}</p>
<div style="padding:28px">
${body}
</div></div></body></html>`
}

/** Writes one email about an order: { subject, text, html }. `context` is { details, url }. */
export function write(kind, order, context) {
  const { subject, blocks } = WRITE[kind](order, context)
  return { subject, text: text(blocks), html: html(subject, blocks) }
}
