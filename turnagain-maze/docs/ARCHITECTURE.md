# Architecture

```mermaid
flowchart TB
    subgraph maze["src/maze: no React, no browser"]
        G[geometry<br/>201 cells in rings, SVG paths] --> P[planting<br/>hedges and 26 gates, fixed seed]
        P --> D[day<br/>a date becomes a set of shut gates]
        S[solve<br/>shortest, right hand, random walk] --> D
        D --> W[walk<br/>arrow keys, sight, share links]
    end
    subgraph visit["src/visit"]
        C[calendar<br/>London time, opening days]
        B[booking<br/>slots, prices, checks]
    end
    maze --> UI[Pages and MazePlan]
    visit --> UI
    UI <--> A[Address bar<br/>day, party, whole walk]
```

There is no server. A date is the seed, so every visitor works out the same maze for the same day, and a link to a walk
means the same thing on any machine.

## The maze

* **A disc, not a grid.** Rings of 8, 16 and 32 cells keep the paths about the same width. A cell's neighbours are listed
  clockwise, and that one choice does three jobs: the right-hand rule is "the one before where you came from", a shared
  walk is one digit per step, and drawing knows which way each arc bends.
* **Hedges.** A depth-first search plants a maze with one way between any two places. Then 24 gaps are added, each joining
  two places at least 12 steps apart, so every loop is a real choice.
* **Gates.** Each day tries 14 random sets of shut gates and keeps the one closest to the length the keeper wants for that
  weekday. A gate may shut only if its two sides are still joined another way. That is enough to prove nothing else is cut
  off, and it is the reason a day takes 0.7 ms and not 12 ms, which was the time when the whole maze was checked again.
* **"If you turn at random"** is not simulated. It is the expected hitting time of a random walk: 201 linear equations,
  solved by elimination in about 2 ms. A test compares it with 3,000 real random walks.

## Decisions

| Decision | Instead of | Why |
|---|---|---|
| The date is the seed | Storing layouts | Nothing to host, and any past or future day can be opened. The cost: changing the planting changes every old link. |
| Arrow keys follow the screen | "In, out, clockwise" | On a disc, "in" is up at the bottom and down at the top. Pressing the way you can see is easier. Ways on are dealt out to arrows so each has its own, and a test checks every cell. |
| One outward path per cell | Allowing forks | Two paths leaving in nearly the same direction could not be told apart by keys. |
| Seeing only where you have been | Always the full plan | From above it is a picture. From inside it is a maze. The full plan is one tick away. |
| State in the address | A store | Days, parties and walks can be shared, and back works. Bad values are dropped, not trusted. |
| Forty lines of router | A routing library | Six pages with no nesting. |
| SVG | Canvas | Themes, sharp edges at any size, and shapes that can be clicked. A full plan is a handful of paths, because segments are joined. |

## Accessibility

The walk is described after every move ("12 steps so far. You can go up or left."), so it can be done without seeing the
plan. Levels are always a word as well as dots. Errors are listed at the top, linked to their fields, and take focus. Motion
stops for `prefers-reduced-motion`. Every page passes axe in both themes, on desktop and phone.

## Limits

* The spaces left in each time slot are made up from the date.
* A booking lives only until the page is closed, and there is no payment or email.
* The spoken directions make the maze possible without sight, but nobody who uses a screen reader has tested it.

## Next steps

* A printable plan and a bench number for "come and find me".
* A leaderboard, which would need a server that checks each walk with the same `decodeWalk`.
