# How the simulation works

## A day at the community boundary

Each run compares the same 100 homes at four levels of rooftop photovoltaic (PV) adoption. The [simulation](../src/solar_study/model.py) adds up demand and generation across homes **before** matching them. Surplus from one roof can meet a neighbour’s load in the same interval. This [aggregation](references.md#aggregation-and-uncertainty) measures local use across the community.

For half-hour demand $D_t$ and generation $G_t$ in kWh, imports $I_t$, exports $E_t$ and local use $L_t$ are

$$
I_t = \max(D_t-G_t,0), \qquad
E_t = \max(G_t-D_t,0), \qquad
L_t = \min(D_t,G_t).
$$

Sum each flow over 48 intervals for daily energy. Overall utilisation is $100L/G$ when daily generation is positive. Peak import is $\max_t(I_t / 0.5\,\mathrm{h})$ in kW. The same conversion applies to peak export and demand.

## Building the seasonal pools

The [input files](../data/README.md) provide NSW meter readings and modelled solar potential for Kalgoorlie–Boulder. The [preparation code](../src/solar_study/profiles.py) adds controlled load to general consumption. For 27 homes with no controlled-load readings, the model assumes zero controlled load. The 2,832 missing readings in a partial series stay missing.

Each paired day needs 48 distinct interval ends and complete demand and generation. The 23:59:59 marker closes the final half-hour. Sorting by household, date and interval gives 49,216 paired days, including 12,167 in summer and 12,375 in winter.

For each NSW household, divide mean daily gross generation in a season by its mean over all seasons. This uses 49,275 days with complete generation, including days with missing demand. For each of the 15,858 [WA footprints](references.md#solar-potential), divide mean monthly potential in the season by the mean of all twelve months.

The NSW profiles already contain seasonality. To adjust for the difference, divide the WA median ratio by the NSW median ratio and round only the result to four decimals.

| Season | NSW | WA | Generation multiplier |
| --- | ---: | ---: | ---: |
| Summer (Dec–Feb) | 1.176285 | 1.376074 | 1.1698 |
| Winter (Jun–Aug) | 0.773350 | 0.582888 | 0.7537 |

## Keeping comparisons paired

For each season, runs 1 to 5,000 use `np.random.default_rng(np.random.SeedSequence([2026, run_id, season_code]))`. The season code is 0 for summer and 1 for winter. Draw in this order.

1. Sample 100 household-days uniformly with replacement, keeping each demand profile with its generation.
2. Permute the 100 positions once. The first 20, 40, 60 and 80 positions form nested adopter groups.
3. Draw one independent $M_i \sim U(0.90,1.10)$ per home. Multiply its generation by $M_i$ and the seasonal correction for all 48 intervals. Only adopters generate.

All three draws stay fixed across adoption levels. Evaluating four adoption levels on each of 10,000 simulated days gives 40,000 results. The separate fixed comparison starts each season with seed 42, draws 40 adopters first and permutes the remainder. It sets every $M_i=1$ and includes a 0% reference. At 40% in summer it gives 1,450.54 kWh imported and 3.58 kWh exported.

## Daily energy and peaks

The table gives the medians in the [import figure](../figures/grid-imports.png). Parentheses show the 5th and 95th percentiles across simulated days. Percentage reductions use the unrounded medians, $100(m_{20}-m_{80})/m_{20}$.

| Season | Adoption | Daily imports (kWh/day) | Peak import (kW) |
| --- | ---: | ---: | ---: |
| Summer | 20% | 1,700.29 (1,482.11–1,941.57) | 121.12 (105.94–140.93) |
| Summer | 40% | 1,434.36 (1,225.99–1,686.24) | 119.74 (104.60–138.89) |
| Summer | 60% | 1,265.07 (1,113.57–1,458.02) | 119.09 (104.00–138.12) |
| Summer | 80% | 1,191.87 (1,055.61–1,356.18) | 118.65 (103.62–137.75) |
| Winter | 20% | 2,294.49 (2,088.53–2,506.07) | 172.18 (151.73–195.34) |
| Winter | 40% | 2,187.04 (1,981.81–2,397.51) | 172.16 (151.67–195.34) |
| Winter | 60% | 2,078.10 (1,874.28–2,291.37) | 172.14 (151.66–195.34) |
| Winter | 80% | 1,972.46 (1,775.18–2,180.85) | 172.14 (151.64–195.34) |

Solar reduces the sum over daylight hours. An evening peak can persist even when the community exports at noon.

## Where the extra generation goes

Within each run and adjacent pair of adoption levels, calculate extra generation $\Delta G=G_{\mathrm{high}}-G_{\mathrm{low}}$, imports saved $\Delta I=I_{\mathrm{low}}-I_{\mathrm{high}}$ and extra exports $\Delta E=E_{\mathrm{high}}-E_{\mathrm{low}}$. Because demand stays fixed, the extra generation splits between saved imports and extra exports.

$$
\Delta G=\Delta I+\Delta E, \qquad
\eta_{\mathrm{inc}}=100\frac{\Delta I}{\Delta G}.
$$

Compute the ratio before taking percentiles. The [analysis](../src/solar_study/analysis.py) treats increments of $10^{-7}$ kWh or less as zero and excludes undefined ratios. Separate medians need not add up.

![Median extra generation used locally for the three successive adoption steps was 100%, 62.96% and 26.55% in summer, and 100%, 100% and 99.94% in winter. Bars show P5–P95.](../figures/incremental-use.png)

At 80% adoption, the community used a median 72.39% of all summer generation locally. For the last 20 installations, that share was 26.55%. They saved a median 70.66 kWh of imports per day.

## Export probability

Any export means $E>0$ over the day. At 80% adoption, 50.58% of winter days exported something, yet none exceeded 50 kW. For $k$ peak exports **strictly above** 50 kW in $n$ days, use $\hat p=k/n$ and the [95% Wilson interval](references.md#aggregation-and-uncertainty) with $z=1.96$.

$$
\frac{\hat p+z^2/(2n)\ \pm\ z\sqrt{\hat p(1-\hat p)/n+z^2/(4n^2)}}{1+z^2/n}
$$

In summer the count rose from 445 of 5,000 at 60% adoption (8.90%, interval 8.14–9.72%) to 4,256 at 80% (85.12%, interval 84.11–86.08%). These intervals quantify uncertainty from running a finite number of simulations. They assume the model and its inputs are fixed.

An illustrative rule selects the lowest mean import among levels with $\hat p\leq 0.10$. It selects 60% in summer and 80% in winter. Using the median gives the same choices. The threshold and cut-off are assumptions, with no physical network limit implied.

## Stability and scope

The summer 80% pilot used the first 100, 250, 500, 1,000, 2,000 and 5,000 runs. From 2,000 to 5,000 the absolute relative changes were 0.28% for median imports, 0.45% for P95 exports and 0.89% for P95 peak export. The 1% criterion was a practical check on these three summaries.

Four alternatives each used 5,000 runs per season. At ±10% performance variation, increasing community size from 50 to 200 lowered P95 summer export per home at 80% adoption from 5.298 to 4.063 kWh/day. Run numbers do not pair communities across sizes. With 100 homes, changing the multiplier range from ±0% to ±20% moved the same statistic from 4.589 to 4.601 kWh/day.

Resampling 45 donor homes limits the variety of household behaviour. Independent draws can mix dates, losing the effects of shared weather. The WA scaling changes generation magnitude only. Demand, generation shape and timing remain empirical NSW observations. Half-hour averages hide shorter peaks. The model omits storage, demand response, losses and electrical network constraints. Its seasonal comparisons cannot establish hosting capacity or an optimal adoption rate.

![Rooftop solar panels at sunset with a city skyline in the distance.](../figures/rooftop-sunset.jpg)

*AI-generated illustration. The image does not show the study site.*
