# Architecture

```mermaid
flowchart TB
    subgraph lib["src/lib"]
        motifs --> yoke
        yarn --> yoke
        yoke --> draw
        design[design: encode, decode, reduce]
        swatch
        basket
    end
    subgraph ui["React"]
        Designer --> design
        Designer --> yoke
        YokeCanvas --> draw
        Pattern --> yoke
        Tension --> swatch
        Basket --> basket
    end
    router[router: hash + query] <--> Designer
```

Everything on the designer page comes from one `design` object. `planYoke(design)` returns a plan with one entry per round. The picture, the pattern, the warnings and the wool are all read from that plan, so they can't disagree.

## How a yoke is planned

1. The chest, upper arms and underarm give the number of stitches at the start. The neck gives the number at the end.
2. A shaping line runs between them: straight for the first fifth, then narrowing steadily.
3. Bands are placed from the chest up, with two plain rounds between. Each takes the multiple of its motif width nearest to the line, and never more than the band below.
4. The plain rounds above the last band lose what is left, at most about a fifth of the stitches at a time.

Rejected: forcing every band to share one common multiple. It makes the sums neat but rules out most combinations of motifs. Also rejected: stretching motifs to fit, because a knitter would notice.

## Other decisions

**The design lives in the address.** A custom motif is stored in its own id as bits (`x18h17_…`), so a link needs no server or account. Every field is checked on the way in and falls back if it is wrong. The address is replaced, not pushed, on each edit: the back button leaves the page, and undo has its own buttons.

**Canvas for the yoke, SVG for charts.** A yoke has around 20,000 stitches. As SVG that could mean 20,000 DOM nodes redrawn on each slider step. On a canvas it is at most two strokes per round. The cost is that a canvas says nothing to a screen reader, so it has a label listing the bands and shades. Charts are small, so they stay as SVG and print sharply.

**The chart editor is an ARIA grid.** Only one cell is in the tab order, and the arrow keys move between cells. A drag counts as one undo step.

**Contrast uses lightness, not hue.** Red and green of the same lightness blur together at a distance. The check compares CIE L\*, the same number shown on the yarn page.

**Hash addresses.** The site can be served from any folder with no server rules. A real shop would want normal paths for search engines.

## Known limitations

* Yarn estimates use a rule of thumb: a loop uses about 4.1 times its width. Real use varies with the knitter, hence the spare tenth.
* Only round yokes, knitted from the underarm up. The body and sleeves get lengths, not full instructions.
* Sizes are typical measurements, not graded by a pattern editor. Nobody has knitted one of these.
* The drawing on the jumper is a projection on to rings, not a cloth simulation.
* Prices and the order form are a demo. Nothing is charged or sent.

## Next steps

* Short rows at the back of the neck, as many published yokes have.
* Download the pattern as a PDF with larger charts.
