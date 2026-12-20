# Monte Carlo Analysis of Residential Solar Power

When more homes install rooftop solar, how much less electricity does the community draw from the grid? What happens to its peak import?

In a simulation of 100 homes, increasing adoption from 20% to 80% cut median daily grid imports by **29.9% in summer**. Median peak imports fell by just **2.04%**.

![Across four adoption levels, median daily imports fall from 1,700 to 1,192 kWh in summer and 2,294 to 1,972 kWh in winter. Peak imports stay near 120 and 172 kW respectively.](figures/grid-imports.png)

Winter showed the same pattern. Daily imports fell by 14.0% and peak imports by 0.02%. Solar displaced grid electricity during daylight hours, but the busiest half-hour often came when panels were producing very little.

The [results notebook](notebooks/02_study_results.ipynb) follows the extra generation as more homes add panels. It uses [eight aggregate rows](data/study_summary.csv) from 5,000 simulated days per season. The model pairs NSW household demand and generation, then scales generation to illustrate Western Australian solar conditions.

## Run a small example

From the repository root, use Python 3.12 and a virtual environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install '.[notebooks]'
python -m solar_study demo
python -m unittest discover -s tests -v
```

The demo uses invented profiles. The [paired example](notebooks/01_paired_example.ipynb) works through one day. Both notebooks and the [figure code](src/solar_study/figures.py) run without household records.

```bash
jupyter nbconvert --to notebook --execute notebooks/*.ipynb --output-dir outputs
python -m solar_study.figures
```

## Reproduce the full study

The simulation requires the supplied 45-household file and an AURIN extract. The public Ausgrid download alone cannot reproduce the prepared sample. Set `MDF`, `AURIN` and `OUT` to the [local paths](data/README.md).

```bash
python -m solar_study study --mdf "$MDF" --aurin "$AURIN" --out "$OUT"
```

See the [methods and numerical results](docs/methods.md) and [data sources](docs/references.md).
