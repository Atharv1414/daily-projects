# Architecture

## Rules first, pictures second

Everything a printer would argue about lives in `src/lib` as plain functions: how wide a letter is, whether a piece fits, what happens when you lift a loose line. React only draws the result. The most awkward cases (caret at the end of the line, last letter in the box, a line of nothing but spaces) are therefore quick unit tests.

`bench.js` is a reducer. Each action returns new lines, a caret and **something to say**. Keeping the message with the change means the live region, the sighted hint and the tests all read the same sentence.

## Units

One unit is 1/120 of an em. On the 12 point body in the story, ten units are a point and five are the thinnest copper space. All widths are multiples of five.

* Letter widths come from the font. `scripts/measure_type.py` reads the advance widths of Besley at weight 600 and rounds them. The JSON is committed, so building the site needs no Python.
* Whole numbers mean "tight" is `=== 0`, with no tolerance to explain.
* Letters are drawn at 110 units on a 120 unit body, because real type must keep its tails on the metal.

## Filling a line

Filling a gap with the fewest spaces is the change-making problem. Taking the widest piece each time gives a valid answer but not always the shortest: a gap of 55 is a mid and a thin, not a thick, a brass and a copper. `fill` builds the best answer for every gap up to the one it needs and remembers them, at most 480 small steps for a full line. A test checks every possible gap against the greedy answer.

Between words, the slack is shared out in steps of five units and the leftover steps go to the first gaps, so no two gaps differ by more than one piece of copper.

## The address is the document

`#/bench?l=Good~3type|by~3hand` holds the lines, with `~` marking a space and its size. Reading it applies the bench's own rules, so a hand-edited link cannot create type that does not fit or letters the case does not have.

The bench writes to the address with `replaceState`, so typing does not fill the history. It also has to notice when the address changes for another reason, such as Back. A ref holds the last value the bench wrote; anything different came from outside and is loaded.

## Which way up?

In a composing stick the type is a vertical flip of the page: the letters are upside down but still run left to right, and the first line is nearest you. One `scale(1, -1)` on each letter and a reversed line order is all it takes. It also makes a flipped b look like a p, which is what the second drill is about.

## The case on two screens

`lay.js` draws the lower case as two halves of eight columns, and a test makes sure no box crosses the middle. A wide screen puts the halves side by side. A phone stacks them, using a second set of grid positions in CSS custom properties. The page is rendered once and does not measure the window.

## What I turned down

| Option | Why not |
|---|---|
| Canvas | SVG gives sharp type at any size, text that scales, and elements to click and animate |
| Drag and drop | Slow for 60 letters and hard without a mouse. Buttons and typing cover everybody |
| A hidden text input behind the stick | Its caret and selection would disagree with the metal. A labelled text control with its own keys is more work and tells the truth. On a phone the case itself is the keyboard |
| Failing silently when a letter does not fit | The refusals are the lesson, so they are sentences |
| A saved gallery of prints | It would need a server and accounts. A link does the job |

## Limitations

* The arrangement of the case is my own tidy version of an English lay. Real ones differ from shop to shop.
* One size of one typeface. No italics, ligatures or kerning.
* Classes, places and bookings are made up and stay in the browser.
* The spilled type is a fixed scatter, not a physical simulation.

## Next steps

* A second typeface in a larger size, with its own case.
* Setting a drop capital across two lines.
* A timed drill that uses whole words.
