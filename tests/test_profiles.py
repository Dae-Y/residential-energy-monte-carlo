from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import pandas as pd

from solar_study.profiles import MONTHS, household_days, seasonal_factors


def readings(customer=1, date="2020-01-01", cl=0.1):
    times = pd.date_range(date, periods=49, freq="30min")[1:].to_series(index=range(48))
    times.iloc[-1] -= pd.Timedelta(seconds=1)
    return pd.DataFrame({
        "Customer": customer, "timestamp": times, "GC": 0.3, "CL": cl, "GG": 0.2,
    })


class ProfileTests(unittest.TestCase):
    def test_structural_absence_and_partial_gap(self):
        raw = pd.concat([
            readings(1, cl=np.nan),
            readings(2, cl=np.nan),
            readings(2, "2020-01-02"),
        ], ignore_index=True)
        paired, daily_gg = household_days(raw)
        self.assertEqual(len(daily_gg), 3)
        self.assertEqual(len(paired), 96)
        np.testing.assert_allclose(paired.demand, np.repeat([0.3, 0.4], 48))

    def test_missing_interval_or_generation(self):
        partial = readings().iloc[:-1]
        gap = readings(2)
        gap.loc[2, "GG"] = np.nan
        paired, daily_gg = household_days(pd.concat([partial, gap], ignore_index=True))
        self.assertTrue(paired.empty and daily_gg.empty)

    def test_duplicate_and_invalid_end_marker(self):
        for bad_time in ("00:30:00", "23:59:00", "00:00:00"):
            with self.subTest(bad_time=bad_time), self.assertRaises(ValueError):
                raw = readings()
                raw.loc[47, "timestamp"] = pd.Timestamp(f"2020-01-01 {bad_time}")
                household_days(raw)

    def test_sort_before_assembling_profiles(self):
        raw = pd.concat([readings(2), readings(1)], ignore_index=True)
        raw["GG"] = np.tile(np.arange(48), 2)
        paired, _ = household_days(raw.sample(frac=1, random_state=4))
        self.assertEqual(paired.customer.iloc[0], 1)
        np.testing.assert_array_equal(paired.interval, np.tile(np.arange(1, 49), 2))
        np.testing.assert_array_equal(paired.generation, paired.interval - 1)

    def test_normalise_before_taking_medians(self):
        readings_index = pd.MultiIndex.from_product(
            [[1, 2, 3], pd.to_datetime(["2020-01-01", "2020-07-01"])],
            names=["customer", "date"],
        )
        gg = pd.Series([6, 4, 12, 8, 100, 100], index=readings_index)
        # Two small roofs share a seasonal pattern. The large one is flat.
        potential = pd.DataFrame({
            f"spvpfda_{m}": [v, 2 * v, 100]
            for m, v in zip(MONTHS, [3, 3, 2, 2, 2, 1, 1, 1, 2, 2, 2, 3])
        })
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "monthly.csv"
            potential.to_csv(path, index=False)
            factors = seasonal_factors(gg, path)
        np.testing.assert_allclose(factors.nsw, [1.2, 0.8])
        np.testing.assert_allclose(factors.wa, [1.5, 0.5])
        np.testing.assert_allclose(factors.adjustment, [1.25, 0.625])
