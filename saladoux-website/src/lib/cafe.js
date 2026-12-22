/**
 * What is known about the café, all CONFIRMED by Saladoux's own Instagram (@saladoux_exeter) or its
 * public Google listing. These only change with the code.
 */
export const CAFE = {
  name: 'Saladoux',
  street: '27 Paris Street',
  town: 'Exeter',
  postcode: 'EX1 2JB',
  instagram: 'https://www.instagram.com/saladoux_exeter',
  instagramHandle: '@saladoux_exeter',
}

/**
 * What the café sets for itself on the staff screen, as a new database starts. Everything here is
 * SAMPLE or missing: launch.js lists it and the server will not go live while any of it remains.
 */
export const SAMPLE_DETAILS = {
  phone: '07700 900123', // from Ofcom's range reserved for fiction, so it reaches nobody
  email: '',
  legalName: '', // the company, or the owner's own name for a sole trader
  companyNumber: '',
  registeredOffice: '',
  vatNumber: '',
  bowlsPerTime: 6, // how many bowls the kitchen will take on for each collection time
  noticeMinutes: 20,
  daysAhead: 7,
  limitsConfirmed: false,
  // Whole days the café is shut, inclusive. The usual bank holidays, as a guess.
  closures: [
    { from: '2026-12-25', to: '2026-12-26', reason: 'Christmas' },
    { from: '2027-01-01', to: '2027-01-01', reason: 'New Year’s Day' },
  ],
  closuresConfirmed: false,
  policiesAgreed: '', // the date the café agreed the ordering terms and privacy notice
}

export const isSamplePhone = (phone) => phone.replace(/\s/g, '').replace(/^\+44/, '0').startsWith('07700900')

/** The two labels Saladoux writes on its counter. */
export const DIETS = { vegan: 'Vegan', 'gluten-free': 'Gluten-free' }
export const DIET_SHORT = { vegan: 'vg', 'gluten-free': 'gf' }

/** The 14 allergens UK food businesses must declare. */
export const ALLERGENS = [
  'celery', 'cereals containing gluten', 'crustaceans', 'eggs', 'fish', 'lupin', 'milk',
  'molluscs', 'mustard', 'nuts', 'peanuts', 'sesame', 'soya', 'sulphites',
]

/**
 * The first menu, copied into the database when it is created. After that the staff screen is
 * where the menu changes.
 *
 * Salad names and diets are CONFIRMED: they are written exactly as on a "today's salads" post, and
 * nothing is inferred from a dish's name. Salad counts per size are CONFIRMED by the counter
 * chalkboard. Every price is SAMPLE. Allergens are unknown (null) until the kitchen supplies them.
 */
const V = 'vegan'
const G = 'gluten-free'
export const SEED_MENU = [
  { id: 'small', kind: 'size', name: 'Small', salads: 2, price: 800 },
  { id: 'medium', kind: 'size', name: 'Medium', salads: 3, price: 1050 },
  { id: 'large', kind: 'size', name: 'Large', salads: 5, price: 1400 },

  { id: 'sumac-tomatoes', kind: 'salad', name: 'Sumac tomatoes', diet: [V, G] },
  { id: 'peas-beans', kind: 'salad', name: 'Peas and green beans with tarragon and seeds', diet: [V, G] },
  { id: 'carrots', kind: 'salad', name: 'Honey and orange roasted carrots, dates and dukkah', diet: [] },
  { id: 'beetroot', kind: 'salad', name: 'Balsamic beetroot with dill', diet: [G] },
  { id: 'squash-orzo', kind: 'salad', name: 'Squash and kale orzo with pumpkin seeds', diet: [V] },
  { id: 'harissa-aubergine', kind: 'salad', name: 'Harissa aubergines on tahini yoghurt', diet: [G] },
  { id: 'cucumber-radish', kind: 'salad', name: 'Cucumber ribbons, radish and sumac onions', diet: [] },
  { id: 'cous-cous', kind: 'salad', name: 'Cous cous with courgettes, herbs and walnut', diet: [V] },
  { id: 'sprout-slaw', kind: 'salad', name: 'Sprout slaw with almonds and dried cranberries', diet: [G] },
  { id: 'kidney-beans', kind: 'salad', name: 'Kidney beans with cucumber, red onion and parsley in honey mustard dressing', diet: [G] },
  { id: 'leeks-feta', kind: 'salad', name: 'Roasted baby leeks and whipped feta', diet: [G] },
  { id: 'paprika-sweet-potato', kind: 'salad', name: 'Paprika roasted sweet potato', diet: [] },

  { id: 'harissa-chicken', kind: 'topping', name: 'Harissa roasted chicken thighs', price: 350, diet: [G] },
  { id: 'tofu', kind: 'topping', name: 'Tofu', price: 300, diet: [V] },

  { id: 'pitta', kind: 'extra', name: 'Sourdough pitta', price: 250, diet: [V] },
  { id: 'coffee', kind: 'extra', name: 'Coffee', price: 320, diet: [] },
  { id: 'tea', kind: 'extra', name: 'Pot of tea', price: 280, diet: [] },
  { id: 'herbal-tea', kind: 'extra', name: 'Herbal tea', price: 280, diet: [] },
]
