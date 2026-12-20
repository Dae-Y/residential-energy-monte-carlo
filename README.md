# Monte Carlo Analysis of Residential Solar Power

<img align="right" width="34%" src="figures/rooftop-sunset.jpg" alt="AI-generated illustration of rooftop solar panels at sunset">

In a simulated neighbourhood of 100 homes, increasing rooftop solar adoption from 20% to 80% cut median daily grid imports by **29.9% in summer**. Median peak imports fell by just **2.04%**.

In winter, daily imports fell by **14.0%** and peak imports by **0.02%**. The neighbourhood often drew the most power from the grid when the panels were producing very little.

[Results notebook](notebooks/02_study_results.ipynb) · [Methods](docs/methods.md) · [Data sources](docs/references.md)

![Median daily grid imports fall as solar adoption rises from 20% to 80%. Peak imports stay close to 120 kW in summer and 172 kW in winter.](figures/grid-imports.png)

## How the simulation works

I modelled a synthetic Western Australian community using half-hourly electricity demand and solar generation from 45 homes in New South Wales. I scaled solar output using seasonal estimates for Kalgoorlie–Boulder from AURIN.

I used NumPy to simulate **5,000 days per season**. For each day, I compared 20%, 40%, 60% and 80% adoption. At each step, 20 more homes installed panels while the existing installations, household demand and solar conditions stayed the same.

When adoption rose from 60% to 80%, the median share of [extra solar generation](figures/incremental-use.png) used locally was **26.55% in summer** and **99.94% in winter**. The community exported the rest to the grid.

## Run the demo

The demo and [paired example](notebooks/01_paired_example.ipynb) use synthetic profiles. Run these commands from the repository root with Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install '.[notebooks]'
python -m solar_study demo
python -m unittest discover -s tests -v
```

The results notebook and [figure code](src/solar_study/figures.py) use the [summary data](data/study_summary.csv) included here. You can run both notebooks and regenerate the figures without the household records.

```bash
jupyter nbconvert --to notebook --execute notebooks/*.ipynb --output-dir outputs
python -m solar_study.figures
```

## Reproduce the full study

The full simulation requires the prepared 45-household dataset and an AURIN extract. The public Ausgrid files alone cannot reproduce the sample. See the [input guide](data/README.md) to set `MDF`, `AURIN` and `OUT`.

```bash
python -m solar_study study --mdf "$MDF" --aurin "$AURIN" --out "$OUT"
```
