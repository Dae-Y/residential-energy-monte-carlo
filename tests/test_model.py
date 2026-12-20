import unittest

import numpy as np
import pandas as pd

from solar_study.analysis import (
    decision, median_reductions, paired_steps, scenario_summary, validate_runs, wilson,
)
from solar_study.model import LEVELS, deterministic, draw_day, metrics, simulate
from solar_study.profiles import Profiles, demo_profiles


class CommunityTests(unittest.TestCase):
    def test_energy_and_peak_units(self):
        # Imports [1, 0, 3] and exports [0, 2, 0] in half-hour kWh.
        result = metrics(np.array([2, 1, 3]), np.array([1, 3, 0]))
        self.assertEqual(result["local_kwh"], 2)
        self.assertEqual(result["import_kwh"], 4)
        self.assertEqual(result["export_kwh"], 2)
        self.assertEqual(result["utilisation_pct"], 50)
        self.assertEqual(result["peak_import_kw"], 6)
        self.assertEqual(result["peak_export_kw"], 4)
        self.assertEqual(result["min_net_kw"], -4)

    def test_match_energy_across_homes_first(self):
        pool = Profiles(np.ones((1, 48)), np.ones((1, 48)), adjustment=2)
        day = draw_day(pool, "summer", 1, homes=2, width=0)
        result = metrics(day.demand, day.generation(50))
        self.assertEqual(result["local_kwh"], 96)
        self.assertEqual(result["import_kwh"] + result["export_kwh"], 0)

    def test_no_solar_reference(self):
        fixed = deterministic(demo_profiles())
        off = fixed[fixed.adoption_pct == 0]
        self.assertEqual(len(off), 2)
        np.testing.assert_array_equal(off.import_kwh, off.demand_kwh)
        self.assertTrue(off.utilisation_pct.isna().all())
        self.assertTrue((off.export_kwh == 0).all())

    def test_seed_order_and_nesting(self):
        pool = demo_profiles()["summer"]
        first = draw_day(pool, "summer", 1, homes=10)
        again = draw_day(pool, "summer", 1, homes=10)
        np.testing.assert_array_equal(first.potential, again.potential)
        np.testing.assert_array_equal(first.order, [5, 9, 8, 0, 1, 3, 7, 2, 4, 6])
        previous = set()
        for level in LEVELS:
            current = set(first.adopters(level))
            self.assertLess(previous, current)
            self.assertEqual(len(current), level // 10)
            expected = first.potential[sorted(current)].sum(axis=0)
            np.testing.assert_allclose(first.generation(level), expected)
            previous = current

    def test_demand_and_pv_drawn_together(self):
        donor = np.arange(1, 6)[:, None] * np.ones((5, 48))
        day = draw_day(Profiles(donor, donor * 3, 0.5), "winter", 2, homes=20, width=0)
        np.testing.assert_allclose(day.generation(100), day.demand * 1.5)

    def test_one_multiplier_per_home_for_the_whole_day(self):
        curve = np.linspace(0.1, 1, 48)[None, :]
        day = draw_day(Profiles(curve, curve), "summer", 1, homes=10)
        factors = day.potential / curve
        self.assertTrue(np.all((0.9 <= factors) & (factors <= 1.1)))
        self.assertEqual(len(np.unique(factors[:, 0])), 10)
        np.testing.assert_allclose(np.ptp(factors, axis=1), 0, atol=1e-12)


class AnalysisTests(unittest.TestCase):
    def test_pair_by_keys_and_reject_missing_or_duplicate_rows(self):
        runs = simulate(demo_profiles(), runs=3)
        shuffled = runs.sample(frac=1, random_state=5)
        validate_runs(shuffled, 3, 100)
        steps = paired_steps(shuffled)
        self.assertEqual(len(steps), 18)
        winter = runs[(runs.season == "winter") & (runs.run == 2)].set_index("adoption_pct")
        saved = winter.at[40, "import_kwh"] - winter.at[60, "import_kwh"]
        step = steps.set_index(["season", "run", "from_pct"]).loc[("winter", 2, 40)]
        self.assertAlmostEqual(step.import_saved_kwh, saved)
        self.assertAlmostEqual(step.incremental_pct, 100 * saved / step.added_pv_kwh)
        for bad in [runs.iloc[1:], pd.concat([runs, runs.iloc[:1]])]:
            with self.assertRaises(ValueError):
                validate_runs(bad, 3, 100)
            with self.assertRaises(ValueError):
                paired_steps(bad)

    def test_zero_extra_generation(self):
        pool = Profiles(np.ones((1, 48)), np.zeros((1, 48)))
        runs = simulate({"summer": pool}, runs=2)
        self.assertTrue(paired_steps(runs).incremental_pct.isna().all())

    def test_strict_exceedance_and_wilson_limits(self):
        runs = pd.DataFrame({
            "season": "summer", "adoption_pct": 80, "import_kwh": 10,
            "export_kwh": [0, 25, 28], "peak_export_kw": [0, 50, 50.1],
            "utilisation_pct": 50,
        })
        row = scenario_summary(runs, 100).iloc[0]
        self.assertEqual(row.any_export_count, 2)
        self.assertEqual(row.above_50_count, 1)
        np.testing.assert_allclose(wilson(0, 10), [0, 0.27754], atol=1e-5)
        np.testing.assert_allclose(wilson(5, 10), [0.23659, 0.76341], atol=1e-5)
        with self.assertRaises(ValueError):
            wilson(0, 0)

    def test_decision_uses_mean_and_includes_ten_per_cent(self):
        table = pd.DataFrame({
            "season": "winter", "adoption_pct": LEVELS, "above_50_pct": [0, 2, 10, 12],
            "import_kwh_mean": [9, 7, 6, 5], "import_kwh_p50": [8, 5, 6, 4],
            "peak_import_kw_p50": [2, 2, 2, 2],
        })
        self.assertEqual(decision(table).adoption_pct.item(), 60)
        np.testing.assert_allclose(median_reductions(table).iloc[0], [50, 0])
