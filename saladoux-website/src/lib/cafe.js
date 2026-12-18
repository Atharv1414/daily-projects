/**
 * Everything about the café that is not code. Values marked CONFIRMED come from Saladoux's own
 * Instagram (@saladoux_exeter) or its public Google listing. Values marked SAMPLE are placeholders
 * for this concept build, kept in this one file so the café can correct them.
 *
 * This is an unofficial concept, not made by or for Saladoux. The phone number and WhatsApp link
 * are deliberately placeholders (07700 900xxx is Ofcom's range reserved for fiction), so no order
 * written on this site can reach the real café. Swap in the real ones only with the café's say-so.
 */

export const CAFE = {
  name: 'Saladoux',
  tagline: 'Mediterranean Kitchen', // CONFIRMED (logo)
  street: '27 Paris Street', // CONFIRMED
  town: 'Exeter',
  postcode: 'EX1 2JB', // CONFIRMED (Google listing)
  phone: '07700 900123', // PLACEHOLDER: Ofcom drama number, not the café's
  services: ['Dine-in', 'Takeaway'], // CONFIRMED (Google listing)
  opened: '2026-11-10', // CONFIRMED ("opening Tuesday 10th November")
  whatsapp: 'https://wa.me/447700900123', // PLACEHOLDER: the café takes pre-orders on WhatsApp (Instagram bio)
  instagram: 'https://www.instagram.com/saladoux_exeter',
  instagramHandle: '@saladoux_exeter',
  tiktokHandle: '@saladouxexeter', // CONFIRMED (TikTok watermark on a post)
  sayings: ["Salads aren't just for summer", "We'll do the veg"], // CONFIRMED (bio and posts)
}

/** Set to false once Saladoux has confirmed the SAMPLE values below. */
export const SAMPLE_CONTENT = true

/** Shown on every page whatever SAMPLE_CONTENT says, until the café adopts the site. */
export const UNOFFICIAL = true

/** Bowl sizes. Salad counts CONFIRMED by the counter chalkboard; prices SAMPLE. */
export const SIZES = [
  { id: 'small', name: 'Small', salads: 2, price: 800 },
  { id: 'medium', name: 'Medium', salads: 3, price: 1050 },
  { id: 'large', name: 'Large', salads: 5, price: 1400 },
]

/**
 * The counter, from a "today's salads" post plus two dishes shown in photos. It changes daily.
 * `diet` is exactly what Saladoux labels: (vg) vegan, (gf) gluten-free. `colour` paints the
 * salad's wedge in the drawn bowl.
 */
export const SALADS = [
  { id: 'harissa-aubergine', name: 'Harissa aubergines on tahini yoghurt', colour: '#8c3d4f', diet: ['gluten-free'] },
  { id: 'sumac-tomatoes', name: 'Sumac tomatoes', colour: '#c8452f', diet: ['vegan', 'gluten-free'] },
  { id: 'sprout-slaw', name: 'Sprout slaw with almonds and dried cranberries', colour: '#93a65a', diet: ['gluten-free'] },
  { id: 'peas-beans', name: 'Peas and green beans with tarragon and seeds', colour: '#5f8a3e', diet: ['vegan', 'gluten-free'] },
  { id: 'beetroot', name: 'Balsamic beetroot with dill', colour: '#7d2142', diet: ['gluten-free'] },
  { id: 'carrots', name: 'Honey and orange roasted carrots, dates and dukkah', colour: '#e07b2e', diet: [] },
  { id: 'kidney-beans', name: 'Kidney beans with cucumber, red onion and parsley in honey mustard dressing', colour: '#7a3b2c', diet: ['gluten-free'] },
  { id: 'cous-cous', name: 'Cous cous with courgettes, herbs and walnut', colour: '#d8bf7a', diet: ['vegan'] },
  { id: 'squash-orzo', name: 'Squash and kale orzo with pumpkin seeds', colour: '#e7a33e', diet: ['vegan'] },
  { id: 'leeks-feta', name: 'Roasted baby leeks and whipped feta', colour: '#c7cf9b', diet: ['gluten-free'] },
  { id: 'paprika-sweet-potato', name: 'Paprika roasted sweet potato', colour: '#d9692b', diet: [] },
  { id: 'cucumber-radish', name: 'Cucumber ribbons, radish and sumac onions', colour: '#b9c98f', diet: [] },
]

/** Add-ons: harissa chicken is on the Google listing, tofu in a review. Prices SAMPLE. */
export const PROTEINS = [
  { id: 'harissa-chicken', name: 'Harissa roasted chicken thighs', price: 350, diet: ['gluten-free'], popular: true },
  { id: 'tofu', name: 'Tofu', price: 300, diet: ['vegan'] },
]

/** Sourdough pitta is listed as popular on Google. Price SAMPLE. */
export const SIDES = [{ id: 'pitta', name: 'Sourdough pitta bread', price: 250, diet: ['vegan'], popular: true }]

/** "Teas and coffee" are mentioned in a review. Items and prices SAMPLE. */
export const DRINKS = [
  { id: 'coffee', name: 'Coffee', price: 320 },
  { id: 'tea', name: 'Pot of tea', price: 280 },
  { id: 'herbal-tea', name: 'Herbal tea', price: 280 },
]

/** Weekly lunch plans for people who work nearby. SAMPLE: a proposal for the café. */
export const PLANS = [
  { id: 'three', name: 'Three lunches a week', lunches: 3, perLunch: 950 },
  { id: 'five', name: 'Five lunches a week', lunches: 5, perLunch: 900 },
]
export const PLAN_LENGTHS = [
  { weeks: 2, discount: 0 },
  { weeks: 4, discount: 0.05 },
  { weeks: 8, discount: 0.1 },
]

/** The two labels Saladoux uses on its menu. */
export const DIETS = {
  vegan: 'Vegan',
  'gluten-free': 'Gluten-free',
}
export const DIET_SHORT = { vegan: 'vg', 'gluten-free': 'gf' }
