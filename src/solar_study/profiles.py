"""Prepare paired household-day profiles and estimate seasonal PV corrections."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

SEASONS = {"summer": [12, 1, 2], "winter": [6, 7, 8]}
MONTHS = (
    "january february march april may june july august september october november december"
).split()


@dataclass(frozen=True)
class Profiles:
    """One season of matched kWh arrays, each with one row per day and 48 columns."""

    demand: np.ndarray
    generation: np.ndarray
    adjustment: float = 1.0


def household_days(mdf: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Return sorted paired intervals and a separate series of daily GG totals."""
    time = pd.to_datetime(mdf["timestamp"])
    if time.isna().any() or mdf["Customer"].isna().any():
        raise ValueError("Each reading needs a customer and a timestamp.")
    date = time.dt.normalize()
    elapsed = time - date
    # Interval ends are 00:30, 01:00, ..., 23:30, 23:59:59 on the same date.
    elapsed = elapsed.mask(elapsed == pd.Timedelta("23:59:59"), pd.Timedelta(days=1))
    half_hour = pd.Timedelta(minutes=30)
    if (elapsed < half_hour).any() or (elapsed % half_hour != pd.Timedelta(0)).any():
        raise ValueError("Expected half-hour ends from 00:30 through 23:59:59.")

    energy = mdf[["GC", "CL", "GG"]].astype(float)
    if (energy < 0).any().any() or np.isinf(energy).any().any():
        raise ValueError("Meter readings must be finite, non-negative or missing.")
    no_cl = energy["CL"].groupby(mdf["Customer"]).transform("count").eq(0)
    rows = pd.DataFrame({
        "customer": mdf["Customer"],
        "date": date,
        "interval": elapsed // half_hour,
        "demand": energy["GC"] + energy["CL"].mask(no_cl, 0),
        "generation": energy["GG"],
    })
    key = ["customer", "date", "interval"]
    if rows.duplicated(key).any():
        raise ValueError("Duplicate household interval in MDF.")
    rows = rows.sort_values(key)
    days = rows.groupby(["customer", "date"], sort=False)
    # A missing demand reading still leaves a usable day for PV calibration.
    daily_gg = days["generation"].sum(min_count=48).dropna()
    complete = days[["demand", "generation"]].transform("count").eq(48).all(axis=1)
    return rows.loc[complete], daily_gg


def seasonal_factors(daily_gg: pd.Series, aurin: Path) -> pd.DataFrame:
    """Normalise within each household or footprint before taking medians."""
    columns = [f"spvpfda_{month}" for month in MONTHS]
    potential = pd.read_csv(aurin, usecols=columns, dtype=float)[columns]
    potential.columns = range(1, 13)
    if not np.isfinite(potential).all().all() or (potential < 0).any().any():
        raise ValueError("Expected twelve non-negative monthly potentials per footprint.")
    annual = potential.mean(axis=1)
    annual = annual.where(annual > 0)

    months = daily_gg.index.get_level_values("date").month
    means = pd.DataFrame({"annual": daily_gg.groupby("customer").mean()})
    for season, numbers in SEASONS.items():
        means[season] = daily_gg[months.isin(numbers)].groupby("customer").mean()
    means = means.dropna()
    means = means[means.annual > 0]

    factors = pd.DataFrame(index=pd.Index(SEASONS, name="season"))
    factors["nsw"] = [(means[s] / means.annual).median() for s in SEASONS]
    factors["wa"] = [
        (potential[numbers].mean(axis=1) / annual).median() for numbers in SEASONS.values()
    ]
    if factors.isna().any().any() or (factors <= 0).any().any():
        raise ValueError("Both seasons need positive NSW generation and WA potential factors.")
    factors["adjustment"] = (factors.wa / factors.nsw).round(4)
    return factors


def study_profiles(mdf: Path, aurin: Path) -> tuple[dict[str, Profiles], pd.DataFrame]:
    """Read only the fields needed for the study. Keep donor identifiers in memory."""
    raw = pd.read_csv(mdf, usecols=["Customer", "timestamp", "GC", "CL", "GG"])
    rows, daily_gg = household_days(raw)
    factors = seasonal_factors(daily_gg, aurin)
    print(f"{len(raw):,} readings, {raw.Customer.nunique()} households, "
          f"{len(daily_gg):,} generation days, {len(rows) // 48:,} paired days")
    pools = {}
    for season, months in SEASONS.items():
        subset = rows[rows.date.dt.month.isin(months)]
        if subset.empty:
            raise ValueError(f"No complete paired days for {season}.")
        pools[season] = Profiles(
            subset.demand.to_numpy().reshape(-1, 48),
            subset.generation.to_numpy().reshape(-1, 48),
            factors.loc[season, "adjustment"],
        )
    factors["paired_days"] = [len(pool.demand) for pool in pools.values()]
    return pools, factors


def demo_profiles() -> dict[str, Profiles]:
    """Invent two small pools with morning and evening loads and a midday PV peak."""
    rng = np.random.default_rng(17)
    hour = (np.arange(48) + 0.5) / 2
    morning = np.exp(-0.5 * ((hour - 7.5) / 1.3) ** 2)
    evening = np.exp(-0.5 * ((hour - 19) / 1.8) ** 2)
    pools = {}
    for season, daylight, load in [("summer", 13, 1.0), ("winter", 10, 1.25)]:
        demand = load * (0.23 + 0.38 * morning + 0.62 * evening)
        sun = np.maximum(np.cos(np.pi * (hour - 12) / daylight), 0)
        pools[season] = Profiles(
            demand * rng.uniform(0.6, 1.4, (32, 1)),
            sun * rng.uniform(0.4, 1.1, (32, 1)),
        )
    return pools
