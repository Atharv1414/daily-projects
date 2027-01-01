import { useCallback, useEffect, useRef, useState } from 'react'
import { callShot, shotMap } from '../ice/skip.js'

const breathe = () => new Promise((resolve) => { setTimeout(resolve, 0) })

/** Works out the maps and the skip's call, letting the page breathe between the slow parts. An old answer is thrown away. */
export function useSkip() {
  const [answer, setAnswer] = useState(null)
  const [thinking, setThinking] = useState(false)
  const turn = useRef(0)
  useEffect(() => () => { turn.current += 1 }, [])

  const ask = useCallback(async (set, sweep) => {
    const mine = ++turn.current
    setThinking(true)
    await breathe()
    const inMap = shotMap(set.stones, { turn: 'in', sweep })
    await breathe()
    const outMap = shotMap(set.stones, { turn: 'out', sweep })
    await breathe()
    const maps = { in: inMap, out: outMap }
    const call = callShot(maps, set.stones, set.want, { sweep })
    if (mine !== turn.current) return
    setAnswer({ slug: set.slug, sweep, maps, call })
    setThinking(false)
  }, [])
  return { answer, thinking, ask }
}
