#!/usr/bin/env python3
"""Boundary matrix, validation, duplicate add-on, vehicle fixes, data checks."""
import datetime
import json
import os
import unittest

from calculator import calculate_renewal, resolve_category, duplicate_fee_for
from vehicle_calculator import calculate_new_registration, calculate_vehicle_transfer

HERE = os.path.dirname(os.path.abspath(__file__))


def fine(expiry, as_of, cat="Car/Jeep"):
    return calculate_renewal(category=cat, expiry_date=expiry, as_of=as_of,
                             years=1, include_facilitator=False,
                             include_courier=False)["fine_amount"]


class TestBoundaryMatrix(unittest.TestCase):
    def test_day_boundaries(self):
        expiry = datetime.date(2024, 10, 15)
        cases = [(0, 0), (1, 0), (30, 0), (31, 675), (90, 675), (91, 1350),
                 (364, 1350), (365, 3375), (366, 3375)]
        for days, expected in cases:
            with self.subTest(days=days):
                self.assertEqual(
                    fine(expiry.isoformat(), (expiry + datetime.timedelta(days=days)).isoformat()),
                    expected)

    def test_anniversaries_2_5_10_years(self):
        self.assertEqual(fine("2024-10-15", "2026-10-15"), 6750)    # 2y
        self.assertEqual(fine("2021-10-15", "2026-10-15"), 16875)   # 5y
        self.assertEqual(fine("2016-10-15", "2026-10-15"), 33750)   # 10y
        self.assertEqual(fine("2024-10-15", "2026-12-30"), 7425)    # ground truth fine

    def test_leap_feb29_and_jan31(self):
        self.assertEqual(fine("2024-02-29", "2025-02-27"), 1350)
        self.assertEqual(fine("2024-02-29", "2025-02-28"), 3375)
        self.assertEqual(fine("2024-02-29", "2028-02-29"), 13500)
        self.assertEqual(fine("2024-01-31", "2024-03-01"), 0)    # 30d
        self.assertEqual(fine("2024-01-31", "2024-03-02"), 675)  # 31d
        self.assertEqual(fine("2024-01-31", "2025-01-31"), 3375)

    def test_all_categories_all_years_smoke(self):
        with open(os.path.join(HERE, "dlims_fee_data.json")) as f:
            data = json.load(f)
        for cat, v in data["base_categories"].items():
            for years in range(1, 6):
                res = calculate_renewal(category=cat, expiry_date="2027-01-01",
                                        as_of="2026-12-30", years=years,
                                        include_facilitator=False, include_courier=False)
                self.assertEqual(res["base_license_fee"], v[1] * years)
                self.assertEqual(res["fine_amount"], 0)
        for years in range(1, 4):
            res = calculate_renewal(service="international", category="Car/Jeep",
                                    expiry_date="2027-01-01", as_of="2026-12-30", years=years)
            self.assertEqual(res["years"], years)

    def test_channel_combos_ground_truth(self):
        base = dict(category="M/Cycle+Car/Jeep", expiry_date="2024-10-15",
                    as_of="2026-12-30", years=5)
        self.assertEqual(calculate_renewal(**base)["total_fee"], 15620)  # dastak+courier+Rs.15 transaction tax
        self.assertEqual(calculate_renewal(**base, include_facilitator=False)["total_fee"], 14670)
        self.assertEqual(calculate_renewal(**base, include_courier=False)["total_fee"], 15140)
        self.assertEqual(calculate_renewal(**base, include_facilitator=False,
                                           include_courier=False)["total_fee"], 14190)

    def test_duplicate_addon(self):
        self.assertEqual(duplicate_fee_for(["M/Cycle"]), 100)
        self.assertEqual(duplicate_fee_for(["Car/Jeep"]), 150)
        self.assertEqual(duplicate_fee_for(["LTV"]), 150)
        self.assertEqual(duplicate_fee_for(["M/Cycle", "Car/Jeep"]), 200)
        self.assertEqual(duplicate_fee_for(["HTV"]), 200)
        self.assertEqual(duplicate_fee_for(["Invalid Carriage"]), 0)
        res = calculate_renewal(category="M/Cycle+Car/Jeep", expiry_date="2024-10-15",
                                as_of="2026-12-30", years=5, include_duplicate=True)
        self.assertEqual(res["duplicate_fee"], 200)
        self.assertEqual(res["total_fee"], 15820)

    def test_fine_increase_and_retest_and_free_status(self):
        res = calculate_renewal(category="Car/Jeep", expiry_date="2024-10-15",
                                as_of="2026-12-30", years=1)
        self.assertEqual(res["fine_increases_on"], "2027-01-14")  # anniversary+91d
        self.assertEqual(res["fine_increase_amount"], 675)
        self.assertFalse(res["retest_required"])
        old = calculate_renewal(category="Car/Jeep", expiry_date="2023-01-01",
                                as_of="2026-12-30", years=1)
        self.assertTrue(old["retest_required"])
        free = calculate_renewal(category="Invalid Carriage", expiry_date="2020-01-01",
                                 as_of="2026-12-30", years=1,
                                 include_facilitator=False, include_courier=False)
        self.assertIn("free", free["fine_status"].lower())
        self.assertNotIn("Grace", free["fine_status"])
        # Licence itself is free; only the default Rs.15 transaction tax remains.
        self.assertEqual(free["base_license_fee"], 0)
        self.assertEqual(free["fine_amount"], 0)
        self.assertEqual(free["total_fee"], 15)


class TestLicenceValidation(unittest.TestCase):
    def bad(self, **kw):
        kw.setdefault("category", "Car/Jeep")
        kw.setdefault("expiry_date", "2024-10-15")
        kw.setdefault("as_of", "2026-12-30")
        with self.assertRaises(ValueError):
            calculate_renewal(**kw)

    def test_strict_types(self):
        for years in (2.5, float("nan"), True, "5", None, 0, 6, -1, 999):
            with self.subTest(years=years):
                self.bad(years=years)
        self.bad(service="international", years=4)
        self.bad(category=None)
        self.bad(category=123)
        self.bad(category="")
        self.bad(category="Car/Jeep+")
        self.bad(include_facilitator="false")
        self.bad(include_courier=1)
        self.bad(include_duplicate="yes")
        self.bad(system_fee=10**12)
        self.bad(system_fee=1.5)
        self.bad(expiry_date=None)
        self.bad(expiry_date=0)
        self.bad(expiry_date="2024-02-30")
        self.bad(expiry_date=datetime.datetime(2024, 10, 15))

    def test_issue_date_validation(self):
        self.bad(issue_date="2099-01-01")
        self.bad(issue_date="2025-01-01")  # after expiry
        self.bad(issue_date="not-a-date")
        self.bad(issue_date=12345)
        ok = calculate_renewal(category="Car/Jeep", issue_date="2019-10-15",
                               expiry_date="2024-10-15", as_of="2026-12-30", years=1)
        self.assertEqual(ok["issue_date"], "2019-10-15")

    def test_aliases_and_dedupe(self):
        self.assertEqual(resolve_category("bike+car")["rate_1yr"], 1350)
        self.assertEqual(resolve_category("CAR/JEEP")["rate_1yr"], 1350)
        self.assertEqual(resolve_category("Car/Jeep+Car/Jeep")["name"], "Motor Car / Jeep")
        self.assertEqual(resolve_category("M/Cycle+M/Car")["rate_1yr"], 1350)


class TestDataFile(unittest.TestCase):
    def test_json_arithmetic(self):
        with open(os.path.join(HERE, "dlims_fee_data.json")) as f:
            d = json.load(f)
        self.assertEqual(d["source_retrieved"], "2026-12-30")
        for row in d["international_license"]:
            self.assertEqual(row["total_3yr_fee"], row["fee_per_annum"] * 3, row)
            self.assertEqual(row["total_3yr_with_courier"], row["total_3yr_fee"] + 480, row)
        agri = [r for r in d["international_license"] if r["category"] == "Agriculture"][0]
        self.assertEqual(agri["total_3yr_fee"], 4050)
        for row in d["regular_license_renewal"]:
            fee = row["renewal_fee_1yr"]
            self.assertEqual(row["fine_1_to_3m"], round(fee * 0.5), row)
            self.assertEqual(row["fine_per_full_year_overdue"], round(fee * 2.5), row)
            self.assertEqual(row["total_without_fine"], fee + 480, row)


class TestVehicleFixes(unittest.TestCase):
    def test_age_bucket_exact_years(self):
        # 9-year <=1000cc car: LTT 2,000 (old UI bucket "5-9" charged 10,000)
        res = calculate_vehicle_transfer(vehicle_type="car", cc=1000, vehicle_age_years=9)
        self.assertEqual(res["ltt_transfer_fee"], 2000)
        res5 = calculate_vehicle_transfer(vehicle_type="car", cc=1000, vehicle_age_years=5)
        self.assertEqual(res5["ltt_transfer_fee"], 10000)

    def test_ev_leased_hpa_effective_cc(self):
        res = calculate_new_registration(vehicle_type="ev_car", cc=0, value=6500000,
                                         ev_kw=100, ev_kwh=60, is_leased=True)
        self.assertEqual(res["hpa_fee"], 18150)  # eff 1877cc, matches JS/transfer

    def test_half_up_rounding(self):
        res = calculate_new_registration(vehicle_type="rickshaw", cc=0, value=250)
        self.assertEqual(res["provincial_reg_fee"], 3)  # 2.5 -> 3, not banker's 2
        res2 = calculate_new_registration(vehicle_type="commercial", cc=0, value=1000000,
                                          laden_weight_kg=3001, is_filer=True)
        self.assertEqual(res2["sec_234_fee"], 7503)  # 7502.5 -> 7503

    def test_validation(self):
        for kw in (dict(vehicle_type="foo"), dict(vehicle_type="CAR"),
                   dict(vehicle_type="car", cc=0, value=1000),
                   dict(vehicle_type="car", cc=-500, value=-1000),
                   dict(vehicle_type="car", cc=1300.9, value=1000),
                   dict(vehicle_type="car", cc=1300, value=float("inf")),
                   dict(vehicle_type="car", cc=1300, value=10**15),
                   dict(vehicle_type="commercial", cc=0, value=1000, laden_weight_kg=-3000),
                   dict(vehicle_type="car", cc=2000, value=1000, lump_sum_1000=True),
                   dict(vehicle_type="car", cc=1300, value=1000, is_filer="yes")):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                calculate_new_registration(**kw)
        for kw in (dict(vehicle_type="foo", age=1),
                   dict(vehicle_type="car", cc=1000, vehicle_age_years=-5),
                   dict(vehicle_type="car", cc=1000, vehicle_age_years=2, biometric_mode="banana"),
                   dict(vehicle_type="car", cc=1000, vehicle_age_years=5, is_pre_reg_resale=True)):
            kw2 = {("vehicle_age_years" if k == "age" else k): v for k, v in kw.items()}
            with self.subTest(kw=kw2), self.assertRaises(ValueError):
                calculate_vehicle_transfer(**kw2)

    def test_ev_bike_transfer_late_tiers(self):
        res = calculate_vehicle_transfer(vehicle_type="ev_bike", cc=0, vehicle_age_years=2,
                                         delay_days=75)
        self.assertEqual(res["late_penalty"], 2000)  # motorcycle tiers, not car 20,000
        self.assertEqual(res["sec_231b_fee"], 0)


if __name__ == "__main__":
    unittest.main()
