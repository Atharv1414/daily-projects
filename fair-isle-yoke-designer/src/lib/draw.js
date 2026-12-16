import { shade } from './yarn.js'

/** Mixes a shade towards black, for the gaps between stitches. */
export function darken(hex, amount) {
  return `rgb(${[1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - amount))).join(' ')})`
}

const TURN = Math.PI * 2

/**
 * Draws every stitch of the yoke as seen from above, chest at the rim and neck in the middle.
 * A stitch is a V: two leaning strokes that meet on the side it was knitted from.
 */
export function drawFromAbove(ctx, plan, side) {
  const middle = side / 2
  const rim = middle * 0.985
  const hole = rim * (plan.neck / plan.base)
  const deep = (rim - hole) / plan.rounds
  ring(ctx, plan, {
    edge: (round) => rim - deep * round,
    point: (radius, angle) => [middle + radius * Math.sin(angle), middle + radius * Math.cos(angle)],
    circle: (radius) => ctx.arc(middle, middle, radius, 0, TURN),
    from: -Math.PI, to: Math.PI,
  })
}

/** Draws the jumper from the front: body and sleeves plain, with the near half of the yoke on top. */
export function drawFront(ctx, plan, design, width, height) {
  const main = shade(design.main).hex
  const cx = width / 2
  const top = height * 0.12
  const join = height * 0.43
  const chest = width * 0.34
  const neck = width * 0.115
  const hem = height * 0.95

  ctx.lineJoin = 'round'
  for (const dir of [-1, 1]) {
    plain(ctx, main, [
      [cx + dir * chest * 0.62, height * 0.23], [cx + dir * chest * 1.04, height * 0.35],
      [cx + dir * width * 0.47, height * 0.83], [cx + dir * width * 0.385, height * 0.86], [cx + dir * chest * 0.74, height * 0.56],
    ], height)
  }
  plain(ctx, main, [
    [cx - chest * 0.8, height * 0.36], [cx + chest * 0.8, height * 0.36], [cx + chest * 0.78, hem], [cx - chest * 0.78, hem],
  ], height)

  // Each round is an ellipse. They rise and shrink towards the neck, like rings round a cone.
  const at = (round) => {
    const t = round / plan.rounds
    const ease = t ** 1.25
    return { rx: chest * 1.1 - (chest * 1.1 - neck) * t, cy: join - chest * 0.36 - (join - chest * 0.36 - top) * ease }
  }
  ctx.save()
  ring(ctx, plan, {
    edge: (round) => round,
    point: (round, angle) => {
      const { rx, cy } = at(round)
      return [cx + rx * Math.sin(angle), cy + rx * 0.4 * Math.cos(angle)]
    },
    circle: (round) => {
      const { rx, cy } = at(round)
      ctx.ellipse(cx, cy, rx, rx * 0.4, 0, 0, TURN)
    },
    from: -Math.PI / 2 - 0.35, to: Math.PI / 2 + 0.35, half: true,
  })
  ctx.restore()

  // Neckband, then the inside of the neck behind it.
  const collar = at(plan.rounds)
  ctx.beginPath()
  ctx.ellipse(cx, collar.cy, collar.rx, collar.rx * 0.4, 0, 0, TURN)
  ctx.fillStyle = darken(main, 0.55)
  ctx.fill()
  ctx.lineWidth = height * 0.022
  ctx.strokeStyle = darken(main, 0.12)
  ctx.stroke()
}

function plain(ctx, hex, points, height) {
  ctx.beginPath()
  points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
  ctx.closePath()
  ctx.lineWidth = height * 0.035
  ctx.strokeStyle = hex
  ctx.fillStyle = hex
  ctx.stroke()
  ctx.fill()
  ctx.save()
  ctx.clip()
  ctx.lineWidth = 1
  ctx.strokeStyle = darken(hex, 0.22)
  ctx.beginPath()
  const gap = height / 90
  const right = Math.max(...points.map((p) => p[0]))
  for (let x = Math.min(...points.map((p) => p[0])); x < right; x += gap) {
    ctx.moveTo(x, 0)
    ctx.lineTo(x, height)
  }
  ctx.stroke()
  ctx.restore()
}

function ring(ctx, plan, shape) {
  ctx.lineCap = 'round'
  plan.perRound.forEach((round, i) => {
    const outer = shape.edge(i)
    const inner = shape.edge(i + 1)
    const ground = shade(round.colour).hex
    ctx.beginPath()
    shape.circle(outer)
    ctx.fillStyle = darken(ground, 0.28)
    ctx.fill()

    const step = TURN / round.stitches
    const [ax, ay] = shape.point(outer, 0)
    const [bx, by] = shape.point(outer, step)
    const thick = Math.hypot(bx - ax, by - ay) * 0.5
    for (const wanted of round.row ? ['.', '#'] : ['.']) {
      ctx.beginPath()
      for (let s = 0; s < round.stitches; s += 1) {
        if (round.row && round.row[s % round.row.length] !== wanted) continue
        const angle = -Math.PI + s * step
        if (angle < shape.from || angle > shape.to) continue
        const foot = shape.point(outer, angle + step / 2)
        const left = shape.point(inner, angle + step * 0.22)
        const right = shape.point(inner, angle + step * 0.78)
        ctx.moveTo(left[0], left[1])
        ctx.lineTo(foot[0], foot[1])
        ctx.lineTo(right[0], right[1])
      }
      ctx.lineWidth = Math.max(0.5, thick)
      ctx.strokeStyle = wanted === '#' ? shade(round.pattern).hex : ground
      ctx.stroke()
    }
  })
  if (!shape.half) {
    // Cut the neck out, so whatever is behind shows through.
    ctx.globalCompositeOperation = 'destination-out'
    ctx.beginPath()
    shape.circle(shape.edge(plan.rounds))
    ctx.fill()
    ctx.globalCompositeOperation = 'source-over'
  }
}
