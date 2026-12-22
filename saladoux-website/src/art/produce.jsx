/**
 * Cut-paper food. Each piece is a few flat shapes centred on 0,0 and roughly 30 units long, drawn
 * once per page as an SVG symbol and stamped many times with <use>.
 */
const C = {
  tomato: '#d8321f', tomatoIn: '#f0674a', seed: '#ffd9a0',
  pea: '#6fa52e', peaLight: '#a5cc4f', bean: '#3f7d2c', beanLight: '#6ba544', leaf: '#235c33', herb: '#3b8a43',
  carrot: '#ee7a1a', carrotLight: '#ffa347', date: '#5a2a1c', dateLight: '#8a4a2c', nut: '#c98f4e', nutLight: '#efcf9a',
  beet: '#7a1240', beetLight: '#b32a63', beetRing: '#d45b8b',
  squash: '#f6a81c', squashLight: '#ffc95a', kale: '#1d4a30', kaleVein: '#4f8a55', orzo: '#f7e6b4', orzoEdge: '#e0c47c',
  aubergine: '#3c1a45', aubergineIn: '#c9793a', aubergineSpot: '#8f3f1c', yoghurt: '#fff6e2',
  cucumber: '#2f7a3a', cucumberIn: '#cfe6a0', cucumberSeed: '#eef5cf', radish: '#e2306a', radishIn: '#fff3f3', onion: '#c25a9e', onionLight: '#ecb4d6',
  grain: '#f4d27a', grainDark: '#dcaf48', courgette: '#4f8f34', courgetteIn: '#e9f0b4',
  sprout: '#b7d06a', sproutDark: '#86ad3d', cranberry: '#a5142f',
  kidney: '#8a1f24', kidneyLight: '#c04a42', leek: '#8fbf5a', leekIn: '#e4efb8', leekCore: '#fbfbe4', feta: '#ffffff', fetaEdge: '#e6e4d2',
  potato: '#e0601c', potatoLight: '#f58b3c', paprika: '#9c2c12',
  chicken: '#b9531d', chickenLight: '#e08a3c', char: '#4a1d10', tofu: '#f6dfae', tofuEdge: '#d9a24e', tofuTop: '#fff2d2',
  bread: '#ecc07c', breadLight: '#f8dda6', breadChar: '#a8672c',
}

const PIECES = {
  tomato: <><path fill={C.tomato} d="M-16-3C-13-13 11-15 16-4 14 9 5 14-1 14-9 13-15 7-16-3z" /><path fill={C.tomatoIn} d="M-11-3C-8-9 7-10 11-4 9 4 4 8-1 8-6 8-10 4-11-3z" /><path fill={C.seed} d="M-7-3l4-2 1 4-3 2zM2-5l5 1-2 4-4-1zM-2 2l4-1 0 4-3 1z" /></>,
  cherry: <><path fill={C.tomato} d="M-10-3C-7-12 8-12 11-2 12 7 4 12-2 11-9 10-12 4-10-3z" /><path fill={C.tomatoIn} d="M-4-7C-1-9 4-8 5-6 3-5-2-4-5-3z" /></>,
  pea: <><path fill={C.pea} d="M-7-1C-6-8 5-9 7-2 8 5 2 8-2 7-6 6-8 3-7-1z" /><path fill={C.peaLight} d="M-3-5C-1-6 2-6 3-4 1-3-2-2-4-2z" /></>,
  bean: <><path fill={C.bean} d="M-24 4C-14-5 8-9 24-5 25-2 24 0 22 1 8-2-10 4-21 9-24 9-25 6-24 4z" /><path fill={C.beanLight} d="M-17 3C-8-2 6-4 16-3 6-2-6 2-15 6z" /></>,
  tarragon: <><path fill={C.leaf} d="M-16 2C-7-7 6-7 17-2 7 4-6 7-16 2z" /><path fill={C.herb} d="M-11 1C-4-3 5-3 12-2 4 0-4 2-11 1z" /></>,
  herb: <path fill={C.herb} d="M0 14l-2-9-9 3 4-7-7-3 7-3-2-8 7 4 2-8 4 8 7-3-3 8 7 4-8 2 2 8-7-4z" />,
  dill: <path fill="none" stroke={C.herb} strokeWidth="2" strokeLinecap="round" d="M-14 6C-4 4 6-2 14-9M-8 5l-5-8M-3 3l-5-10M3 0L0-10M8-4l0-8M-6 4l0 8M0 2l3 8M6-2l6 5" />,
  seed: <path fill={C.nutLight} d="M-6 0C-3-4 3-4 7 0 3 4-3 4-6 0z" />,
  pumpkinSeed: <><path fill="#7c9a3a" d="M-8 0C-4-6 4-5 9 0 4 5-4 6-8 0z" /><path fill="#b9cc74" d="M-4-1C-1-3 3-2 5 0 2 1-2 1-4-1z" /></>,
  carrot: <><path fill={C.carrot} d="M-26-5C-12-9 10-8 25-2 27 1 25 4 22 5 6 7-14 8-25 6-29 3-29-3-26-5z" /><path fill={C.carrotLight} d="M-20-3C-8-5 6-5 16-1 4 0-10 1-20 0z" /></>,
  date: <><path fill={C.date} d="M-11-2C-7-9 6-8 11-1 9 7-4 9-10 4z" /><path fill={C.dateLight} d="M-6-3C-3-5 2-5 5-3 2-1-3 0-6-1z" /></>,
  dukkah: <path fill={C.nut} d="M-3-2l5-1 1 4-4 2z" />,
  beet: <><path fill={C.beet} d="M-15-6C-6-14 10-13 16-3 15 7 4 14-7 12-15 8-18 0-15-6z" /><path fill={C.beetLight} d="M-9-4C-3-9 7-8 10-2 9 4 2 8-5 7-10 4-11 0-9-4z" /><path fill={C.beetRing} d="M-4-2C0-5 4-4 5-1 4 2 0 4-3 3-5 2-6 0-4-2z" /></>,
  beetWedge: <><path fill={C.beet} d="M-16 8C-14-6-2-14 16-11 15 2 2 13-16 8z" /><path fill={C.beetLight} d="M-9 5C-7-3 0-8 11-7 9 1 1 7-9 5z" /></>,
  squash: <><path fill={C.squash} d="M-12-10l21-2 5 18-22 7z" /><path fill={C.squashLight} d="M-12-10l21-2 1 6-20 3z" /></>,
  orzo: <><path fill={C.orzo} d="M-8 0C-5-4 5-4 8 0 5 4-5 4-8 0z" /><path fill={C.orzoEdge} d="M-5 1C-2 3 3 3 6 1 4 4-3 4-5 1z" /></>,
  kale: <><path fill={C.kale} d="M-22 3l5-8 1-6 6 2 4-7 6 5 7-5 3 7 8 0-2 7 5 5-8 3-3 6-7-4-6 5-5-5-7 3z" /><path fill={C.kaleVein} d="M-16 2L14-1 15 1-15 4zM-6 2l4-7 2 0-3 7zM3 1l5-6 2 1-4 6z" /></>,
  aubergine: <><path fill={C.aubergine} d="M-20-6C-10-15 12-14 21-3 21 8 8 14-6 13-17 11-24 3-20-6z" /><path fill={C.aubergineIn} d="M-16-4C-8-11 10-10 17-2 16 6 6 10-5 10-14 8-19 2-16-4z" /><path fill={C.aubergineSpot} d="M-9-4l5-1 0 3-5 1zM0-6l6 1-2 3-4-1zM-4 3l6-1 1 3-6 1zM7 1l4-1 0 3-4 1z" /></>,
  swirl: <path fill={C.yoghurt} d="M-20 2C-14-7-6 4 0-3 6-9 10 2 20-4 22 1 16 6 9 4 5 2 2 8-5 7-9 6-14 9-20 2z" />,
  cucumber: <><path fill={C.cucumber} d="M-13-4C-10-14 9-14 13-4 15 6 6 14-2 13-11 12-15 4-13-4z" /><path fill={C.cucumberIn} d="M-10-3C-8-11 7-11 10-3 11 5 5 10-1 10-8 9-12 3-10-3z" /><path fill={C.cucumberSeed} d="M-5-4l3-2 1 4zM3-6l3 3-4 1zM-5 2l4 0-1 4zM3 2l4 1-3 3z" /></>,
  ribbon: <><path fill={C.cucumber} d="M-28-4C-18-14-10 4 0-4 10-12 18 4 28-6l2 9C20 13 12-3 2 5-8 13-16-3-27 7z" /><path fill={C.cucumberIn} d="M-26-1C-18-10-10 6 0-1 10-8 18 7 28-3l1 3C19 10 12-5 2 2-8 9-16-6-26 4z" /></>,
  radish: <><path fill={C.radish} d="M-12-3C-9-13 9-12 12-3 13 7 5 13-2 12-10 11-14 4-12-3z" /><path fill={C.radishIn} d="M-9-3C-7-10 7-9 9-2 10 5 4 9-2 9-8 8-11 3-9-3z" /></>,
  onion: <path fill="none" stroke={C.onion} strokeWidth="3.4" strokeLinecap="round" d="M-14 6C-12-10 8-13 15 1M-7 7C-5-3 4-5 8 3" />,
  grain: <><path fill={C.grain} d="M-4-2l4-2 4 3-2 5-5 0z" /><path fill={C.grainDark} d="M-3 3l5 1 2-4 1 3-3 3-4 0z" /></>,
  courgette: <><path fill={C.courgette} d="M-14-3C-11-13 10-13 14-3 15 7 6 13-2 12-12 11-16 4-14-3z" /><path fill={C.courgetteIn} d="M-10-2C-8-10 7-9 10-2 11 5 5 9-1 9-8 8-12 3-10-2z" /></>,
  walnut: <><path fill={C.nut} d="M-11-2l5-7 6 2 6-3 5 7-2 7-7 1-3 4-6-3z" /><path fill={C.dateLight} d="M-6-3l5 2 0 6-2 1-1-5-4-1zM3-5l1 5 5 1 0 2-7-1-1-7z" /></>,
  shred: <path fill="none" stroke={C.sprout} strokeWidth="4.5" strokeLinecap="round" d="M-18 5C-10-9 4 5 18-7" />,
  shredDark: <path fill="none" stroke={C.sproutDark} strokeWidth="4" strokeLinecap="round" d="M-15-4C-7 9 5-8 15 4" />,
  cranberry: <><path fill={C.cranberry} d="M-7-2C-4-7 5-6 7 0 5 6-4 6-7 2z" /><path fill="#d8425a" d="M-3-3l4-1 1 2-4 1z" /></>,
  almond: <><path fill={C.nutLight} d="M-12 1C-6-7 4-7 13-1 5 7-6 8-12 1z" /><path fill="none" stroke={C.nut} strokeWidth="1.6" d="M-12 1C-6-7 4-7 13-1 5 7-6 8-12 1z" /></>,
  kidney: <><path fill={C.kidney} d="M-13-3C-9-11 7-11 13-3 15 5 8 9 4 5 1 2-3 2-6 6-11 9-15 3-13-3z" /><path fill={C.kidneyLight} d="M-7-5C-3-8 4-7 8-4 3-4-3-3-7-2z" /></>,
  leek: <><path fill={C.leek} d="M-14-3C-11-13 10-13 14-3 15 7 6 14-2 13-12 12-16 4-14-3z" /><path fill={C.leekIn} d="M-10-2C-8-9 7-9 10-2 11 5 5 9-1 9-8 8-12 3-10-2z" /><path fill={C.leek} d="M-6-2C-4-6 4-6 6-1 6 3 3 6-1 5-5 5-7 2-6-2z" /><path fill={C.leekCore} d="M-3-1C-2-3 2-3 3-1 3 2 1 3-1 3-3 2-4 1-3-1z" /></>,
  leekLong: <><path fill={C.leek} d="M-28-7l30 1 26 2 0 10-28 2-28-1z" /><path fill={C.leekCore} d="M-28-7l22 1-2 13-20 0z" /><path fill={C.leaf} d="M4 0l24-1 0 2-24 1z" /><path fill={C.potatoLight} opacity=".55" d="M-20-3l10 0-1 3-9 0zM-3-3l9 1-1 2-8 0z" /></>,
  feta: <><path fill={C.feta} d="M-13-4l7-8 12 1 8 7-3 11-11 5-11-5z" /><path fill={C.fetaEdge} d="M-13-4l5 3 10 1 12-4-3 11-11 5-11-5z" /></>,
  potato: <><path fill={C.potato} d="M-22 7C-20-7-4-14 21-10 23-4 21 1 17 4 6 12-12 14-22 7z" /><path fill={C.potatoLight} d="M-15 5C-12-4 0-8 16-7 12 1-1 8-15 5z" /><path fill={C.paprika} d="M-5-2l3-1 0 2zM4-4l3 0-1 2zM-9 3l3-1 0 2zM1 2l3-1 0 2z" /></>,
  paprika: <path fill={C.paprika} d="M-2-1l3-1 1 2-2 2z" />,
  chicken: <><path fill={C.chicken} d="M-30 0C-26-16-6-20 10-16 26-13 33-2 27 8 18 19-4 20-18 15-27 12-32 7-30 0z" /><path fill={C.chickenLight} d="M-23-1C-18-12-4-14 8-11 18-9 23-3 20 3 6-3-8-2-20 5z" /><path fill={C.char} d="M-14-10l5-2 4 22-5 1zM2-13l5 0 4 24-5 1zM17-9l4 2 2 14-4 2z" /></>,
  tofu: <><path fill={C.tofu} d="M-15-10l25-3 6 5 0 17-25 4-6-5z" /><path fill={C.tofuTop} d="M-15-10l25-3 6 5-25 3z" /><path fill={C.tofuEdge} d="M-9-5l0 18-6-5 0-18zM-5 2l16-2 0 2-16 2z" /></>,
}
export const PIECE_NAMES = Object.keys(PIECES)

/** The hidden sheet of symbols. One per page, before anything that uses it. */
export function ProduceSheet() {
  return (
    <svg width="0" height="0" className="produce-sheet" aria-hidden="true" focusable="false">
      <defs>{Object.entries(PIECES).map(([id, art]) => <g key={id} id={`p-${id}`}>{art}</g>)}</defs>
    </svg>
  )
}

/** One piece on its own, for small decorations. */
export function Piece({ name, className = '', size = 48 }) {
  return <svg className={className} width={size} height={size} viewBox="-30 -30 60 60" aria-hidden="true"><use href={`#p-${name}`} /></svg>
}
