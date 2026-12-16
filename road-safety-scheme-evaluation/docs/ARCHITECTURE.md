# Architecture and method

```mermaid
flowchart TB
    subgraph Input
        generate --> raw[(data/raw)]
    end
    raw --> clean --> panel[One row per site and year]
    panel --> model
    model --> evaluate
    panel --> evaluate
    evaluate --> economics
    model --> screening
    panel --> severity
    economics & severity & screening & evaluate --> report
    generate -. truth, for marking only .-> simulate
    model --> simulate
```

The analysis is a set of functions from one table to the next. Only `report.py`, `generate.py` and `cli.py` write files. The generator saves the true effects in their own file, which nothing in the analysis opens.

## The model

Collisions at site *i* in year *t* are Poisson with mean `mu[i,t] * u[i]`.

* `mu` depends on traffic on the main and side roads, layout, setting, speed limit and year.
* `u` is everything the survey doesn't hold. It follows a gamma distribution with mean 1 and variance alpha.

`u` is shared by all of a site's years, so it can be integrated out, leaving a likelihood with 18 parameters. It is maximised with L-BFGS and an analytic gradient in under a tenth of a second. Given a site's record, the expected `u` is

```text
(collisions seen + 1/alpha) / (collisions predicted + 1/alpha)
```

This is the empirical Bayes weighting of Hauer (1997): a short record counts for little, a long one for more. Multiplying by what the model predicts for the later years gives the collisions to expect had nothing been built.

## Key decisions

### Treated sites stay in the fit, for their early years
The usual advice is to fit the model to sites that were never treated. Here the worst sites were treated, so what is left looks too safe, and the method under-states the effect by about 3 points (see the validation table). Keeping the early years of treated sites fixes it. That is sound because which years are missing depends only on collisions the model has already seen, which statisticians call missing at random. It would not be sound if officers had picked sites using something important that is not in the data.

### The year of the works is left out
Roadworks change speeds and traffic. The year a scheme was built counts as neither before nor after.

### Intervals
The interval for each ratio combines the Poisson noise in the later count with the spread of the sites' hidden risks, on a log scale. It treats the model's coefficients as known. They are not quite, mostly the year levels, which every site shares. That is the likely reason the intervals hold the truth 92.5% of the time and not 95%, though I have not tested it. A bootstrap over sites would allow for it, at a few hundred times the cost.

### Severity is handled separately
The step in recording is measured at untreated sites and applied to old years. I did not put killed-or-serious collisions through the full model, because there are too few per site for five scheme types. The report says the adjusted figure still includes regression to the mean.

### Matching by coordinates
Each collision joins the nearest site within 60 m, using a k-d tree. GPS scatter is about 13 m, so a wider net would mostly add collisions from other roads. About 0.8% of collisions have no coordinates and are dropped, which lowers every count a little but not the ratios.

## Rejected

* **Difference in differences against similar sites.** Matching on the bad record brings the same problem back on the control side, and the county has few untreated sites as bad as the treated ones.
* **A full Bayesian model.** It would give better intervals, but this one has a closed form, runs 200 counties in 20 seconds and can be explained on one page.
* **statsmodels.** Its negative binomial treats each site-year as independent. The shared risk per site is the whole point here.

## Known limitations

* Synthetic data made by a process close to the model. Real sites change over time, so the hidden risk would drift, and real effects differ between sites.
* Nothing on drivers moving to other roads, or on whether the effect fades.
* One scheme per site. Two at once could not be told apart.
* Values per collision are rounded assumptions and leave out journey time, which could matter for signals.
* The overall "true effect" used for marking weights each type by the collisions expected there.

## Next steps

* Bootstrap the intervals for the published figures.
* Let the hidden risk change slowly over the years.
* Run it on the real STATS19 open data, with a council's own list of schemes.
