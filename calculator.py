#!/usr/bin/env python3
"""
DLIMS & Dastak Punjab Driving License Renewal Fee Calculator
Accurate renewal and international renewal fee calculation based on Issue/Expiry dates,
duration (1 to 5 years), Rs. 950 Dastak Doorstep Facilitator, and Rs. 480 Courier delivery.

Late fine ACCUMULATES (it is not capped at 250%):
    fine = full_calendar_years_overdue x 250% of annual fee
         + remainder band (days after the last expiry anniversary):
             0-30 days = 0, 31-90 days = 50%, 91 days-<1 year = 100%.
The first 30 days after expiry (and after each anniversary) add no remainder
fine. System/platform fee defaults to Rs. 0 (see --system-fee): Dastak
listings report a Rs. 15 platform fee for licence services, but the official
calculation this model was verified against showed system fee Rs. 0, so the
15 is opt-in only, never hardcoded.
"""

import datetime
import json
import os
import sys

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dlims_fee_data.json")

# Single source of truth: dlims_fee_data.json ("base_categories"/"fees").
# Do NOT hardcode rates here or in index.html; edit the JSON only.
def _load_data():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)

_DATA = _load_data()
SOURCE_URL = _DATA.get("source_url", "")
SOURCE_RETRIEVED = _DATA.get("source_retrieved", "unknown")
DISCLAIMER = _DATA.get("disclaimer", "")

def _pct(rate, pct):
    # Round half up, matching JS Math.round (Python round() is banker's).
    return int(rate * pct / 100 + 0.5)

def _entry(name, rate):
    return {"name": name, "rate_1yr": rate, "fine_50": _pct(rate, 50),
            "fine_100": rate, "fine_250": _pct(rate, 250)}

_BASE = _DATA["base_categories"]  # key -> [display, rate, name_ur, commercial]
RATES = {k.lower(): _entry(v[0], v[1]) for k, v in _BASE.items()}
# Common preset combinations (highest-category rule, derived from base rates)
for _combo in (["M/Cycle", "Car/Jeep"], ["M/Cycle", "LTV"], ["M/Cycle", "HTV"],
               ["M/Cycle", "PSV"], ["LTV", "PSV"], ["HTV", "PSV"],
               ["M/Cycle", "Rickshaw"], ["M/Cycle", "Tractor Agri"]):
    _key = "+".join(_combo)
    RATES[_key.lower()] = _entry(" + ".join(_BASE[c][0] for c in _combo),
                                 max(_BASE[c][1] for c in _combo))
RATES["m/cycle+ltv+trac com"] = _entry("Motorcycle + LTV + Tractor Com",
                                       max(_BASE["M/Cycle"][1], _BASE["LTV"][1], _BASE["Tractor Commercial"][1]))
BASE_CATEGORY_RATES = {}
for _k, _v in _BASE.items():
    BASE_CATEGORY_RATES[_k.lower().replace(" ", "")] = (_v[0], _v[1])
for _alias, _target in _DATA.get("category_aliases", {}).items():
    if _target in _BASE:
        BASE_CATEGORY_RATES[_alias.replace(" ", "")] = (_BASE[_target][0], _BASE[_target][1])

def resolve_category(category):
    """Resolve an exact DLIMS category or any '+'-separated combination using the highest-rate rule."""
    clean_cat = category.lower().replace(" ", "")
    for k, v in RATES.items():
        if k.replace(" ", "") == clean_cat:
            return v

    if "+" in clean_cat:
        parts = clean_cat.split("+")
        resolved_parts = []
        for part in parts:
            if part not in BASE_CATEGORY_RATES:
                # Never silently drop an unknown part: that would undercharge.
                raise ValueError(
                    f"Unknown category part {part!r} in {category!r}. "
                    f"Known parts: {sorted(BASE_CATEGORY_RATES)}")
            resolved_parts.append(BASE_CATEGORY_RATES[part])
        max_rate = max(rate for _, rate in resolved_parts)
        entry = _entry(" + ".join(label for label, _ in resolved_parts), max_rate)
        return entry

    raise ValueError(f"Unknown category: {category!r}. Known: {sorted(RATES)}")

COURIER_FEE = _DATA["fees"]["courier"]
FACILITATOR_FEE = _DATA["fees"]["facilitator_dastak"]
# System/platform fee: default Rs. 0. Dastak listings report Rs. 15, but the
# verified official calculation showed Rs. 0; pass system_fee=15 explicitly
# if your channel charges it. PLATFORM_FEE is a backwards-compatible alias.
SYSTEM_FEE = _DATA["fees"].get("system", _DATA["fees"].get("platform", 0))
PLATFORM_FEE = SYSTEM_FEE

# Expiries before this date fall under the pre-2024 fine regime, which this
# calculator does NOT model (see README). Results carry a warning instead.
PRE_2024_REGIME_CUTOFF = datetime.date(2024, 1, 16)
PRE_2024_WARNING = ("Expiry is before 2024-01-16: the older fine regime may "
                    "apply and is NOT modelled here; the fine shown uses the "
                    "current accumulating formula and may be wrong.")

def _parse_date(value, label):
    if value is None or isinstance(value, datetime.date):
        return value
    try:
        return datetime.datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"Invalid {label} date {value!r}; expected YYYY-MM-DD")

def _anniversary(expiry, years):
    """Expiry anniversary `years` later. Feb 29 -> Feb 28 in non-leap years
    (chosen convention, documented + tested; the alternative Mar 1 would
    shift the full-year boundary by one day)."""
    try:
        return expiry.replace(year=expiry.year + years)
    except ValueError:  # Feb 29 in a non-leap year
        return expiry.replace(year=expiry.year + years, day=28)

def overdue_split(expiry, as_of):
    """(full calendar years overdue, remainder days after last anniversary)."""
    if as_of <= expiry:
        return 0, (as_of - expiry).days
    full = as_of.year - expiry.year
    if _anniversary(expiry, full) > as_of:
        full -= 1
    remainder = (as_of - _anniversary(expiry, full)).days
    return full, remainder

def get_fine_from_expiry_date(expiry_date_str, category_info, as_of=None):
    """Accumulating late fine as of `as_of` (date or YYYY-MM-DD; default today).

    fine = full_years x 250% + remainder band (0-30d: 0, 31-90d: 50%,
    91d-<1y: 100% of the annual fee). Boundary inclusivity follows the
    day-band evidence (30d exempt, 31-90d, 91d+); official sources do not
    state exact boundaries, so verify near a boundary.
    """
    if not expiry_date_str:
        return 0, "No Expiry Date Specified (0% Fine)"
    expiry = _parse_date(expiry_date_str, "expiry")
    today = _parse_date(as_of, "as_of") or datetime.date.today()
    diff_days = (today - expiry).days
    if diff_days <= 0:
        return 0, f"Valid / Active ({abs(diff_days)} days remaining)"
    full_years, remainder = overdue_split(expiry, today)
    if remainder <= 30:
        band_pct, band_amount = 0, 0
    elif remainder <= 90:
        band_pct, band_amount = 50, category_info["fine_50"]
    else:
        band_pct, band_amount = 100, category_info["fine_100"]
    fine = full_years * category_info["fine_250"] + band_amount
    total_pct = full_years * 250 + band_pct
    if full_years == 0 and band_pct == 0:
        desc = f"Within 30-Day Grace Period (Expired {diff_days} days ago, no fine)"
    else:
        desc = (f"Expired {diff_days} days ago: {full_years} full year(s) overdue "
                f"x 250% (Rs. {category_info['fine_250']:,} each) + {remainder} "
                f"remainder day(s) at {band_pct}% (Rs. {band_amount:,}) "
                f"= {total_pct}% Fine (Rs. {fine:,})")
    return fine, desc

def calculate_renewal(
    service="regular", # 'regular' or 'international'
    category="Car/Jeep",
    issue_date=None,
    expiry_date=None,
    years=5,
    include_facilitator=True,
    include_courier=True,
    include_platform=None,
    system_fee=None,
    as_of=None
):
    if not isinstance(service, str) or service.strip().lower() not in ("regular", "international"):
        raise ValueError(f"Unknown service {service!r}; expected 'regular' or 'international'")
    service = service.strip().lower()
    matched = resolve_category(category)

    # Validate years: 1 to 5 for regular, 1 to 3 for international
    if service == "international" and years > 3:
        years = 3
    if years < 1:
        years = 1
    if years > 5:
        years = 5

    base_fee = matched["rate_1yr"] * years
    fine_amount, fine_desc = get_fine_from_expiry_date(expiry_date, matched, as_of=as_of)
    fac_fee = FACILITATOR_FEE if include_facilitator else 0
    cour_fee = COURIER_FEE if include_courier else 0
    # Explicit system_fee wins; include_platform=False forces 0 (legacy flag);
    # otherwise the JSON default (Rs. 0) applies.
    if system_fee is not None:
        plat_fee = system_fee
    elif include_platform is False:
        plat_fee = 0
    else:
        plat_fee = SYSTEM_FEE
    if not isinstance(plat_fee, int) or isinstance(plat_fee, bool) or plat_fee < 0:
        raise ValueError(f"system_fee must be a non-negative integer, got {plat_fee!r}")
    warnings = []
    parsed_expiry = _parse_date(expiry_date, "expiry") if expiry_date else None
    if parsed_expiry is not None and parsed_expiry < PRE_2024_REGIME_CUTOFF:
        warnings.append(PRE_2024_WARNING)

    total = base_fee + fine_amount + fac_fee + cour_fee + plat_fee

    return {
        "service": "Regular License Renewal" if service == "regular" else "International License Renewal",
        "category": matched["name"],
        "rate_per_annum": matched["rate_1yr"],
        "years": years,
        "base_license_fee": base_fee,
        "issue_date": issue_date,
        "expiry_date": expiry_date,
        "fine_amount": fine_amount,
        "fine_status": fine_desc,
        "facilitator_fee": fac_fee,
        "courier_fee": cour_fee,
        "system_fee": plat_fee,
        "platform_fee": plat_fee,
        "as_of": (_parse_date(as_of, "as_of") or datetime.date.today()).isoformat(),
        "warnings": warnings,
        "total_fee": total
    }

def calculate_all_years_quote(
    service="regular",
    category="Car/Jeep",
    issue_date=None,
    expiry_date=None,
    include_facilitator=True,
    include_courier=True,
    include_platform=None,
    system_fee=None,
    as_of=None
):
    if not isinstance(service, str) or service.strip().lower() not in ("regular", "international"):
        raise ValueError(f"Unknown service {service!r}; expected 'regular' or 'international'")
    service = service.strip().lower()
    max_years = 3 if service == "international" else 5
    breakdown = []
    first_res = None
    for y in range(1, max_years + 1):
        res = calculate_renewal(
            service=service,
            category=category,
            issue_date=issue_date,
            expiry_date=expiry_date,
            years=y,
            include_facilitator=include_facilitator,
            include_courier=include_courier,
            include_platform=include_platform,
            system_fee=system_fee,
            as_of=as_of
        )
        if first_res is None:
            first_res = res
        breakdown.append({
            "years": y,
            "base_license_fee": res["base_license_fee"],
            "total_fee": res["total_fee"]
        })

    return {
        "service": first_res["service"],
        "category": first_res["category"],
        "rate_per_annum": first_res["rate_per_annum"],
        "issue_date": issue_date,
        "expiry_date": expiry_date,
        "fine_amount": first_res["fine_amount"],
        "fine_status": first_res["fine_status"],
        "facilitator_fee": first_res["facilitator_fee"],
        "courier_fee": first_res["courier_fee"],
        "system_fee": first_res["system_fee"],
        "platform_fee": first_res["platform_fee"],
        "as_of": first_res["as_of"],
        "warnings": first_res["warnings"],
        "years_breakdown": breakdown
    }

def format_citizen_quote(quote_data, is_urdu=False):
    if is_urdu:
        lines = [
            "*پنجاب ڈرائیونگ لائسنس تجدید - غیر سرکاری تخمینہ (ادائیگی سے پہلے تصدیق کریں)*",
            f"🚗 کیٹیگری: {quote_data['category']}",
            f"📅 صورتحال: {quote_data['fine_status']}",
            f"✅ شامل اخراجات: دستک ({quote_data['facilitator_fee']} روپے) | کوریئر ({quote_data['courier_fee']} روپے) | سسٹم ({quote_data['system_fee']} روپے)",
            "",
            "*کل واجب الادا رقم سال کے حساب سے:*"
        ]
        for item in quote_data["years_breakdown"]:
            best = " (⭐ تجویز کردہ)" if item["years"] == len(quote_data["years_breakdown"]) else ""
            lines.append(f"• {item['years']} سال: Rs. {item['total_fee']:,} روپے{best}")
        lines.extend([
            "",
            "💳 ادائیگی: جاز کیش، ایزی پیسہ یا موبائل بینکنگ میں 17 ہندسوں کے PSID سے کریں۔",
            "غیر سرکاری تخمینہ • DLIMS / دستک سے تصدیق کریں"
        ])
    else:
        lines = [
            "*PUNJAB DRIVING LICENSE RENEWAL - UNOFFICIAL ESTIMATE (verify before paying)*",
            f"🚗 Category: {quote_data['category']}",
            f"📅 Status: {quote_data['fine_status']}",
            f"✅ Included: Dastak (Rs. {quote_data['facilitator_fee']}) | Courier (Rs. {quote_data['courier_fee']}) | System (Rs. {quote_data['system_fee']})",
            "",
            "*TOTAL PAYABLE BY DURATION:*"
        ]
        for item in quote_data["years_breakdown"]:
            best = " (⭐ Recommended - Best Value)" if item["years"] == len(quote_data["years_breakdown"]) else ""
            lines.append(f"• {item['years']} Year{'s' if item['years'] > 1 else ''}:  Rs. {item['total_fee']:,}{best}")
        lines.extend([
            "",
            "💳 Pay via 17-digit PSID on JazzCash, EasyPaisa, or 1Bill Mobile Banking.",
            "Unofficial estimate - verify on DLIMS Punjab / Dastak before paying"
        ])
    return "\n".join(lines)

def print_renewal_slip(result):
    print("=" * 60)
    print("   UNOFFICIAL DLIMS / DASTAK FEE ESTIMATE (VERIFY)   ")
    print("           DRIVING LICENSE RENEWAL SLIP             ")
    print("=" * 60)
    print(f" Service:            {result['service']}")
    print(f" Vehicle Category:   {result['category']}")
    print(f" Renewal Duration:   {result['years']} Year(s)")
    if result.get("issue_date"):
        print(f" License Issue Date: {result['issue_date']}")
    if result.get("expiry_date"):
        print(f" License Expiry Date:{result['expiry_date']}")
        print(f" Expiry Status:      {result['fine_status']}")
    print("-" * 60)
    print(f" Base Government Fee ({result['rate_per_annum']} × {result['years']}y): Rs. {result['base_license_fee']:,}")
    if result['fine_amount'] > 0:
        print(f" Late Renewal Penalty:                 Rs. {result['fine_amount']:,}")
    print(f" Dastak Doorstep Facilitator Fee:       Rs. {result['facilitator_fee']:,}")
    print(f" Smart Card Courier Delivery Fee:       Rs. {result['courier_fee']:,}")
    print(f" System / Platform Fee:                 Rs. {result['system_fee']:,}")
    print("-" * 60)
    print(f" TOTAL AMOUNT PAYABLE:                  Rs. {result['total_fee']:,} PKR")
    for warning in result.get("warnings", []):
        print(f" WARNING: {warning}")
    print(" Unofficial estimate - verify before paying.")
    print("=" * 60)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Punjab License Renewal Calculator")
    parser.add_argument("--service", choices=["regular", "international"], default="regular", help="regular or international renewal")
    parser.add_argument("--cat", default="Car/Jeep", help="Vehicle category")
    parser.add_argument("--issue", default="2021-11-17", help="Issue date YYYY-MM-DD")
    parser.add_argument("--expiry", default="2026-11-17", help="Expiry date YYYY-MM-DD")
    parser.add_argument("--years", type=int, default=5, choices=[1, 2, 3, 4, 5], help="Renewal duration in years")
    parser.add_argument("--no-facilitator", action="store_true", help="Exclude Rs. 950 facilitator")
    parser.add_argument("--no-courier", action="store_true", help="Exclude Rs. 480 courier")
    parser.add_argument("--system-fee", type=int, default=None,
                        help="System/platform fee in Rs. (default 0; Dastak listings report 15 - "
                             "pass --system-fee 15 if your channel charges it)")
    parser.add_argument("--today", "--as-of", dest="as_of", default=None,
                        help="Calculation date YYYY-MM-DD (default: today); use for reproducible quotes")

    parser.add_argument("--all-years", action="store_true", help="Generate 1-5 years quote for citizens")

    args = parser.parse_args()
    if args.all_years:
        quote = calculate_all_years_quote(
            service=args.service,
            category=args.cat,
            issue_date=args.issue,
            expiry_date=args.expiry,
            include_facilitator=not args.no_facilitator,
            include_courier=not args.no_courier,
            system_fee=args.system_fee,
            as_of=args.as_of
        )
        print(format_citizen_quote(quote))
        for warning in quote.get("warnings", []):
            print(f"WARNING: {warning}")
    else:
        res = calculate_renewal(
            service=args.service,
            category=args.cat,
            issue_date=args.issue,
            expiry_date=args.expiry,
            years=args.years,
            include_facilitator=not args.no_facilitator,
            include_courier=not args.no_courier,
            system_fee=args.system_fee,
            as_of=args.as_of
        )
        print_renewal_slip(res)
