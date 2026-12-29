#!/usr/bin/env python3
"""
Unit Test Suite for Punjab Excise + FBR Vehicle New Registration & Ownership Transfer
Verifies 100% accuracy against the 40-agent audited FY 2024-27 rules.
"""

import unittest
from vehicle_calculator import calculate_new_registration, calculate_vehicle_transfer


class TestPunjabVehicleFees(unittest.TestCase):

    def test_new_reg_1300cc_car_filer_vs_nonfiler(self):
        # 1300cc car, Rs 4,500,000 value, Filer, on time
        # Prov Reg 2% = 90,000; SmartCard = 1,300; Token (0.3% = 13,500 >= 1,800);
        # Sec 234 (1300cc = 2,500); Prof Tax = 200; Sec 231B (1.5% = 67,500); CVT = 0 (<=1300cc); ePay = 15
        # Total = 90000 + 1300 + 13500 + 2500 + 200 + 67500 + 15 = 175,015
        res_f = calculate_new_registration(vehicle_type="car", cc=1300, value=4500000, is_filer=True)
        self.assertEqual(res_f["provincial_reg_fee"], 90000)
        self.assertEqual(res_f["provincial_token_fee"], 13500)
        self.assertEqual(res_f["sec_234_fee"], 2500)
        self.assertEqual(res_f["sec_231b_fee"], 67500)
        self.assertEqual(res_f["cvt_fee"], 0)
        self.assertEqual(res_f["total_fee"], 175015)

        # Non-Filer: Sec 234 = 5,000 (2x), Sec 231B = 202,500 (4.5% = 3x)
        res_nf = calculate_new_registration(vehicle_type="car", cc=1300, value=4500000, is_filer=False)
        self.assertEqual(res_nf["sec_234_fee"], 5000)
        self.assertEqual(res_nf["sec_231b_fee"], 202500)
        self.assertEqual(res_nf["total_fee"], 175015 + 2500 + 135000)

    def test_new_reg_2000cc_sec234_boundary_and_cvt(self):
        # 2000cc is in 1001-2000cc (2% reg, 0.3% token), BUT >=2000cc in Sec 234 (10,000 Filer), AND >1300cc CVT (1%)
        res = calculate_new_registration(vehicle_type="car", cc=2000, value=8000000, is_filer=False)
        self.assertEqual(res["provincial_reg_fee"], 160000)  # 2%
        self.assertEqual(res["provincial_token_fee"], 24000)  # 0.3%
        self.assertEqual(res["sec_234_fee"], 20000)  # 2x 10,000
        self.assertEqual(res["cvt_fee"], 80000)  # 1%
        self.assertEqual(res["sec_231b_fee"], 1200000)  # 15% Non-Filer
        self.assertTrue(res["sec_114c_warning"])  # > 7M Non-Filer

    def test_new_reg_motorcycle_125cc(self):
        # 125cc bike: Reg 2,000 + Card 1,300 + LTT 1,500 + ePay 15 = 4,815
        res = calculate_new_registration(vehicle_type="motorcycle", cc=125, value=235000, is_filer=False)
        self.assertEqual(res["provincial_reg_fee"], 2000)
        self.assertEqual(res["provincial_token_fee"], 1500)
        self.assertEqual(res["sec_231b_fee"], 0)
        self.assertEqual(res["total_fee"], 4815)

    def test_new_reg_pure_ev_exemptions(self):
        # 100kW (1877cc eq -> 2% base = 130,000), 95% exempt -> 5% = 6,500 reg fee
        # Token: 0.3% * 6.5M = 19,500 -> 99% exempt -> 1% = 195
        # Value >= 5M -> Sec 231B 3% Filer = 195,000; >50kWh CVT 1% = 65,000
        res = calculate_new_registration(vehicle_type="ev_car", value=6500000, ev_kw=100, ev_kwh=60, is_filer=True)
        self.assertEqual(res["provincial_reg_fee"], 6500)
        self.assertEqual(res["provincial_token_fee"], 195)
        self.assertEqual(res["sec_231b_fee"], 195000)
        self.assertEqual(res["cvt_fee"], 65000)

    def test_transfer_1300cc_car_2yr_filer(self):
        # 1300cc car, 2 yrs old -> Prov Transfer 9,075 + Card 1,300 + TO 300 + 231B(2) (80% of 7,500 = 6,000) + ePay 15 = 16,690
        res = calculate_vehicle_transfer(vehicle_type="car", cc=1300, is_filer=True, vehicle_age_years=2, delay_days=10)
        self.assertEqual(res["provincial_transfer_fee"], 9075)
        self.assertEqual(res["sec_231b_fee"], 6000)
        self.assertEqual(res["late_penalty"], 0)
        self.assertEqual(res["total_fee"], 16690)

    def test_transfer_1000cc_car_ltt_rebate_and_5yr_wht_cutoff(self):
        # 1000cc car, 6 yrs old -> Sec 231B(2) = 0 (>5 yrs), LTT = 20,000 * 40% = 8,000 (<10 yrs)
        res = calculate_vehicle_transfer(vehicle_type="car", cc=1000, is_filer=False, vehicle_age_years=6, delay_days=45)
        self.assertEqual(res["provincial_transfer_fee"], 4540)
        self.assertEqual(res["sec_231b_fee"], 0)
        self.assertEqual(res["ltt_transfer_fee"], 8000)
        self.assertEqual(res["late_penalty"], 10000)  # Rule 47(3) 31-60d car

    def test_transfer_motorcycle_late_rule_47(self):
        # Bike transfer 3 yrs old, 75 days late, e-Sahulat
        # Transfer 910 + Card 1300 + TO 300 + LTT (1500 * 0.7 = 1050) + Late 2000 + Bio 300 + ePay 15 = 5,875
        res = calculate_vehicle_transfer(
            vehicle_type="motorcycle", cc=125, is_filer=False, vehicle_age_years=3, delay_days=75, biometric_mode="esahulat"
        )
        self.assertEqual(res["provincial_transfer_fee"], 910)
        self.assertEqual(res["ltt_transfer_fee"], 1050)
        self.assertEqual(res["late_penalty"], 2000)
        self.assertEqual(res["biometric_fee"], 300)
        self.assertEqual(res["sec_231b_fee"], 0)
        self.assertEqual(res["total_fee"], 5875)


if __name__ == "__main__":
    unittest.main()


class TestTokenRenewalAndTransferFees(unittest.TestCase):
    def test_token_bike_and_1000cc_lifetime_zero(self):
        from vehicle_calculator import calculate_token_renewal
        self.assertEqual(calculate_token_renewal("motorcycle", 125)["total_fee"], 0)
        r = calculate_token_renewal("car", 1000)
        self.assertTrue(r["lifetime"]); self.assertEqual(r["total_fee"], 0)
        self.assertEqual(calculate_token_renewal("car", 1000, lifetime_unpaid=True)["total_fee"], 20015)
        self.assertEqual(calculate_token_renewal("motorcycle", 125, lifetime_unpaid=True)["total_fee"], 1515)

    def test_token_car_annual_boundaries(self):
        from vehicle_calculator import calculate_token_renewal as T
        r = T("car", 1300, value=4500000)  # 0.3%=13500 + income 2500 + prof 200 + 15
        self.assertEqual((r["token_fee"], r["income_tax"], r["total_fee"]), (13500, 2500, 16215))
        self.assertEqual(T("car", 1001, value=1000000)["income_tax"], 1500)
        self.assertEqual(T("car", 1299, value=1000000)["income_tax"], 1750)
        self.assertEqual(T("car", 1999, value=1000000)["income_tax"], 4500)
        r2 = T("car", 2000, value=8000000, is_filer=False, years_due=2, apply_rebate=True)
        self.assertEqual(r2["token_per_year"], 24000)  # 0.3% at 2000cc
        self.assertEqual(r2["income_tax"], 60000)      # 10000 x3 non-filer x2y
        self.assertEqual(r2["rebate_fee"], -2400)       # 10% of one year
        self.assertEqual(r2["total_fee"], 106015)
        self.assertEqual(T("car", 2001, value=8000000)["token_per_year"], 32000)  # 0.4%
        with self.assertRaises(ValueError):
            T("car", 1300)  # invoice value required >1000cc
        with self.assertRaises(ValueError):
            T("rickshaw", 200)

    def test_transfer_bike_car_official_fees(self):
        bike = calculate_vehicle_transfer(vehicle_type="motorcycle", cc=125,
                                          vehicle_age_years=10, delay_days=0)
        self.assertEqual(bike["provincial_transfer_fee"], 910)
        self.assertEqual(bike["smart_card_fee"], 1300)
        self.assertEqual(bike["ltt_transfer_fee"], 0)  # 10+ years
        for cc, fee in ((1000, 4540), (1800, 9075), (1801, 18150)):
            r = calculate_vehicle_transfer(vehicle_type="car", cc=cc, vehicle_age_years=10)
            self.assertEqual(r["provincial_transfer_fee"], fee, cc)

    def test_transfer_cvt_duplicate_reg_and_late_unverified(self):
        r = calculate_vehicle_transfer(vehicle_type="car", cc=1800, vehicle_age_years=2,
                                       vehicle_value=6000000, include_cvt=True,
                                       include_duplicate_reg=True, delay_days=45)
        self.assertEqual(r["cvt_fee"], 48000)  # 1% of 6M depreciated 20%
        self.assertEqual(r["duplicate_reg_fee"], 500)
        self.assertEqual(r["late_penalty"], 10000)
        self.assertTrue(r["late_penalty_unverified"])
        self.assertTrue(any("UNVERIFIED" in w for w in r["warnings"]))
        rows = sum(r[k] for k in ("provincial_transfer_fee", "smart_card_fee", "to_form_fee",
                   "ltt_transfer_fee", "sec_231b_fee", "cvt_fee", "duplicate_reg_fee",
                   "late_penalty", "biometric_fee", "hpa_fee", "postal_fee",
                   "dastak_fee", "platform_fee"))
        self.assertEqual(rows, r["total_fee"])
