// Fourteen serviced plots. North-side plots have gardens running north from the lane; south-side plots run south.
// The lane bends slightly, so garden bearings drift a few degrees from plot to plot.
export const PLOTS = [
  { id: 1, side: 'north', width: 18, depth: 38, gardenBearing: 352, price: 104_000, status: 'sold', note: 'Corner plot by the orchard gate.' },
  { id: 2, side: 'north', width: 16, depth: 36, gardenBearing: 355, price: 98_000, status: 'sold', note: '' },
  { id: 3, side: 'north', width: 17, depth: 36, gardenBearing: 358, price: 99_500, status: 'available', note: 'Hedge of field maple along the rear boundary.' },
  { id: 4, side: 'north', width: 20, depth: 40, gardenBearing: 2, price: 112_000, status: 'available', note: 'Widest north-side frontage; room to turn a Long House gable-on.' },
  { id: 5, side: 'north', width: 15, depth: 34, gardenBearing: 6, price: 96_000, status: 'reserved', note: '' },
  { id: 6, side: 'north', width: 16, depth: 35, gardenBearing: 10, price: 97_500, status: 'available', note: '' },
  { id: 7, side: 'north', width: 22, depth: 44, gardenBearing: 14, price: 124_000, status: 'available', note: 'End plot backing onto the brook; mature ash (TPO) in the far corner.' },
  { id: 8, side: 'south', width: 19, depth: 40, gardenBearing: 172, price: 149_000, status: 'sold', note: 'Opposite the shared workshop.' },
  { id: 9, side: 'south', width: 17, depth: 38, gardenBearing: 175, price: 141_500, status: 'available', note: '' },
  { id: 10, side: 'south', width: 18, depth: 42, gardenBearing: 178, price: 152_000, status: 'reserved', note: '' },
  { id: 11, side: 'south', width: 16, depth: 36, gardenBearing: 182, price: 136_000, status: 'available', note: 'Gentle 1:20 fall towards the garden.' },
  { id: 12, side: 'south', width: 21, depth: 43, gardenBearing: 186, price: 168_000, status: 'available', note: 'Largest south-facing garden on the site.' },
  { id: 13, side: 'south', width: 15, depth: 33, gardenBearing: 190, price: 128_500, status: 'reserved', note: '' },
  { id: 14, side: 'south', width: 20, depth: 41, gardenBearing: 194, price: 185_000, status: 'available', note: 'Overlooks the wildflower meadow and SuDS pond.' },
]

export const plotById = (id) => PLOTS.find((p) => p.id === Number(id))

/** Plots either side on the same side of the lane: these are the neighbours whose houses can shade a garden. */
export function neighboursOf(plot) {
  return PLOTS.filter((p) => p.side === plot.side && Math.abs(p.id - plot.id) === 1)
}
