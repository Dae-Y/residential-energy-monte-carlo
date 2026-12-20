"""Run the invented example or reproduce the full study from external files."""

import argparse
from pathlib import Path

import pandas as pd

from .analysis import (
    compare_fixed, decision, median_reductions, paired_steps, pilot, scenario_summary,
    step_summary, study_table, threshold_sweep, validate_runs,
)
from .model import deterministic, simulate
from .profiles import demo_profiles, study_profiles

# Each setting specifies the number of homes and PV multiplier half-width (%).
SETTINGS = {
    "baseline": (100, 10),
    "N50": (50, 10),
    "N200": (200, 10),
    "PV0": (100, 0),
    "PV20": (100, 20),
}


def demo():
    print("Demo with invented profiles · 100 homes · 100 simulated days per season")
    runs = simulate(demo_profiles(), runs=100)
    table = scenario_summary(runs, homes=100)
    print(table[["season", "adoption_pct", "import_kwh_p50", "peak_import_kw_p50",
                 "export_kwh_p50"]].round(2).to_string(index=False))


def study(mdf: Path, aurin: Path, out: Path):
    from .figures import save_figures

    pools, factors = study_profiles(mdf, aurin)
    print(factors.to_string())
    out.mkdir(parents=True, exist_ok=True)
    factors.to_csv(out / "calibration.csv")
    fixed = deterministic(pools)
    scenarios, increments = [], []
    for name, (homes, width) in SETTINGS.items():
        runs = simulate(pools, runs=5000, homes=homes, width=width / 100)
        validate_runs(runs, runs=5000, homes=homes)
        steps = paired_steps(runs)
        directory = out / name
        directory.mkdir(exist_ok=True)
        runs.to_csv(directory / "runs.csv", index=False)
        steps.to_csv(directory / "paired.csv", index=False)
        print(f"{name}  {len(runs):,} scenarios, {len(steps):,} paired changes")

        setting = dict(setting=name, households=homes, pv_half_width_pct=width)
        summary = scenario_summary(runs, homes)
        changes = step_summary(steps)
        scenarios.append(summary.assign(**setting))
        increments.append(changes.assign(**setting))
        if name == "baseline":
            compare_fixed(fixed, runs).to_csv(out / "deterministic.csv", index=False)
            pilot(runs).to_csv(out / "pilot.csv", index=False)
            threshold_sweep(runs).to_csv(out / "thresholds.csv", index=False)
            decision(summary).to_csv(out / "decision.csv", index=False)
            table = study_table(summary, changes)
            table.to_csv(out / "study_summary.csv", index=False, float_format="%.13g")
            save_figures(table, out / "figures")
            print(median_reductions(table).round(4).to_string())

    pd.concat(scenarios).to_csv(out / "scenarios.csv", index=False)
    pd.concat(increments).to_csv(out / "steps.csv", index=False)


def main():
    parser = argparse.ArgumentParser(prog="python -m solar_study", description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("demo", help="Run a small example with invented profiles.")
    full = modes.add_parser("study", help="Run the baseline and four sensitivity settings.")
    full.add_argument("--mdf", required=True, type=Path, help="Prepared half-hour household CSV")
    full.add_argument("--aurin", required=True, type=Path, help="AURIN monthly potential CSV")
    full.add_argument("--out", required=True, type=Path, help="Local output directory")
    args = parser.parse_args()
    if args.mode == "demo":
        demo()
        return
    for option, path in [("--mdf", args.mdf), ("--aurin", args.aurin)]:
        if not path.is_file():
            parser.error(f"Cannot find {path}. Set {option} to an existing CSV. See data/README.md.")
    try:
        study(args.mdf, args.aurin, args.out)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
