# Architecture

## Layers

```mermaid
flowchart TB
    subgraph Pure["src/box: plain functions, no React, no clock of its own"]
        N[NEEDS table] --> BL["blockers(): the reasons"]
        N --> FR["isFree(): bit masks"]
        FR --> PL["plan(): breadth-first search"]
        RT[ROUTES: stops and holds] --> TK["tick(box, dt)"]
        BL --> WK["work(box, lever)"]
        RT --> WK
    end
    TK & WK --> UB[useBox hook]
    UB --> UI[React components]
```

The whole state of the box is one plain object. `work` answers a pulled lever and `tick` moves time on, and both return a new object. React draws the latest one. That is why the tests can run hours of traffic in about two seconds.

## Decisions

| Decision | Instead of | Why |
|---|---|---|
| One table of what each signal needs; the reverse locking is derived from it | Two hand-written tables | Real frames were built from one table too. Two would drift apart. |
| The frame is a single number, one bit per lever | An object of booleans | Every position can be visited, and the planner is fast enough to run as you play. |
| `blockers` (explains) and `isFree` (fast) are separate | Only one of them | The search asks thousands of times and needs no words. A test compares the two in all 16,384 positions. |
| Trains carry a list of what they hold, from one place to another | Track circuits modelled piece by piece | Ten lines of data per route, and each hold carries the sentence shown to the visitor. |
| Signals go back to danger behind a train | Leave it to the visitor | Without this a second train could follow the first past the same clear signal. |
| Simulation time comes from `requestAnimationFrame`, at most 0.1 s a step | Wall-clock time | A tab left in the background pauses. It does not jump a train through a signal. |
| Levers are `<button aria-pressed>` with CSS perspective | Canvas or a 3D library | Free keyboard, focus and screen-reader support, and no download. |
| Small hand-written router | React Router | Five flat pages. |

## Accessibility

* The frame is a labelled group. Tab moves through the levers and the arrow keys, Home and End jump along it.
* Refusals and train news are live regions. The diagram's text alternative says which signals are clear, how the points lie and whether the road is open, and is rebuilt as they change.
* With reduced motion there are no transitions, and trains move in steps of about a carriage length and stop exactly at signals.
* Bell codes can be read by eye: the bell moves with each beat.

## Known limitations

* The junction is simplified. A real box would also have shunting signals, detection on the points and track circuits, and the block instruments would need the next box to agree.
* The trailing crossover is locked only for trains that run over it from the branch, as on many small junctions.
* Places left on the booking page are invented from the date, because there is no server.
* Sound needs Web Audio. Without it everything still works silently.

## Next steps

A second signalman over WebRTC at the next box, so that bell codes have to be sent to a real person, and a layout editor that builds the locking table from a drawing.
