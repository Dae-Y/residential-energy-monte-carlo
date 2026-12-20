"""Summaries for individual scenarios and paired changes between them."""

from itertools import pairwise

import numpy as np
import pandas as pd

from .model import LEVELS, SEASON_CODE

SCENARIO = ["season", "adoption_pct"]
TOL = 1e-7


def validate_runs(frame: pd.DataFrame, runs: int, homes: int) -> None:
    """Check the full experiment grid and the two daily energy balances."""
    keys = ["season", "run", "adoption_pct"]
    expected = pd.MultiIndex.from_product([sorted(SEASON_CODE), range(1, runs + 1), LEVELS])
    actual = pd.MultiIndex.from_frame(frame[keys])
    if not actual.is_unique or not actual.sort_values().equals(expected):
        raise ValueError("Expected one result per season, run and adoption level.")
    if not frame.adopters.eq((homes * frame.adoption_pct / 100).round()).all():
        raise ValueError("Incorrect number of adopters.")
    for total, flow in [("demand_kwh", "import_kwh"), ("generation_kwh", "export_kwh")]:
        if not np.allclose(frame[total], frame[flow] + frame.local_kwh, atol=TOL, rtol=1e-9):
            raise ValueError(f"Energy balance failed for {total}.")


def paired_steps(runs: pd.DataFrame) -> pd.DataFrame:
    """Compare adjacent adoption levels inside the same season and replicate."""
    wide = runs.pivot(
        index=["season", "run"], columns="adoption_pct",
        values=["demand_kwh", "generation_kwh", "import_kwh", "export_kwh"],
    )
    if tuple(wide.demand_kwh.columns) != LEVELS or wide.isna().any().any():
        raise ValueError("Pairing needs all four adoption levels for every run.")
    if (wide.demand_kwh.max(axis=1) - wide.demand_kwh.min(axis=1) > TOL).any():
        raise ValueError("Demand changed within a replicate.")

    parts = []
    for low, high in pairwise(LEVELS):
        added = wide.generation_kwh[high] - wide.generation_kwh[low]
        saved = wide.import_kwh[low] - wide.import_kwh[high]
        exported = wide.export_kwh[high] - wide.export_kwh[low]
        if not np.allclose(added, saved + exported, atol=TOL, rtol=1e-9):
            raise ValueError("Additional generation must equal imports saved plus extra exports.")
        if (saved < -TOL).any() or (exported < -TOL).any():
            raise ValueError("Nested PV additions cannot increase imports or reduce exports.")
        parts.append(pd.DataFrame({
            "from_pct": low,
            "to_pct": high,
            "added_pv_kwh": added,
            "import_saved_kwh": saved,
            "added_export_kwh": exported,
            "incremental_pct": 100 * saved / added.where(added > TOL),
        }))
    return pd.concat(parts).reset_index()


def wilson(k, n):
    """95% Wilson bounds for k events in n replicates, as proportions."""
    if np.any(n <= 0) or np.any(k < 0) or np.any(k > n):
        raise ValueError("Wilson bounds require n > 0 and 0 <= k <= n.")
    z = 1.96
    p = k / n
    centre = p + z**2 / (2 * n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    scale = 1 + z**2 / n
    return np.maximum(0, (centre - half) / scale), np.minimum(1, (centre + half) / scale)


def _distributions(frame, keys, metrics):
    groups = frame.groupby(keys)
    values = groups[metrics]
    stats = pd.concat({
        "mean": values.mean(), "sd": values.std(),
        "p05": values.quantile(0.05), "p50": values.median(), "p95": values.quantile(0.95),
    }, axis=1)
    stats.columns = [f"{metric}_{stat}" for stat, metric in stats.columns]
    stats.insert(0, "replicates", groups.size())
    return stats


def scenario_summary(runs: pd.DataFrame, homes: int) -> pd.DataFrame:
    values = runs.assign(
        import_per_home_kwh=runs.import_kwh / homes,
        export_per_home_kwh=runs.export_kwh / homes,
    )
    metrics = [c for c in values if c.endswith(("_kwh", "_kw"))] + ["utilisation_pct"]
    table = _distributions(values, SCENARIO, metrics)
    events = runs.assign(any_export=runs.export_kwh > 0, above_50=runs.peak_export_kw > 50)
    counts = events.groupby(SCENARIO)[["any_export", "above_50"]].sum()
    table["any_export_count"] = counts.any_export
    table["above_50_count"] = counts.above_50
    table["any_export_pct"] = 100 * counts.any_export / table.replicates
    table["above_50_pct"] = 100 * counts.above_50 / table.replicates
    lower, upper = wilson(counts.above_50, table.replicates)
    table["wilson_low_pct"] = 100 * lower
    table["wilson_high_pct"] = 100 * upper
    return table.reset_index()


def step_summary(steps: pd.DataFrame) -> pd.DataFrame:
    keys = ["season", "from_pct", "to_pct"]
    metrics = ["added_pv_kwh", "import_saved_kwh", "added_export_kwh", "incremental_pct"]
    table = _distributions(steps, keys, metrics)
    table["defined_ratios"] = steps.groupby(keys).incremental_pct.count()
    return table.reset_index()


def study_table(scenarios: pd.DataFrame, steps: pd.DataFrame) -> pd.DataFrame:
    """Select the baseline aggregates used by both figures and the results notebook."""
    columns = [
        *SCENARIO, "replicates", "import_kwh_mean",
        "import_kwh_p05", "import_kwh_p50", "import_kwh_p95",
        "peak_import_kw_p05", "peak_import_kw_p50", "peak_import_kw_p95",
        "export_kwh_p50", "utilisation_pct_p50", "any_export_count", "above_50_count",
        "above_50_pct", "wilson_low_pct", "wilson_high_pct",
    ]
    increments = steps.rename(columns={"to_pct": "adoption_pct"})[[
        *SCENARIO, "from_pct", "import_saved_kwh_p50",
        "incremental_pct_p05", "incremental_pct_p50", "incremental_pct_p95",
    ]]
    return scenarios[columns].merge(increments, how="left", on=SCENARIO, validate="one_to_one")


def median_reductions(table: pd.DataFrame) -> pd.DataFrame:
    """Percentage reduction between scenario medians, before endpoint rounding."""
    metrics = ["import_kwh_p50", "peak_import_kw_p50"]
    indexed = table.set_index(SCENARIO)[metrics]
    start = indexed.xs(20, level="adoption_pct")
    end = indexed.xs(80, level="adoption_pct")
    reductions = 100 * (start - end) / start.where(start > 0)
    reductions.columns = ["daily_reduction_pct", "peak_reduction_pct"]
    return reductions


def decision(table: pd.DataFrame) -> pd.DataFrame:
    """Illustrative rule using the point estimate of the exceedance probability."""
    eligible = table[table.above_50_pct <= 10]
    best = eligible.groupby("season").import_kwh_mean.idxmin()
    return eligible.loc[best, [*SCENARIO, "import_kwh_mean", "above_50_pct"]]


def pilot(runs: pd.DataFrame) -> pd.DataFrame:
    """Use successively longer prefixes of the summer 80% stream."""
    summer = runs[(runs.season == "summer") & (runs.adoption_pct == 80)]
    rows = []
    for n in (100, 250, 500, 1000, 2000, 5000):
        sample = summer[summer.run <= n]
        if len(sample) != n:
            raise ValueError("The pilot needs 5,000 summer runs numbered from 1.")
        rows.append({
            "runs": n,
            "import_kwh_p50": sample.import_kwh.median(),
            "export_kwh_p95": sample.export_kwh.quantile(0.95),
            "peak_export_kw_p95": sample.peak_export_kw.quantile(0.95),
        })
    estimates = pd.DataFrame(rows).set_index("runs")
    changes = estimates.pct_change().abs().mul(100).add_suffix("_change_pct")
    return estimates.join(changes).reset_index()


def compare_fixed(fixed: pd.DataFrame, runs: pd.DataFrame) -> pd.DataFrame:
    """Locate each fixed daily energy in its simulated distribution."""
    columns = ["import_kwh", "export_kwh"]
    matched = runs.merge(fixed, on=SCENARIO, suffixes=("", "_fixed"), validate="many_to_one")
    for col in columns:
        matched[f"{col}_cdf_pct"] = 100 * (matched[col] <= matched[f"{col}_fixed"])
    cdf = matched.groupby(SCENARIO)[[f"{c}_cdf_pct" for c in columns]].mean()
    return fixed.join(cdf, on=SCENARIO)


def threshold_sweep(runs: pd.DataFrame) -> pd.DataFrame:
    """Estimate the baseline probability of peak export above each threshold."""
    curves = []
    for kw in range(0, 121, 10):
        events = runs.assign(exceeds=runs.peak_export_kw > kw)
        pct = 100 * events.groupby(SCENARIO).exceeds.mean()
        curves.append(pct.rename("exceedance_pct").reset_index().assign(threshold_kw=kw))
    return pd.concat(curves, ignore_index=True)
