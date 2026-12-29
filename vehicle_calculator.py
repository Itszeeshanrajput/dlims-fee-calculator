#!/usr/bin/env python3
"""
Punjab Excise (ET&NC) + FBR Motor Vehicle Calculator (unofficial estimate).
  1. New Vehicle Registration  2. Ownership Transfer  3. Token-tax renewal
Sources (2026-12-30): excise.punjab.gov.pk/motorvehicle_tax (transfer fee
bike 910, car <=1000cc 4540, 1001-1800 9075, >1800 18150; smart card 1300;
duplicate registration certificate 500; lifetime token at transfer within
10 years, -10%/year; token bike 1500 / car<=1000 20000 lifetime, car
1001-2000 annual 0.3% invoice, >2000 0.4%, 10% rebate if paid by 31 Aug).
UNVERIFIED, labelled wherever shown: late-transfer fine bands (secondary
source, Oct 2025; no official table found), transfer CVT depreciation
method (1% of depreciated value, 10%/year assumed), vehicle platform fee
Rs. 15 vs 19.
All money rounding is half-up (matching JS Math.round), never banker's.
EV leased HPA fee uses effective cc (kW x 18.77) in registration AND
transfer, matching the web UI (audit F-05: raw-cc in Python reg was the
outlier; every other EV slab in both implementations uses effective cc).
Strict validation: unknown types / negative / absurd inputs raise ValueError.
"""

import math

def _r(x):
    """Round half up to nearest rupee (inputs are validated non-negative)."""
    return int(math.floor(x + 0.5))

REG_TYPES = ("car", "motorcycle", "ev_car", "ev_bike", "commercial",
             "rickshaw", "tractor_agri", "tractor_com", "machinery")
TRANSFER_TYPES = ("car", "motorcycle", "ev_car", "ev_bike", "htv_ltv",
                  "commercial", "rickshaw", "tractor_agri", "tractor_com")
_MAX_VALUE = 10_000_000_000  # Rs. 10 billion sanity cap

def _check_type(t, allowed):
    if not isinstance(t, str) or t not in allowed:
        raise ValueError("unknown vehicle type; expected one of: " + ", ".join(allowed))
    return t

def _int_range(v, label, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ValueError(f"{label} must be a whole number between {lo} and {hi}")
    return v

def _num_range(v, label, lo, hi, exclusive_lo=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{label} must be a finite number")
    if (v <= lo if exclusive_lo else v < lo) or v > hi:
        raise ValueError(f"{label} is out of range ({lo} to {hi})")
    return v

def _bool(v, label):
    if not isinstance(v, bool):
        raise ValueError(f"{label} must be true or false")
    return v

def _validate_common(vehicle_type, cc, is_filer, delay_days, ev_kw):
    _bool(is_filer, "is_filer")
    _int_range(delay_days, "delay_days", 0, 36500)
    _num_range(ev_kw, "ev_kw", 0, 2000, exclusive_lo=True)
    _int_range(cc, "cc", 0, 10000)
    if vehicle_type in ("car", "motorcycle", "htv_ltv") and cc < 1:
        raise ValueError("cc is required (1 or more) for this vehicle type")

SMART_CARD_FEE = 1300
EPAY_PLATFORM_FEE = 15
TO_FORM_FEE = 300
POSTAL_DELIVERY_FEE = 48
DASTAK_DOORSTEP_FEE = 950
ESAHULAT_BIOMETRIC_BOTH = 300  # Rs. 150 x 2 (Seller + Buyer)
PROF_TAX_ANNUAL = 200
DUPLICATE_REG_CERT_FEE = 500
# Income tax collected with annual token (filer; non-filer = 3x), by cc.
# <=1000cc figure is the lump-sum amount; annual renewal below only uses
# the >1000cc rows. Source: research table 2026-12-30 (see module docstring).
TOKEN_INCOME_TAX_FILER = [
    (1000, 10000), (1199, 1500), (1299, 1750), (1499, 2500),
    (1599, 3750), (1999, 4500), (float("inf"), 10000),
]

SEC_231B1_RATES = [
    (850, 0.005),
    (1000, 0.010),
    (1300, 0.015),
    (1600, 0.020),
    (1800, 0.030),
    (2000, 0.050),
    (2500, 0.070),
    (3000, 0.090),
    (float("inf"), 0.120),
]

SEC_231B2_BASE = [
    (850, 0),
    (1000, 5000),
    (1300, 7500),
    (1600, 12500),
    (1800, 18750),
    (2000, 25000),
    (2500, 37500),
    (3000, 50000),
    (float("inf"), 62500),
]

SEC_234_PRIVATE_CARS = [
    (1000, 800, 10000),
    (1199, 1500, 18000),
    (1299, 1750, 20000),
    (1499, 2500, 30000),
    (1599, 3750, 45000),
    (1999, 4500, 60000),
    (float("inf"), 10000, 120000),
]


def _lookup_slab(val, slabs):
    for upper, *rest in slabs:
        if val <= upper:
            return rest[0] if len(rest) == 1 else tuple(rest)
    return slabs[-1][1:]


def get_hpa_fee(vehicle_type, cc):
    if vehicle_type in ("motorcycle", "ev_bike"):
        return 150
    if cc <= 1000 and vehicle_type not in ("htv_ltv", "commercial", "tractor_com"):
        return 1200
    if cc <= 1800 or vehicle_type in ("htv_ltv", "commercial", "tractor_com"):
        return 9075
    return 18150  # Note: static Excise web table shows 1,850 anomaly for >1800cc


def get_sec_234_car(cc, is_filer, lump_sum=False):
    annual, ls = _lookup_slab(cc, SEC_234_PRIVATE_CARS)
    base = ls if lump_sum else annual
    return base if is_filer else base * 2


def get_provincial_reg_fee(vehicle_type, cc, value, ev_kw=100):
    if vehicle_type == "machinery":
        return 300

    if vehicle_type in ("motorcycle", "ev_bike"):
        if cc <= 70:
            base = 1000
        elif cc <= 100:
            base = 1500
        elif cc <= 125:
            base = 2000
        elif cc <= 150:
            base = 2500
        else:
            base = _r(value * 0.02)
        return _r(base * 0.05) if vehicle_type == "ev_bike" else base

    if vehicle_type in ("rickshaw", "tractor_agri", "tractor_com", "commercial"):
        return _r(value * 0.01)

    eff_cc = _r(ev_kw * 18.77) if vehicle_type == "ev_car" else cc
    if eff_cc <= 1000:
        pct = 0.01
    elif eff_cc <= 2000:
        pct = 0.02
    else:
        pct = 0.04

    base = _r(value * pct)
    return _r(base * 0.05) if vehicle_type == "ev_car" else base


def get_initial_token_and_234(vehicle_type, cc, value, is_filer, ev_kw=100, laden_weight_kg=3000, lump_sum_1000=False):
    if vehicle_type == "motorcycle":
        return {"prov_token": 1500, "sec_234": 0, "prof_tax": 0, "note": "Lifetime Token Tax"}
    if vehicle_type == "ev_bike":
        return {"prov_token": _r(1500 * 0.01), "sec_234": 0, "prof_tax": 0, "note": "99% EV Exempt (Pay 1%)"}
    if vehicle_type == "tractor_agri":
        return {"prov_token": 0, "sec_234": 0, "prof_tax": 0, "note": "Agricultural Tractor Exempt"}
    if vehicle_type == "tractor_com":
        return {"prov_token": 2600, "sec_234": 7200 if is_filer else 14400, "prof_tax": PROF_TAX_ANNUAL, "note": "Commercial Tractor Annual"}
    if vehicle_type == "rickshaw":
        return {"prov_token": 300, "sec_234": 0, "prof_tax": 0, "note": "Rickshaw Annual MVT Baseline"}
    if vehicle_type == "machinery":
        return {"prov_token": 0, "sec_234": 0, "prof_tax": 0, "note": "Specialized Machinery"}
    if vehicle_type == "commercial":
        if laden_weight_kg <= 4060:
            mvt = 1000
        elif laden_weight_kg <= 8120:
            mvt = 6600
        elif laden_weight_kg <= 12000:
            mvt = 12000
        elif laden_weight_kg <= 16000:
            mvt = 18000
        else:
            mvt = 24000
        sec234 = _r(laden_weight_kg * (2.5 if is_filer else 5.0))
        return {"prov_token": mvt, "sec_234": sec234, "prof_tax": PROF_TAX_ANNUAL, "note": f"Goods Carrier ({laden_weight_kg:,} kg)"}

    eff_cc = _r(ev_kw * 18.77) if vehicle_type == "ev_car" else cc
    is_ev = vehicle_type == "ev_car"

    if eff_cc <= 1000:
        mvt = _r(20000 * 0.01) if is_ev else 20000
        sec234 = 0 if is_ev else get_sec_234_car(eff_cc, is_filer, lump_sum=lump_sum_1000)
        return {"prov_token": mvt, "sec_234": sec234, "prof_tax": 0, "note": "Lifetime Token Tax (<=1000cc)" if not is_ev else "EV 99% Token Exemption"}

    if eff_cc <= 2000:
        if eff_cc <= 1300:
            floor = 1800
        elif eff_cc <= 1500:
            floor = 6000
        else:
            floor = 9000
        std_mvt = max(_r(value * 0.003), floor)
    else:
        floor = 12000 if eff_cc <= 2500 else 15000
        std_mvt = max(_r(value * 0.004), floor)

    mvt = _r(std_mvt * 0.01) if is_ev else std_mvt
    sec234 = 0 if is_ev else get_sec_234_car(eff_cc, is_filer, lump_sum=False)
    return {
        "prov_token": mvt,
        "sec_234": sec234,
        "prof_tax": 0 if is_ev else PROF_TAX_ANNUAL,
        "note": "EV 99% Token Exemption" if is_ev else "FY 2026-27 Annual Token + Sec 234 + Prof. Tax"
    }


def get_late_new_reg_penalty(vehicle_type, reg_fee, delay_days):
    if delay_days <= 0:
        return 0
    if vehicle_type in ("motorcycle", "ev_bike", "rickshaw"):
        return 500 if delay_days > 30 else 0
    if vehicle_type == "tractor_agri":
        if delay_days <= 180:
            return 0
        if delay_days <= 240:
            return _r(reg_fee * 1.25)
        if delay_days <= 360:
            return _r(reg_fee * 1.50)
        return _r(reg_fee * 2.00)
    # Cars, SUVs, EV cars, commercial, tractors com
    if delay_days <= 60:
        return 0
    if delay_days <= 180:
        return 2000
    return 5000


def calculate_new_registration(
    vehicle_type="car",
    cc=1300,
    value=4500000,
    is_filer=True,
    delay_days=0,
    ev_kw=100,
    ev_kwh=55,
    laden_weight_kg=3000,
    wht_231b_paid=False,
    cvt_paid=False,
    include_token=True,
    lump_sum_1000=False,
    is_leased=False,
    include_postal=False,
    include_dvrs=False,
    include_dastak=False,
    include_platform=True,
):
    _check_type(vehicle_type, REG_TYPES)
    _validate_common(vehicle_type, cc, is_filer, delay_days, ev_kw)
    _num_range(value, "value", 0, _MAX_VALUE)
    _num_range(ev_kwh, "ev_kwh", 0, 1000)
    _int_range(laden_weight_kg, "laden_weight_kg", 1, 100000)
    for _v, _l in ((wht_231b_paid, "wht_231b_paid"), (cvt_paid, "cvt_paid"),
                   (include_token, "include_token"), (lump_sum_1000, "lump_sum_1000"),
                   (is_leased, "is_leased"), (include_postal, "include_postal"),
                   (include_dvrs, "include_dvrs"), (include_dastak, "include_dastak"),
                   (include_platform, "include_platform")):
        _bool(_v, _l)
    _eff = _r(ev_kw * 18.77) if vehicle_type == "ev_car" else cc
    if lump_sum_1000 and _eff > 1000:
        raise ValueError("lump_sum_1000 only applies to vehicles up to 1000cc")
    prov_reg = get_provincial_reg_fee(vehicle_type, cc, value, ev_kw=ev_kw)
    late_penalty = get_late_new_reg_penalty(vehicle_type, prov_reg, delay_days)

    # FBR Sec 231B(1)
    if wht_231b_paid or vehicle_type in ("motorcycle", "ev_bike", "rickshaw", "tractor_agri", "tractor_com", "commercial", "machinery"):
        sec_231b = 0
    elif vehicle_type == "ev_car":
        if value < 5000000:
            sec_231b = 0
        else:
            sec_231b = _r(value * (0.03 if is_filer else 0.09))
    else:
        rate = _lookup_slab(cc, SEC_231B1_RATES)
        if not is_filer:
            rate *= 3
        sec_231b = _r(value * rate)

    # Federal CVT (1% if >1300cc ICE/Hybrid or EV >50 kWh)
    if cvt_paid:
        cvt = 0
    elif vehicle_type == "car" and cc > 1300:
        cvt = _r(value * 0.01)
    elif vehicle_type == "ev_car" and ev_kwh > 50:
        cvt = _r(value * 0.01)
    else:
        cvt = 0

    tok = get_initial_token_and_234(
        vehicle_type, cc, value, is_filer,
        ev_kw=ev_kw, laden_weight_kg=laden_weight_kg, lump_sum_1000=lump_sum_1000
    ) if include_token else {"prov_token": 0, "sec_234": 0, "prof_tax": 0, "note": "Excluded"}

    eff_cc = _r(ev_kw * 18.77) if vehicle_type == "ev_car" else cc
    hpa = get_hpa_fee(vehicle_type, eff_cc) if is_leased else 0
    postal = POSTAL_DELIVERY_FEE if include_postal else 0
    dvrs = (500 if vehicle_type in ("motorcycle", "ev_bike", "rickshaw") else 2000) if include_dvrs else 0
    dastak = DASTAK_DOORSTEP_FEE if include_dastak else 0
    plat = EPAY_PLATFORM_FEE if include_platform else 0

    total = (
        prov_reg + SMART_CARD_FEE + tok["prov_token"] + tok["sec_234"] + tok["prof_tax"]
        + sec_231b + cvt + late_penalty + hpa + postal + dvrs + dastak + plat
    )

    return {
        "service": "New Vehicle Registration",
        "vehicle_type": vehicle_type,
        "cc": cc,
        "value": value,
        "is_filer": is_filer,
        "provincial_reg_fee": prov_reg,
        "smart_card_fee": SMART_CARD_FEE,
        "number_plate_gov_fee": 0,
        "provincial_token_fee": tok["prov_token"],
        "sec_234_fee": tok["sec_234"],
        "prof_tax": tok["prof_tax"],
        "sec_231b_fee": sec_231b,
        "cvt_fee": cvt,
        "late_penalty": late_penalty,
        "hpa_fee": hpa,
        "postal_fee": postal,
        "dvrs_fee": dvrs,
        "dastak_fee": dastak,
        "platform_fee": plat,
        "sec_114c_warning": (not is_filer) and (value > 7000000),
        "total_fee": total,
    }


def calculate_vehicle_transfer(
    vehicle_type="car",
    cc=1300,
    is_filer=True,
    vehicle_age_years=2,
    delay_days=0,
    ev_kw=100,
    ev_value=6000000,
    include_to_form=True,
    biometric_mode="pak_id",  # 'pak_id' (0) or 'esahulat' (300)
    is_pre_reg_resale=False,
    is_leased=False,
    include_postal=False,
    include_dastak=False,
    include_platform=True,
    vehicle_value=0,
    include_cvt=False,
    include_duplicate_reg=False,
):
    _check_type(vehicle_type, TRANSFER_TYPES)
    _validate_common(vehicle_type, cc, is_filer, delay_days, ev_kw)
    _int_range(vehicle_age_years, "vehicle_age_years", 0, 100)
    _num_range(ev_value, "ev_value", 0, _MAX_VALUE)
    _num_range(vehicle_value, "vehicle_value", 0, _MAX_VALUE)
    if biometric_mode not in ("pak_id", "esahulat"):
        raise ValueError("biometric_mode must be 'pak_id' or 'esahulat'")
    for _v, _l in ((include_to_form, "include_to_form"), (is_pre_reg_resale, "is_pre_reg_resale"),
                   (is_leased, "is_leased"), (include_postal, "include_postal"),
                   (include_dastak, "include_dastak"), (include_platform, "include_platform"),
                   (include_cvt, "include_cvt"), (include_duplicate_reg, "include_duplicate_reg")):
        _bool(_v, _l)
    if is_pre_reg_resale and vehicle_age_years >= 1:
        raise ValueError("pre-registration resale cannot have a vehicle age of 1+ years")
    eff_cc = _r(ev_kw * 18.77) if vehicle_type == "ev_car" else cc

    # 1. Provincial Transfer Fee
    if vehicle_type in ("motorcycle", "ev_bike"):
        prov_transfer = 910
    elif vehicle_type in ("htv_ltv", "commercial", "tractor_agri", "tractor_com"):
        prov_transfer = 9075
    elif vehicle_type == "rickshaw" or eff_cc <= 1000:
        prov_transfer = 4540
    elif eff_cc <= 1800:
        prov_transfer = 9075
    else:
        prov_transfer = 18150

    # 2. Lifetime Token Tax Re-Application (within 10 years for bikes and <=1000cc cars)
    ltt_transfer = 0
    if vehicle_age_years < 10:
        factor_10 = max(0.0, 1.0 - 0.10 * vehicle_age_years)
        if vehicle_type == "motorcycle":
            ltt_transfer = _r(1500 * factor_10)
        elif vehicle_type == "car" and eff_cc <= 1000:
            ltt_transfer = _r(20000 * factor_10)

    # 3. Federal Sec 231B(2) Used Transfer WHT (tapers 10%/yr, PKR 0 after 5 years)
    if vehicle_type in ("motorcycle", "ev_bike", "rickshaw", "htv_ltv", "commercial", "tractor_agri", "tractor_com"):
        sec_231b = 0
    elif is_pre_reg_resale:
        if eff_cc <= 1000:
            base_pre = 100000
        elif eff_cc <= 2000:
            base_pre = 200000
        else:
            base_pre = 400000
        sec_231b = base_pre if is_filer else base_pre * 3
    elif vehicle_age_years >= 5:
        sec_231b = 0
    else:
        if vehicle_type == "ev_car":
            base_wht = 20000 if ev_value >= 5000000 else 0
        else:
            base_wht = _lookup_slab(cc, SEC_231B2_BASE)
        if not is_filer:
            base_wht *= 3
        taper = max(0.0, 1.0 - 0.10 * vehicle_age_years)
        sec_231b = _r(base_wht * taper)

    # 4. Rule 47(3) Late Ownership Transfer Penalty (>30 days)
    if delay_days <= 30:
        late_penalty = 0
    elif vehicle_type in ("motorcycle", "ev_bike"):
        if delay_days <= 60:
            late_penalty = 1000
        elif delay_days <= 90:
            late_penalty = 2000
        else:
            late_penalty = 4000
    else:
        if delay_days <= 60:
            late_penalty = 10000
        elif delay_days <= 90:
            late_penalty = 20000
        else:
            late_penalty = 30000

    # 5. CVT on transfer (car >1300cc only, opt-in): 1% of depreciated
    # value. Depreciation method UNVERIFIED - straight 10%/year of age,
    # floored at 0, is assumed and labelled in the result warnings.
    cvt = 0
    if include_cvt and vehicle_type == "car" and cc > 1300:
        depreciated = vehicle_value * max(0.0, 1.0 - 0.10 * vehicle_age_years)
        cvt = _r(depreciated * 0.01)
    duplicate_reg = DUPLICATE_REG_CERT_FEE if include_duplicate_reg else 0
    to_form = TO_FORM_FEE if include_to_form else 0
    biometric = ESAHULAT_BIOMETRIC_BOTH if biometric_mode == "esahulat" else 0
    hpa = get_hpa_fee(vehicle_type, eff_cc) if is_leased else 0
    postal = POSTAL_DELIVERY_FEE if include_postal else 0
    dastak = DASTAK_DOORSTEP_FEE if include_dastak else 0
    plat = EPAY_PLATFORM_FEE if include_platform else 0

    total = (
        prov_transfer + SMART_CARD_FEE + to_form + ltt_transfer + sec_231b
        + cvt + duplicate_reg + late_penalty + biometric + hpa + postal + dastak + plat
    )
    warnings = []
    if late_penalty:
        warnings.append("Late-transfer fine is UNVERIFIED (secondary source, "
                        "Oct 2025; no official table found) - confirm before paying.")
    if cvt:
        warnings.append("Transfer CVT depreciation method is UNVERIFIED "
                        "(1% of value depreciated 10%/year assumed).")

    return {
        "service": "Vehicle Ownership Transfer",
        "vehicle_type": vehicle_type,
        "cc": cc,
        "is_filer": is_filer,
        "vehicle_age_years": vehicle_age_years,
        "provincial_transfer_fee": prov_transfer,
        "smart_card_fee": SMART_CARD_FEE,
        "to_form_fee": to_form,
        "ltt_transfer_fee": ltt_transfer,
        "sec_231b_fee": sec_231b,
        "cvt_fee": cvt,
        "duplicate_reg_fee": duplicate_reg,
        "late_penalty": late_penalty,
        "late_penalty_unverified": bool(late_penalty),
        "biometric_fee": biometric,
        "hpa_fee": hpa,
        "postal_fee": postal,
        "dastak_fee": dastak,
        "platform_fee": plat,
        "warnings": warnings,
        "total_fee": total,
    }


def calculate_token_renewal(
    vehicle_type="car",
    cc=1300,
    value=0,
    is_filer=True,
    years_due=1,
    lifetime_unpaid=False,
    apply_rebate=False,
    include_dastak=False,
    include_platform=True,
):
    """Annual token-tax renewal for motorcycle / car (bike+car only).

    Motorcycle and car <=1000cc pay lifetime token once: renewal is Rs. 0
    unless that lifetime amount was never paid (lifetime_unpaid=True charges
    the base once). Car >1000cc: annual token 0.3% of invoice value
    (1001-2000cc) or 0.4% (>2000cc), plus income tax by cc (non-filer 3x)
    and Rs. 200 professional tax, per year due. Optional 10% rebate applies
    to one year's token only (paid by 31 Aug). Platform Rs. 15 is
    unverified for vehicles (15 vs 19 reported)."""
    _check_type(vehicle_type, ("car", "motorcycle"))
    _bool(is_filer, "is_filer")
    _int_range(cc, "cc", 1, 10000)
    _num_range(value, "value", 0, _MAX_VALUE)
    _int_range(years_due, "years_due", 1, 30)
    for _v, _l in ((lifetime_unpaid, "lifetime_unpaid"), (apply_rebate, "apply_rebate"),
                   (include_dastak, "include_dastak"), (include_platform, "include_platform")):
        _bool(_v, _l)
    lifetime = vehicle_type == "motorcycle" or cc <= 1000
    dastak = DASTAK_DOORSTEP_FEE if include_dastak else 0
    plat = EPAY_PLATFORM_FEE if include_platform else 0
    warnings = []
    if lifetime:
        base = 1500 if vehicle_type == "motorcycle" else 20000
        token = base if lifetime_unpaid else 0
        if not lifetime_unpaid:
            plat = 0  # nothing due = no transaction/platform fee
        if apply_rebate:
            warnings.append("10% early-payment rebate does not apply to lifetime token.")
        return {
            "service": "Token Tax Renewal", "vehicle_type": vehicle_type, "cc": cc,
            "is_filer": is_filer, "years_due": years_due, "lifetime": True,
            "lifetime_unpaid": lifetime_unpaid,
            "token_fee": token, "token_per_year": 0, "income_tax": 0,
            "income_tax_per_year": 0, "prof_tax": 0, "rebate_fee": 0,
            "dastak_fee": dastak, "platform_fee": plat,
            "note": ("Lifetime token not yet paid: one-time base charged."
                     if lifetime_unpaid else
                     "Lifetime token already applies: no annual renewal due (Rs. 0) "
                     "unless the lifetime amount was never paid."),
            "warnings": warnings,
            "total_fee": token + dastak + plat,
        }
    if value <= 0:
        raise ValueError("value (invoice value) is required for cars over 1000cc")
    token_year = _r(value * (0.003 if cc <= 2000 else 0.004))
    income_year = _lookup_slab(cc, TOKEN_INCOME_TAX_FILER)
    if not is_filer:
        income_year *= 3
    token = token_year * years_due
    income = income_year * years_due
    prof = PROF_TAX_ANNUAL * years_due
    rebate = _r(token_year * 0.10) if apply_rebate else 0
    if apply_rebate and years_due > 1:
        warnings.append("Rebate applied to one year's token only (paid by 31 Aug).")
    return {
        "service": "Token Tax Renewal", "vehicle_type": vehicle_type, "cc": cc,
        "is_filer": is_filer, "years_due": years_due, "lifetime": False,
        "lifetime_unpaid": False,
        "token_fee": token, "token_per_year": token_year,
        "income_tax": income, "income_tax_per_year": income_year,
        "prof_tax": prof, "rebate_fee": -rebate,
        "dastak_fee": dastak, "platform_fee": plat,
        "note": "Annual token + income tax + professional tax per year due. "
                "10% token rebate if paid by 31 Aug (tick rebate to apply).",
        "warnings": warnings,
        "total_fee": token + income + prof - rebate + dastak + plat,
    }
