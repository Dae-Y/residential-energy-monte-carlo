"""Sample a community once and compare nested rooftop PV allocations."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .profiles import Profiles

LEVELS = (20, 40, 60, 80)
SEASON_CODE = {"summer": 0, "winter": 1}


@dataclass(frozen=True)
class Community:
    """Total demand, potential generation by home and the order of adoption."""

    demand: np.ndarray
    potential: np.ndarray
    order: np.ndarray

    def adopters(self, adoption_pct: int) -> np.ndarray:
        if not 0 <= adoption_pct <= 100:
            raise ValueError("Adoption must be between 0 and 100 per cent.")
        return self.order[:round(len(self.order) * adoption_pct / 100)]

    def generation(self, adoption_pct: int) -> np.ndarray:
        mask = np.zeros(len(self.order), dtype=bool)
        mask[self.adopters(adoption_pct)] = True
        return (self.potential * mask[:, None]).sum(axis=0)


def draw_day(pool: Profiles, season: str, run: int, homes=100, width=0.10) -> Community:
    """Draw days, then adoption order, then a single daily multiplier per home."""
    if homes <= 0 or not 0 <= width < 1:
        raise ValueError("Use a positive community size and a half-width in [0, 1).")
    rng = np.random.default_rng(np.random.SeedSequence([2026, run, SEASON_CODE[season]]))
    days = rng.choice(len(pool.demand), size=homes, replace=True)
    order = rng.permutation(homes)
    multipliers = rng.uniform(1 - width, 1 + width, size=homes)
    return Community(
        pool.demand[days].sum(axis=0),
        pool.generation[days] * pool.adjustment * multipliers[:, None],
        order,
    )


def fixed_day(pool: Profiles) -> Community:
    """Reproduce the seed-42 comparison, including the original 40-home draw."""
    rng = np.random.default_rng(42)
    days = rng.choice(len(pool.demand), size=100, replace=True)
    first = rng.choice(np.arange(100), size=40, replace=False)
    rest = np.setdiff1d(np.arange(100), first)
    return Community(
        pool.demand[days].sum(axis=0),
        pool.generation[days] * pool.adjustment,
        np.concatenate([first, rng.permutation(rest)]),
    )


def metrics(demand: np.ndarray, generation: np.ndarray) -> dict:
    """Calculate daily energy and half-hour average power at the community boundary."""
    net = demand - generation
    imports = np.maximum(net, 0)
    exports = np.maximum(-net, 0)
    local = np.minimum(demand, generation).sum()
    total = generation.sum()
    return {
        "demand_kwh": demand.sum(),
        "generation_kwh": total,
        "import_kwh": imports.sum(),
        "export_kwh": exports.sum(),
        "local_kwh": local,
        "utilisation_pct": 100 * local / total if total > 0 else np.nan,
        "peak_demand_kw": demand.max() / 0.5,
        "peak_import_kw": imports.max() / 0.5,
        "peak_export_kw": exports.max() / 0.5,
        "min_net_kw": net.min() / 0.5,
    }


def scenarios(day: Community, levels=LEVELS):
    for pct in levels:
        yield {
            "adoption_pct": pct,
            "adopters": len(day.adopters(pct)),
            **metrics(day.demand, day.generation(pct)),
        }


def deterministic(pools: dict[str, Profiles]) -> pd.DataFrame:
    return pd.DataFrame(
        {"season": season, **row}
        for season, pool in pools.items()
        for row in scenarios(fixed_day(pool), (0, *LEVELS))
    )


def simulate(pools: dict[str, Profiles], runs: int, homes=100, width=0.10) -> pd.DataFrame:
    """Return one row per season, replicate and adoption level."""
    if runs < 1:
        raise ValueError("At least one replicate is required.")
    rows = []
    for season, pool in pools.items():
        for run in range(1, runs + 1):
            day = draw_day(pool, season, run, homes, width)
            for row in scenarios(day):
                rows.append({"season": season, "run": run, **row})
    return pd.DataFrame(rows)
