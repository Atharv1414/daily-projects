# Architecture

```mermaid
sequenceDiagram
    participant V as Visitor
    participant B as Bench
    participant U as useThrow
    participant W as stones.js
    V->>B: moves the broom or the weight
    B->>B: writes the shot to the address
    B->>W: trace() for the dotted path
    V->>B: Throw
    B->>U: start(stones, shot)
    loop every animation frame
        U->>W: advance() in 0.02 s steps
        U-->>B: copy of the stones
    end
    V->>U: Sweep!
    U->>W: sweepFrom = where the stone is now
    U-->>B: finished, score(), words for the result
```

## Decisions

### The physics is a plain module
`src/ice/stones.js` knows nothing about React or drawing. The animation, the dotted path, the shot map, the skip and the tests all use the same `advance()`. So the picture can never disagree with the map, and a shared link always gives the same result.

### How a stone is modelled
* **Friction** is constant at 0.08 m/s². That gives the 14 seconds between hog lines that players expect on good ice.
* **The bend** is a small steady push at right angles to travel. Because it is steady, it turns a slow stone more than a fast one, which is the hook players see at the end of a draw. Why real stones curl is still argued about by physicists, so this copies the effect and does not explain it.
* **Sweeping** cuts friction by 10% and the bend by 45%, from wherever the sweepers start until the stone stops.
* **Collisions** are between equal discs and keep 90% of the closing speed. A stone stops spinning once it has hit something.

*Rejected:* a physics library. It would be larger than the whole site, and the part that matters, the bend, would still have to be written by hand.

### Fixed steps, not frame times
The world moves in steps of 0.02 s however fast the screen refreshes. Using frame times would give different shots on different devices. At that step the fastest stone moves 7 cm, half its radius, so nothing passes through anything.

### The skip looks for forgiving shots
1. Throw a grid of 23 aims × 26 weights × 2 turns. This is also the map.
2. Rank each shot by how many of its eight neighbours work as well.
3. Throw the best 24 another 49 times each with realistic errors, weighted by a bell curve.
4. Look a little to each side of the winner.

This takes 0.25 to 0.6 s on a laptop, in three parts with a pause between them so the button can say "The skip is thinking". *Rejected for now:* a web worker. It would be right if the grid grew.

### State in the address
Situation, aim, weight, turn, sweeping, team, hours and session are all in the address. Anything out of range is ignored, not corrected, so a broken link opens a normal page.

### Colour is never alone
Red stones have a bar for a handle and yellow ones a ring. The shot map has a text summary, and everything it does can also be done with the sliders.

## Look

Pale ice blue, the aubergine of the outer ring, and the red and yellow of the handles. Unbounded is wide, heavy and round, like a stone. Large circles are used once, on the booking band, where the page itself becomes a set of rings. The dark theme dims the hall and leaves the ice lit.

## Limitations

* Bookings and league results are made up in the browser. Nothing is saved or sent.
* Stones do not pick up spin from each other, and there is no free guard zone rule, because every problem is the last stone of an end.
* How ice wears is a believable curve and not a measurement.
* A live "Sweep!" is not stored in the address. Planned sweeping is.

## Next steps

* Play a whole end against the skip.
* Let visitors place the stones and share their own problem.
