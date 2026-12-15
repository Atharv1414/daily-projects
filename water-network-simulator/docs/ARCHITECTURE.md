# Architecture

## The pieces

```mermaid
flowchart TD
    INP[EPANET .inp file] --> R[inp: reader, every bad line reported]
    GEN[generator: Thornby] --> N
    R --> N[(Network<br/>nodes, links, valves, patterns)]
    N --> S[solver: Newton on heads and flows]
    S <--> L[sparse_ldl: ordering + symbolic once,<br/>numeric factor every iteration]
    C[Conditions<br/>demands, leaks, shut links, tank levels] --> S
    S --> D[simulation: 24-hour clock, tanks, controls, bursts]
    S --> I[isolation: valve sections, outage ranking]
    S --> B[locator: signatures, logger placement, posterior]
    D & I & B --> CLI[wns command line]
```

`Network` never changes once built. Everything that differs between scenarios (a burst, a shut section, tonight's demand) lives in `Conditions`. This is what makes the scenario work cheap: 1,536 shut-offs and 16,884 burst scenarios reuse one ordering and one symbolic factorisation, and each thread needs only its own copy of the solver's scratch space.

## The hydraulic problem

Every junction must balance (water in = water out) and every pipe must obey Hazen-Williams, where head loss grows with flow^1.852. That is one non-linear equation per junction and per pipe. The solver uses Todini and Pilati's global gradient algorithm, the same method as EPANET: linearise every pipe around its current flow, eliminate the flows, and solve a sparse symmetric system for heads only. It typically settles in 7 to 11 iterations at any size tested.

### Decisions

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Demands and leaks | Extra links to the atmosphere with an inverted pressure-flow law | Evaluating demand from pressure at each node | The square-root law has infinite slope at zero pressure, so the direct form makes Newton jump. Inverted, the slope is zero there and can be bounded. It also keeps the matrix positive definite. |
| Linear algebra | Own sparse LDLᵀ with minimum-degree ordering | Eigen or SuiteSparse; conjugate gradients | The whole factorisation is about 200 lines and the pattern is fixed, so a library adds a dependency without adding speed. Iterative solvers struggle because conductances span more than ten orders of magnitude. |
| One-way devices | Steep linear barrier (10⁸ m per m³/s) | Adding and removing links from the matrix | The pattern stays fixed. The price is a tiny slip: 50 m of head pushes 0.0005 L/s the wrong way through a shut check valve. |
| Customer taps | A stiffer barrier (10¹⁰) | The same barrier | The first version used one value. With 1,200 taps leaning on it, deliveries came out 0.5% above demand. |
| Isolated areas | Flood fill before solving; unreachable junctions get an identity row | Tiny conductance on closed pipes | The tiny-conductance trick gives numbers for heads that do not exist. Here the result says "cut off". |
| PRVs | Three-state logic checked every iteration, downstream head pinned by a penalty | Solving for valve position | Same approach as EPANET, so results can be compared. |
| Errors in input files | Collect them all, with line numbers | Throw on the first | Model files are edited by hand and have thousands of lines. |
| Randomness | SplitMix64 with hand-written distributions | `std::normal_distribution` | Standard distributions give different numbers on different standard libraries, and CI runs both. |

### Warm starts

Starting Newton from the pre-incident solution sounds obviously better. Measured, it makes the outage ranking about 20% faster, but burst scenarios take about twice as long as from a cold start: a new burst moves flows far from the old solution, while the flat first guess is equally wrong everywhere and settles evenly. So the outage ranking uses it and the burst library does not.

## Checking against EPANET

`tools/epanet_reference.py` runs the real EPANET 2.2 engine over the 135-node test town and saves every head and flow. The C++ tests replay both days and compare all whole hours:

| Case | Worst head difference | Worst flow difference |
|---|---:|---:|
| Normal day, fixed demands, pump controls, tank | 0.00001 m | 0.00001 L/s |
| Day with a large burst, pressure-driven demands | 0.00023 m | 0.00079 L/s |

The fixtures are committed, so the tests need no EPANET. Independent checks cover what a shared mistake would hide: the Hazen-Williams formula by hand, junction balance, pump power from first principles, and water volume over the day.

## Valve sections

Closing a pipe in real life means closing the nearest working valves, which can be several streets away. `find_segments` joins every pipe to its end junctions unless a valve stands between them (union-find), and the resulting groups are the smallest areas that can be shut. Each one is then shut in the model at peak demand. Properties are counted as inside, cut off (no route left) or low pressure (a route, but below 10 m, the UK reference level).

## Finding a burst

1. **Signatures.** Simulate a burst of 12 sizes at each of the 1,357 junctions and record the pressure drop at every possible logger site.
2. **Noise.** Simulate 600 ordinary nights with each junction's demand varying by 35%, and take the full covariance of the logger readings. Neighbouring loggers move together, so treating them as independent would count the same evidence several times.
3. **Posterior.** For a set of readings, weigh every junction and every hole size, and report the smallest set of junctions holding 90% of the probability.

The first version weighed only the simulated hole sizes. Its "90%" areas held the true burst about 25% of the time, because real holes fall between the sizes on the list and the nearest wrong size at the right place often lost to a better-fitting size somewhere else. The likelihood is now averaged along the line between neighbouring sizes, which has a closed form for Gaussian noise, and a 2% signature error is allowed for. Coverage is now 90% to 96%. The old answer looked more precise; it was just wrong.

Loggers are placed greedily by information gain. This is good at telling bursts apart, but it does not guarantee that every district can raise an alarm: with 12 loggers by day, the greedy layout detects 84% of bursts against 94% for a random one, while locating them better. A utility would want both goals in the objective.

## Known limitations

- Steady states only. No water hammer, and no air entering drained pipes, so pressures on high ground above a large burst come out negative. Read those as "dry".
- Bursts sit at junctions, not part-way along a pipe.
- Constant-speed pumps with a one-point curve, Hazen-Williams friction, PRVs but no other control valves, litres per second only. Unsupported input is refused with a message rather than approximated.
- The locator is tested on bursts produced by the same model it uses. Real networks add wrong pipe roughness, unknown closed valves and faulty loggers, so real results would be worse.
- Thornby is invented. Its leakage (0.11 L/s per km) and demand per property are set to plausible UK levels, not calibrated to a place.

## Next steps

Calibrate roughness from logged pressures, add the district inflow meter as another reading in the locator, and place loggers for detection and location together.
