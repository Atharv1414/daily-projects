// The Harrowfield pattern book. Footprints are boxes in metres: u runs across the plot (0 = centre line), v runs
// back from the building line towards the garden. Heights are effective box heights (halfway between eaves and
// ridge), a standard simplification for shadow studies of pitched roofs.

export const DESIGNS = [
  {
    id: 'longhouse',
    name: 'Long House',
    summary: 'A single two-storey bar with every room facing the garden. Cheapest to build per square metre.',
    ridge: 'across',
    storeys: 2,
    variants: {
      2: { gia: 112, boxes: [{ u: -5.5, v: 0, w: 11, d: 6.5, h: 7.0 }], maxKwp: 4.8 },
      3: { gia: 132, boxes: [{ u: -6.5, v: 0, w: 13, d: 6.5, h: 7.0 }], maxKwp: 5.6 },
      4: { gia: 158, boxes: [{ u: -7.75, v: 0, w: 15.5, d: 6.5, h: 7.0 }], maxKwp: 6.8 },
    },
    factor: 1.0,
  },
  {
    id: 'courtyard',
    name: 'Courtyard',
    summary: 'A two-storey range with a single-storey wing wrapping a sheltered courtyard.',
    ridge: 'across',
    storeys: 2,
    variants: {
      3: { gia: 138, boxes: [{ u: -6.5, v: 0, w: 13, d: 6, h: 6.6 }, { u: 1.5, v: 6, w: 5, d: 8, h: 4.6 }], maxKwp: 5.2 },
      4: { gia: 160, boxes: [{ u: -7.5, v: 0, w: 15, d: 6, h: 6.6 }, { u: 2.5, v: 6, w: 5, d: 8, h: 4.6 }], maxKwp: 6.0 },
    },
    factor: 1.06,
  },
  {
    id: 'gablepair',
    name: 'Gable Pair',
    summary: 'Two linked gables stepped by a metre and a half, so the house reads as two smaller buildings.',
    ridge: 'deep',
    storeys: 2,
    variants: {
      3: { gia: 148, boxes: [{ u: -6.5, v: 0, w: 6.5, d: 9, h: 7.6 }, { u: 0, v: 1.5, w: 6.5, d: 9, h: 7.6 }], maxKwp: 5.4 },
      4: { gia: 170, boxes: [{ u: -6.5, v: 0, w: 6.5, d: 10.5, h: 7.6 }, { u: 0, v: 1.5, w: 6.5, d: 10.5, h: 7.6 }], maxKwp: 6.2 },
    },
    factor: 1.08,
  },
  {
    id: 'studio',
    name: 'Garden Studio',
    summary: 'Step-free single-storey living under one wide roof. Casts the shortest winter shadow.',
    ridge: 'across',
    storeys: 1,
    variants: {
      2: { gia: 92, boxes: [{ u: -6, v: 0, w: 12, d: 8, h: 4.2 }], maxKwp: 5.0 },
      3: { gia: 112, boxes: [{ u: -7, v: 0, w: 14, d: 8.5, h: 4.2 }], maxKwp: 6.0 },
    },
    factor: 1.04,
  },
]

export const SPECS = [
  { id: 'standard', name: 'Building Regs plus', rate: 2150, note: 'Meets 2025 Future Homes Standard, air-source heat pump, MVHR-ready' },
  { id: 'enhanced', name: 'Enhanced fabric', rate: 2450, note: 'Triple glazing, airtightness below 3 m³/m²·h, MVHR fitted' },
  { id: 'passivhaus', name: 'Passivhaus ready', rate: 2850, note: 'Designed to Passivhaus Classic, certification extra' },
]

export const designById = (id) => DESIGNS.find((d) => d.id === id)
export const specById = (id) => SPECS.find((s) => s.id === id)
