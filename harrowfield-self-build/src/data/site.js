// Harrowfield Lane is fictional; the coordinates put it on the edge of a made-up East Midlands market town.
export const SITE = {
  name: 'Harrowfield Lane',
  town: 'Ashby Cottrell',
  lat: 52.62,
  lon: -1.05,
  cilRatePerM2: 95,
  designCode: [
    { rule: 'Ridge height', value: 'No higher than 8.6 m above finished ground' },
    { rule: 'Building line', value: 'Front wall 6 m back from the lane, ±0.5 m' },
    { rule: 'Side gaps', value: 'At least 1 m to each side boundary' },
    { rule: 'Walls', value: 'Local red brick, lime render, or untreated larch boarding' },
    { rule: 'Roofs', value: 'Pitched 35–45°, clay pantile or standing-seam zinc' },
    { rule: 'Parking', value: 'Two spaces, permeable surface, one with an EV charge point' },
    { rule: 'Energy', value: 'Heat pump, no gas connection; PV ready roof' },
  ],
}

export const STATUS_LABEL = { available: 'Available', reserved: 'Reserved', sold: 'Sold' }
