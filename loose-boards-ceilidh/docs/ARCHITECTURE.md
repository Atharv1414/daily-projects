# Architecture

## From a caller's words to a moving floor

```mermaid
sequenceDiagram
    participant C as Clock
    participant P as perform.js
    participant S as SVG
    participant R as React
    loop every frame
        C->>P: bar 12.41
        P->>P: figure "Swing", 30% through
        P->>S: move 16 groups
    end
    C->>R: bar 12 became 13
    R->>R: caption, ticks, slider, list
```

A **move** takes the positions at its start and returns a function of time. A **figure** is one or more moves with a length in bars and the words the caller uses. A **dance** is a starting formation and a list of figures. `perform` runs them in order: the end of one is the start of the next.

That gives three things for free:

- any moment can be asked for directly, so the slider can jump anywhere without playing up to it
- the drawing of a dance is the same function sampled twelve times a bar
- a dance written wrongly ends with people in the wrong places, and a test says so

## Decisions

**Positions are calculated, not keyframed.** Keyframes for sixteen people over 32 bars would be about 500 points per dance, all of which could be slightly wrong. Seven dances share eight moves. Circles, stars, swings, do-si-dos and promenades turned out to be one move, `around`, with a different radius and a different way of facing.

**SVG and direct attribute updates.** I considered canvas (faster, but it needs its own scaling, theming and accessibility) and React state for each frame (simple, but sixty renders a second of a page with a long list on it). At most eighteen groups move, so setting `transform` on each is enough. React keeps what changes once a second.

**Facing is eased at the start of each figure.** Without it people snap round like chess pieces. It is a display matter, so it lives in `positionsAt` and the moves stay exact.

**The planner tries everything.** With seven dances there are 13,699 ordered choices, about 15 ms. A cleverer search would be more code and could miss the best answer. At ten dances there are 9.8 million, and it would need one. The cost function is written in terms callers would recognise: start easy, let the energy rise, don't repeat a shape, don't leave people watching.

**The address holds the plan.** The person booking can send it to whoever has the keys to the hall. `ids` missing means "suggest for me" and `ids` empty means "I took everything out", so the two are kept apart.

**Larks and robins.** Many callers have moved from "gents and ladies" to names for the two places in a couple. It is friendlier and also clearer in code. Robins have a round skirt as well as a colour, so the roles can be told apart without seeing red and blue.

**No server.** The diary and prices are functions. Dates are plain text handled in UTC, with "today" taken in London time, so no visitor's time zone can move a booking by a day.

## Accessibility

- The hero plays for at most as long as you let it: Pause is the first control after it, and with reduced motion it never starts.
- With reduced motion, Play moves everybody one bar at a time.
- Captions are ordinary text. They are not announced live, because a screen reader would be interrupted every four seconds. The full list of figures is there to read, and each one is a button that moves the dance to that point.
- Entrances never hide text. They move it by 28 pixels, once.

## Known limits

- **Positions, not steps.** There are no feet or hands, so an arch is two people standing apart and a swing doesn't show the hold.
- **The dances are mine,** built from traditional figures. A caller may find a transition awkward that the geometry thinks is fine.
- **Spacing is checked between centres of people.** 44 cm is close, as it is in a real hall.
- **Set sizes are fixed.** Real rings grow to fit the room. The planner fits whole rings, which underestimates a big hall.
- **No sound.** The obvious next step is a tune in time with the bars.
