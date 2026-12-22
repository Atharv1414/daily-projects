/**
 * What each dish is made of, as [piece, how many on a full platter, scale]. Listed bottom to top.
 * `bed` is the colour that shows between pieces. Salads the café adds later use a plain green mix.
 */
export const RECIPES = {
  'sumac-tomatoes': { bed: '#b32a18', pieces: [['cherry', 12, 1.15], ['tomato', 17, 1.25], ['herb', 5, 0.7], ['paprika', 14, 1]] },
  'peas-beans': { bed: '#2f6a2a', pieces: [['bean', 14, 1.15], ['pea', 30, 1], ['tarragon', 6, 0.9], ['seed', 9, 0.8]] },
  carrots: { bed: '#b9541a', pieces: [['carrot', 19, 1.15], ['date', 8, 1], ['dukkah', 24, 1.1], ['herb', 3, 0.6]] },
  beetroot: { bed: '#560a2c', pieces: [['beetWedge', 11, 1.2], ['beet', 13, 1.15], ['dill', 8, 1]] },
  'squash-orzo': { bed: '#e3bd62', pieces: [['orzo', 38, 1.05], ['kale', 7, 1], ['squash', 12, 1.05], ['pumpkinSeed', 11, 0.95]] },
  'harissa-aubergine': { bed: '#fff6e2', pieces: [['aubergine', 15, 1.25], ['swirl', 6, 1.15], ['herb', 5, 0.65], ['seed', 12, 0.6]] },
  'cucumber-radish': { bed: '#bcd98a', pieces: [['ribbon', 12, 1.1], ['radish', 11, 1.05], ['onion', 7, 0.9], ['paprika', 9, 1]] },
  'cous-cous': { bed: '#e0b551', pieces: [['grain', 70, 1.25], ['courgette', 9, 1], ['walnut', 7, 0.95], ['herb', 6, 0.7]] },
  'sprout-slaw': { bed: '#94b84c', pieces: [['shredDark', 18, 1.1], ['shred', 24, 1.15], ['cranberry', 10, 1], ['almond', 9, 0.95]] },
  'kidney-beans': { bed: '#6a1519', pieces: [['kidney', 24, 1.1], ['cucumber', 8, 0.95], ['onion', 6, 0.9], ['herb', 6, 0.7]] },
  'leeks-feta': { bed: '#cfe09a', pieces: [['leekLong', 10, 1.1], ['leek', 9, 1], ['feta', 9, 0.95], ['herb', 4, 0.6]] },
  'paprika-sweet-potato': { bed: '#a83c10', pieces: [['potato', 21, 1.2], ['paprika', 22, 1.1], ['herb', 4, 0.65]] },
  'harissa-chicken': { bed: '#7a2f12', pieces: [['chicken', 9, 1.2], ['herb', 4, 0.7]] },
  tofu: { bed: '#e9c98a', pieces: [['tofu', 16, 1.2], ['herb', 4, 0.6]] },
}
export const PLAIN = { bed: '#2f6a2a', pieces: [['tarragon', 16, 1.2], ['herb', 14, 1], ['pea', 10, 1]] }
export const recipeFor = (id) => RECIPES[id] ?? PLAIN
