#!/usr/bin/env python3
"""
Unit Test Suite for DLIMS Punjab Driving License Renewal Fee Calculator
Tests renewal logic, date parsing, late fines, Dastak facilitator, and courier fees.
"""

import unittest
import datetime
from calculator import calculate_renewal, calculate_duplicate, calculate_all_years_quote, format_citizen_quote, get_fine_from_expiry_date, resolve_category, RATES

class TestRenewalCalculations(unittest.TestCase):

    def test_active_license_no_fine(self):
        # Expiry 30 days in future -> 0 fine
        future_date = (datetime.date.today() + datetime.timedelta(days=30)).strftime("%Y-%m-%d")
        res = calculate_renewal(service="regular", category="Car/Jeep", expiry_date=future_date, years=5, include_facilitator=True, include_courier=True, include_platform=True)
        # Base: 1350 * 5 = 6750, Fine: 0, Fac: 950, Courier: 480, Transaction/System: 15 -> Total: 8195
        self.assertEqual(res["base_license_fee"], 6750)
        self.assertEqual(res["fine_amount"], 0)
        self.assertEqual(res["facilitator_fee"], 950)
        self.assertEqual(res["courier_fee"], 480)
        self.assertEqual(res["platform_fee"], 15)
        self.assertEqual(res["system_fee"], 15)
        self.assertEqual(res["total_fee"], 8195)

    def test_grace_period_no_fine(self):
        # Expired 15 days ago -> within 30-day grace period -> 0 fine
        grace_date = (datetime.date.today() - datetime.timedelta(days=15)).strftime("%Y-%m-%d")
        res = calculate_renewal(service="regular", category="M/Cycle", expiry_date=grace_date, years=1, include_facilitator=False, include_courier=True, include_platform=True)
        # Base: 450 * 1 = 450, Fine: 0, Courier: 480, Transaction/System: 15 -> Total: 945
        self.assertEqual(res["base_license_fee"], 450)
        self.assertEqual(res["fine_amount"], 0)
        self.assertEqual(res["total_fee"], 945)

    def test_fine_1_to_3_months(self):
        # Expired 45 days ago -> 50% fine
        expired_date = (datetime.date.today() - datetime.timedelta(days=45)).strftime("%Y-%m-%d")
        res = calculate_renewal(service="regular", category="Car/Jeep", expiry_date=expired_date, years=1, include_facilitator=False, include_courier=False, include_platform=False)
        # Base: 1350, Fine: 675 -> Total: 2025
        self.assertEqual(res["base_license_fee"], 1350)
        self.assertEqual(res["fine_amount"], 675)
        self.assertEqual(res["total_fee"], 2025)

    def test_fine_3_to_12_months(self):
        # Expired 180 days ago -> 100% fine
        expired_date = (datetime.date.today() - datetime.timedelta(days=180)).strftime("%Y-%m-%d")
        res = calculate_renewal(service="regular", category="LTV", expiry_date=expired_date, years=3, include_facilitator=False, include_courier=False, include_platform=False)
        # LTV Base: 1850 * 3 = 5550, Fine: 1850 -> Total: 7400
        self.assertEqual(res["base_license_fee"], 5550)
        self.assertEqual(res["fine_amount"], 1850)
        self.assertEqual(res["total_fee"], 7400)

    def test_fine_over_1_year(self):
        # 400 days overdue = 1 full year + 35 remainder days -> 250% + 50%.
        # (The old flat-cap model wrongly charged 250% = 1125 here.)
        res = calculate_renewal(service="regular", category="M/Cycle", expiry_date="2024-10-15",
                                as_of="2025-11-19", years=1, include_facilitator=False, include_courier=False)
        # Motorcycle: 450, Fine: 1125 + 225 = 1350, Transaction/System: 15 -> Total: 1815
        self.assertEqual(res["base_license_fee"], 450)
        self.assertEqual(res["fine_amount"], 1350)
        self.assertEqual(res["total_fee"], 1815)

    def test_international_max_3_years(self):
        # International is 1-3 years; asking for 5 is an error (no silent clamping)
        future_date = (datetime.date.today() + datetime.timedelta(days=10)).strftime("%Y-%m-%d")
        with self.assertRaises(ValueError):
            calculate_renewal(service="international", category="Car/Jeep", expiry_date=future_date, years=5)
        res = calculate_renewal(service="international", category="Car/Jeep", expiry_date=future_date, years=3, include_facilitator=False, include_courier=False, include_platform=False)
        self.assertEqual(res["years"], 3)
        self.assertEqual(res["base_license_fee"], 1350 * 3)
        self.assertTrue(any("UNVERIFIED" in w for w in res["warnings"]))

    def test_invalid_carriage_free(self):
        # Invalid carriage is free base and free fine
        res = calculate_renewal(service="regular", category="Invalid Carriage", expiry_date="2020-01-01", years=5, include_facilitator=False, include_courier=False, include_platform=False)
        self.assertEqual(res["base_license_fee"], 0)
        self.assertEqual(res["fine_amount"], 0)
        self.assertEqual(res["total_fee"], 0)

    def test_all_years_quote_breakdown(self):
        # 1-5 years quote for Car/Jeep with valid license
        future_date = (datetime.date.today() + datetime.timedelta(days=30)).strftime("%Y-%m-%d")
        quote = calculate_all_years_quote(service="regular", category="Car/Jeep", expiry_date=future_date, include_facilitator=True, include_courier=True, include_platform=True)
        self.assertEqual(len(quote["years_breakdown"]), 5)
        # Year 1: 1350 + 950 + 480 + transaction/system 15 = 2795
        self.assertEqual(quote["years_breakdown"][0]["total_fee"], 2795)
        # Year 5: 6750 + 950 + 480 + transaction/system 15 = 8195
        self.assertEqual(quote["years_breakdown"][4]["total_fee"], 8195)
        # Citizen quote: minimal copy format only, nothing else
        txt = format_citizen_quote(quote, is_urdu=False)
        self.assertIn("• 1 Year: Rs. 2,795", txt)
        self.assertIn("• 5 Years: Rs. 8,195", txt)
        self.assertNotIn("unofficial", txt.lower())
        self.assertNotIn("PSID", txt)
        self.assertEqual(len(txt.splitlines()), 9)

        # Urdu citizen quote string, same minimal structure
        txt_ur = format_citizen_quote(quote, is_urdu=True)
        self.assertIn("• 1 سال: Rs. 2,795", txt_ur)
        self.assertIn("• 5 سال: Rs. 8,195", txt_ur)
        self.assertEqual(len(txt_ur.splitlines()), 9)

    def test_demo_copy_format_exact(self):
        # Owner demo: car-only, expiry 2025-01-27, calculated 2026-12-30.
        # Copy text is exactly this structure (Rs. 15 transaction tax incl.).
        quote = calculate_all_years_quote(
            service="regular", category="Car/Jeep", expiry_date="2025-01-27",
            include_facilitator=True, include_courier=True, as_of="2026-12-30")
        self.assertEqual(format_citizen_quote(quote), "\n".join([
            "Category: Motor Car / Jeep",
            "Expiry: 2025-01-27 | Calculated on: 2026-12-30",
            "Status: Expired 702 days ago",
            "",
            "• 1 Year: Rs. 7,520",
            "• 2 Years: Rs. 8,870",
            "• 3 Years: Rs. 10,220",
            "• 4 Years: Rs. 11,570",
            "• 5 Years: Rs. 12,920",
        ]))

    def test_official_and_custom_combinations(self):
        future_date = (datetime.date.today() + datetime.timedelta(days=10)).strftime("%Y-%m-%d")
        # Official M/Cycle+LTV: 1850/yr
        res_ltv = calculate_renewal(category="M/Cycle+LTV", expiry_date=future_date, years=1, include_facilitator=False, include_courier=False, include_platform=False)
        self.assertEqual(res_ltv["rate_per_annum"], 1850)
        self.assertEqual(res_ltv["total_fee"], 1850)

        # Dynamic custom combo Bike + HTV: max(450, 1850) = 1850/yr
        res_htv = calculate_renewal(category="Bike + HTV", expiry_date=future_date, years=2, include_facilitator=False, include_courier=False, include_platform=False)
        self.assertEqual(res_htv["rate_per_annum"], 1850)
        self.assertEqual(res_htv["total_fee"], 3700)

        # Dynamic combo M/Cycle + Rickshaw: max(450, 400) = 450/yr
        res_rick = calculate_renewal(category="M/Cycle + Rickshaw", expiry_date=future_date, years=1, include_facilitator=False, include_courier=False, include_platform=False)
        self.assertEqual(res_rick["rate_per_annum"], 450)
        self.assertEqual(res_rick["total_fee"], 450)

        # Dynamic combo Car/Jeep + Tractor Commercial: max(1350, 1400) = 1400/yr
        res_trac = calculate_renewal(category="Car/Jeep + Tractor Commercial", expiry_date=future_date, years=1, include_facilitator=False, include_courier=False, include_platform=False)
        self.assertEqual(res_trac["rate_per_annum"], 1400)
        self.assertEqual(res_trac["total_fee"], 1400)

class TestAccumulatingFine(unittest.TestCase):
    """Fine = full calendar years x 250% + remainder band (0-30d: 0,
    31-90d: 50%, 91d-<1y: 100%), pinned with as_of for reproducibility."""

    def fine(self, expiry, as_of, category="Car/Jeep"):
        res = calculate_renewal(category=category, expiry_date=expiry, as_of=as_of,
                                years=1, include_facilitator=False, include_courier=False)
        return res["fine_amount"]

    def test_ground_truth_official_case(self):
        # Bike+car, expiry 2024-10-15, calc 2026-12-30, 5y, facilitator 950,
        # courier 480: base 6750, fine 2x3375+675=7425. Official total was
        # 15605 with system fee 0; default now adds Rs.15 transaction tax.
        res = calculate_renewal(category="M/Cycle+Car/Jeep", expiry_date="2024-10-15",
                                as_of="2026-12-30", years=5)
        self.assertEqual(res["base_license_fee"], 6750)
        self.assertEqual(res["fine_amount"], 7425)
        self.assertEqual(res["facilitator_fee"], 950)
        self.assertEqual(res["courier_fee"], 480)
        self.assertEqual(res["system_fee"], 15)
        self.assertEqual(res["total_fee"], 15620)
        # Explicit opt-out reproduces the official screenshot exactly.
        res0 = calculate_renewal(category="M/Cycle+Car/Jeep", expiry_date="2024-10-15",
                                 as_of="2026-12-30", years=5, system_fee=0)
        self.assertEqual(res0["system_fee"], 0)
        self.assertEqual(res0["total_fee"], 15605)
        self.assertEqual(res["warnings"], [])

    def test_boundaries_car_1350(self):
        cases = [
            ("2024-11-14", 0),      # 30d: grace
            ("2024-11-15", 675),    # 31d: 50%
            ("2025-01-13", 675),    # 90d: 50%
            ("2025-01-14", 1350),   # 91d: 100%
            ("2025-10-15", 3375),   # exactly 1y: 250%
            ("2025-11-14", 3375),   # 1y+30d: 250% (remainder grace)
            ("2025-11-15", 4050),   # 1y+31d: 300%
            ("2026-10-15", 6750),   # exactly 2y: 500%
            ("2026-12-30", 7425),   # 2y+76d: 550%
            ("2027-10-15", 10125),  # exactly 3y: 750%
        ]
        for as_of, expected in cases:
            with self.subTest(as_of=as_of):
                self.assertEqual(self.fine("2024-10-15", as_of), expected)

    def test_leap_span_exactly_one_year(self):
        # 2023-12-31 -> 2024-12-31 is 366 days but exactly 1 calendar year.
        self.assertEqual(self.fine("2023-12-31", "2024-12-31"), 3375)
        self.assertEqual(self.fine("2023-12-31", "2024-12-30"), 1350)

    def test_feb29_anniversary_is_feb28(self):
        # Documented convention: Feb 29 expiry -> Feb 28 anniversary.
        self.assertEqual(self.fine("2024-02-29", "2025-02-28"), 3375)  # 1 full year
        self.assertEqual(self.fine("2024-02-29", "2025-02-27"), 1350)  # 364d remainder band

    def test_bike_only_accumulates(self):
        # 2y+76d bike-only: 2x1125 + 225 = 2475
        self.assertEqual(self.fine("2024-10-15", "2026-12-30", "M/Cycle"), 2475)

    def test_system_fee_default_15_and_opt_out(self):
        # Rs.15 transaction tax included by default (owner instruction).
        res = calculate_renewal(category="Car/Jeep", expiry_date="2027-01-01", as_of="2026-12-30", years=1)
        self.assertEqual(res["system_fee"], 15)
        res0 = calculate_renewal(category="Car/Jeep", expiry_date="2027-01-01", as_of="2026-12-30",
                                 years=1, system_fee=0)
        self.assertEqual(res0["system_fee"], 0)
        self.assertEqual(res["total_fee"], res0["total_fee"] + 15)
        # Demo case: car-only, expiry 2025-01-27, 5y Dastak+courier, calc
        # 2026-12-30: base 6750 + fine 4725 + 950 + 480 + 15 = 12920.
        demo = calculate_renewal(category="Car/Jeep", expiry_date="2025-01-27",
                                 as_of="2026-12-30", years=5)
        self.assertEqual(demo["fine_amount"], 4725)
        self.assertEqual(demo["system_fee"], 15)
        self.assertEqual(demo["total_fee"], 12920)
        with self.assertRaises(ValueError):
            calculate_renewal(category="Car/Jeep", expiry_date="2027-01-01", system_fee=-1)

    def test_unknown_combo_part_errors(self):
        with self.assertRaises(ValueError):
            resolve_category("Car/Jeep+Foo")
        with self.assertRaises(ValueError):
            calculate_renewal(category="M/Cycle+Nope", expiry_date="2024-10-15", as_of="2026-12-30")
        # Triple combos resolve via highest category.
        self.assertEqual(resolve_category("M/Cycle+LTV+PSV")["rate_1yr"], 1850)

    def test_invalid_service_errors(self):
        for bad in ("learner", "duplicate", "", "renewal"):
            with self.subTest(service=bad), self.assertRaises(ValueError):
                calculate_renewal(service=bad, category="Car/Jeep", expiry_date="2024-10-15", as_of="2026-12-30")
        with self.assertRaises(ValueError):
            calculate_all_years_quote(service="learner", category="Car/Jeep", expiry_date="2024-10-15")

    def test_pre_2024_expiry_warns(self):
        res = calculate_renewal(category="Car/Jeep", expiry_date="2023-06-01", as_of="2026-12-30", years=1)
        self.assertTrue(any("2024-01-16" in w and "may NOT apply" in w for w in res["warnings"]))
        res2 = calculate_renewal(category="Car/Jeep", expiry_date="2024-01-16", as_of="2026-12-30", years=1)
        self.assertFalse(any("2024-01-16" in w for w in res2["warnings"]))


if __name__ == "__main__":
    unittest.main()


class TestDuplicateLicence(unittest.TestCase):
    def test_duplicate_official_fees(self):
        self.assertEqual(calculate_duplicate("M/Cycle")["total_fee"], 595)       # 100+480+15
        self.assertEqual(calculate_duplicate("Car/Jeep")["total_fee"], 645)      # 150+480+15
        self.assertEqual(calculate_duplicate("M/Cycle+Car/Jeep")["duplicate_fee"], 200)
        self.assertEqual(calculate_duplicate("HTV")["duplicate_fee"], 200)
        self.assertEqual(calculate_duplicate("Rickshaw")["duplicate_fee"], 100)
        self.assertEqual(calculate_duplicate("Invalid Carriage")["duplicate_fee"], 0)

    def test_duplicate_options(self):
        r = calculate_duplicate("Car/Jeep", include_facilitator=True)
        self.assertEqual(r["total_fee"], 1595)  # 150+950+480+15
        r = calculate_duplicate("M/Cycle", include_courier=False, system_fee=0)
        self.assertEqual(r["total_fee"], 100)
        with self.assertRaises(ValueError):
            calculate_duplicate("Foo")
        with self.assertRaises(ValueError):
            calculate_duplicate("Car/Jeep", include_courier="yes")
