const FAQ = [
  ['Do I need to be on the Right to Build register?', 'It helps. Councils in England must grant enough planning permissions to meet demand on their self-build register, and Ashby Cottrell gives registered buyers first refusal for two weeks on each released plot.'],
  ['What happens if I start before claiming CIL exemption?', 'You lose it. The exemption form and the commencement notice must both reach the council before any work starts on site, including groundworks. On a 132 m² house here that is £12,540.'],
  ['Can I live in the house before it is finished?', 'Once Building Control signs off completion. Some owners finish second fix, flooring and decorating themselves after moving in.'],
  ['How do self-build mortgages work?', 'Most release money in stages after an inspection: foundations, wall plate, watertight, first fix, completion. You fund each stage first and are paid back, so plan a cash buffer of roughly one stage.'],
  ['Must I live there?', 'Yes, for at least three years after completion. That is a condition of the CIL exemption, and of the community land trust lease.'],
]

export default function Guide() {
  return (
    <article className="page narrow guide">
      <p className="eyebrow mono">Sheet 03 · Guide</p>
      <h1 tabIndex={-1}>Self-build, in plain English</h1>
      <p className="lede">You buy the land, you commission the house, and you own the result at cost. Here is what changes compared with buying from a developer.</p>

      <h2>Money</h2>
      <ul className="ticks">
        <li><strong>VAT.</strong> Building a new home is zero-rated. If you buy materials yourself, reclaim the VAT once with the DIY housebuilders scheme within three months of completion.</li>
        <li><strong>Stamp duty.</strong> You pay it on the plot only, at non-residential rates because there is no house on it yet: nothing below £150,000.</li>
        <li><strong>Community Infrastructure Levy.</strong> {`£95 per m²`} here, waived for self-builders who claim before starting.</li>
        <li><strong>Contingency.</strong> Budget 10%. The usual surprises are ground conditions and price rises between quote and order.</li>
      </ul>

      <h2>Planning</h2>
      <p>The site has outline permission and a design code. Your application only covers the house itself, so it is decided in about eight weeks. A pattern-book design arrives pre-checked against the code; the plot pages show if one won't fit your plot.</p>

      <h2>Sunlight, and why we show it</h2>
      <p>Planners use the Building Research Establishment's test for gardens: at least half the garden should get two hours or more of sun on 21 March. Every Harrowfield garden passes with any pattern-book house, because the plots are deep. The difference you will notice is on the terrace by the back door. A north-facing garden behind a two-storey house across the plot gets little sun there in spring; turn the same house gable-on, or choose the single-storey Garden Studio, and it gets hours more.</p>

      <h2>Questions people ask</h2>
      {FAQ.map(([q, a]) => (
        <details key={q} className="faq">
          <summary>{q}</summary>
          <p>{a}</p>
        </details>
      ))}
    </article>
  )
}
