#!/usr/bin/env python3
"""
Unofficial Punjab driving-licence renewal fee estimator (DLIMS rates).

Late fine ACCUMULATES (not capped at 250%):
    fine = full_calendar_years_overdue x 250% of annual fee
         + remainder band (days after the last expiry anniversary):
             0-30 days = 0, 31-90 days = 50%, 91 days-<1 year = 100%.
Transaction/system fee of Rs. 15 is included by default in every estimate
(owner instruction; the verified official calculation showed system fee 0,
so the estimate is official + Rs. 15 unless system_fee=0 is passed). Facilitator
Rs. 950 is the Dastak doorstep charge only. If the original licence is
lost/damaged, the official duplicate fee is added (include_duplicate=True).
Unofficial estimate - verify on DLIMS/Dastak before paying.
"""

import datetime
import json
import os
import re

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dlims_fee_data.json")


def _load_data():
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Cannot load fee data file dlims_fee_data.json: {e}") from e
    for key in ("base_categories", "fees", "duplicate_license"):
        if key not in data:
            raise RuntimeError(f"dlims_fee_data.json is missing required key {key!r}")
    for name, v in data["base_categories"].items():
        if not (isinstance(v, list) and len(v) >= 2 and isinstance(v[1], int)
                and not isinstance(v[1], bool) and v[1] >= 0):
            raise RuntimeError(f"dlims_fee_data.json base_categories[{name!r}] is malformed")
    return data


_DATA = _load_data()
SOURCE_URL = _DATA.get("source_url", "")
SOURCE_RETRIEVED = _DATA.get("source_retrieved", "unknown")
RATES_VERIFIED = _DATA.get("rates_verified", SOURCE_RETRIEVED)
DISCLAIMER = _DATA.get("disclaimer", "")


def _pct(rate, pct):
    # Round half up, matching JS Math.round (Python round() is banker's).
    return int(rate * pct / 100 + 0.5)


def _entry(name, rate, parts=None):
    return {"name": name, "rate_1yr": rate, "fine_50": _pct(rate, 50),
            "fine_100": rate, "fine_250": _pct(rate, 250), "parts": parts or []}


_BASE = _DATA["base_categories"]  # key -> [display, rate, name_ur, commercial]
RATES = {k.lower(): _entry(v[0], v[1], [k]) for k, v in _BASE.items()}
for _combo in (["M/Cycle", "Car/Jeep"], ["M/Cycle", "LTV"], ["M/Cycle", "HTV"],
               ["M/Cycle", "PSV"], ["LTV", "PSV"], ["HTV", "PSV"],
               ["M/Cycle", "Rickshaw"], ["M/Cycle", "Tractor Agri"]):
    _key = "+".join(_combo)
    RATES[_key.lower()] = _entry(" + ".join(_BASE[c][0] for c in _combo),
                                 max(_BASE[c][1] for c in _combo), list(_combo))
RATES["m/cycle+ltv+trac com"] = _entry(
    "Motorcycle + LTV + Tractor Com",
    max(_BASE["M/Cycle"][1], _BASE["LTV"][1], _BASE["Tractor Commercial"][1]),
    ["M/Cycle", "LTV", "Tractor Commercial"])

# normalized part -> canonical base key (aliases included, case-insensitive)
_PARTS = {}
for _k in _BASE:
    _PARTS[_k.lower().replace(" ", "")] = _k
for _alias, _target in _DATA.get("category_aliases", {}).items():
    if _target in _BASE:
        _PARTS[_alias.lower().replace(" ", "")] = _target
# extra aliases kept in parity with index.html
for _alias, _target in {"motorcar": "Car/Jeep", "jeep": "Car/Jeep",
                        "m/cycle": "M/Cycle", "tractoragriculture": "Tractor Agri",
                        "agricultureother": "Agriculture"}.items():
    _PARTS.setdefault(_alias, _target)


def resolve_category(category):
    """Resolve a category or '+' combination (highest-rate rule).

    Strict: category must be a non-empty string; unknown/empty parts raise
    ValueError (never silently dropped); duplicate parts are de-duplicated.
    """
    if not isinstance(category, str) or not category.strip():
        raise ValueError("category is required and must be a non-empty string")
    raw_parts = category.split("+")
    parts = []
    for raw in raw_parts:
        key = raw.strip().lower().replace(" ", "")
        if not key:
            raise ValueError("category contains an empty part")
        if key not in _PARTS:
            raise ValueError("unknown category part; use a DLIMS category name "
                             "(e.g. M/Cycle, Car/Jeep, LTV, HTV) joined with '+'")
        canon = _PARTS[key]
        if canon not in parts:
            parts.append(canon)
    rate = max(_BASE[p][1] for p in parts)
    return _entry(" + ".join(_BASE[p][0] for p in parts), rate, parts)


def duplicate_fee_for(parts):
    """Official duplicate-licence fee for resolved canonical parts.

    Exact DLIMS duplicate-table rows first; unlisted combinations are
    extrapolated as Rs. 200 (every listed combination is 200) and standalone
    PSV (no printed row) as 200. Courier is NOT included here.
    """
    norm = "+".join(sorted(p.lower().replace(" ", "") for p in parts))
    for row in _DATA["duplicate_license"]:
        row_parts = []
        for raw in row["category"].split("+"):
            key = raw.strip().lower().replace(" ", "")
            row_parts.append(_PARTS.get(key, key))
        if "+".join(sorted(p.lower().replace(" ", "") for p in row_parts)) == norm:
            return row["duplicate_fee"]
    if len(parts) > 1:
        return 200
    return 200  # standalone PSV: no printed row, extrapolated (documented)


COURIER_FEE = _DATA["fees"]["courier"]
FACILITATOR_FEE = _DATA["fees"]["facilitator_dastak"]
SYSTEM_FEE = _DATA["fees"].get("system", _DATA["fees"].get("platform", 0))
PLATFORM_FEE = SYSTEM_FEE

PRE_2024_REGIME_CUTOFF = datetime.date(2024, 1, 16)
PRE_2024_WARNING = ("Expiry is before 2024-01-16: the older fine regime may apply, "
                    "so this total may NOT apply. It is shown only as an estimate "
                    "using the current formula - confirm at the licensing office "
                    "before paying.")
INTERNATIONAL_WARNING = ("International renewal: no official late-fine table was "
                         "found, so the fine shown uses the regular-licence model "
                         "and is UNVERIFIED - confirm before paying.")
RETEST_WARNING = ("Expired more than 3 years ago: a driving re-test and/or medical "
                  "certificate may be required before renewal (centre visit may "
                  "be needed); any test fee is not included.")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_date(value, label, required=False):
    if value is None:
        if required:
            raise ValueError(f"{label} date is required (YYYY-MM-DD)")
        return None
    if isinstance(value, datetime.datetime) or isinstance(value, bool) \
            or not isinstance(value, (datetime.date, str)):
        raise ValueError(f"invalid {label} date; expected YYYY-MM-DD")
    if isinstance(value, datetime.date):
        return value
    if not _DATE_RE.match(value.strip()):
        raise ValueError(f"invalid {label} date; expected YYYY-MM-DD")
    try:
        return datetime.date.fromisoformat(value.strip())
    except ValueError:
        raise ValueError(f"invalid {label} date; expected a real YYYY-MM-DD date") from None


def _require_bool(value, label):
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be true or false")
    return value


def _anniversary(expiry, years):
    """Expiry anniversary `years` later. Feb 29 -> Feb 28 in non-leap years
    (chosen convention, documented + tested)."""
    try:
        return expiry.replace(year=expiry.year + years)
    except ValueError:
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


def _fine_detail(expiry, today, info):
    diff_days = (today - expiry).days
    if diff_days <= 0:
        return 0, f"Valid / Active ({abs(diff_days)} days remaining)", 0, 0, 0
    full_years, remainder = overdue_split(expiry, today)
    if remainder <= 30:
        band_pct, band_amount = 0, 0
    elif remainder <= 90:
        band_pct, band_amount = 50, info["fine_50"]
    else:
        band_pct, band_amount = 100, info["fine_100"]
    fine = full_years * info["fine_250"] + band_amount
    if info["rate_1yr"] == 0:
        desc = (f"Expired {diff_days} days ago. No fee or fine for this free "
                f"category (Invalid Carriage).")
    elif full_years == 0 and band_pct == 0:
        desc = f"Within 30-Day Grace Period (Expired {diff_days} days ago, no fine yet)"
    else:
        total_pct = full_years * 250 + band_pct
        desc = (f"Expired {diff_days} days ago: {full_years} full year(s) overdue "
                f"x 250% (Rs. {info['fine_250']:,} each) + {remainder} "
                f"remainder day(s) at {band_pct}% (Rs. {band_amount:,}) "
                f"= {total_pct}% Fine (Rs. {fine:,})")
    return fine, desc, full_years, remainder, band_pct


def get_fine_from_expiry_date(expiry_date_str, category_info, as_of=None):
    """Accumulating late fine as of `as_of` (default today). Expiry required."""
    expiry = _parse_date(expiry_date_str, "expiry", required=True)
    today = _parse_date(as_of, "as_of") or datetime.date.today()
    fine, desc, _, _, _ = _fine_detail(expiry, today, category_info)
    return fine, desc


def fine_increase(expiry, today, info):
    """(date, extra_amount) when the fine next grows, or (None, 0)."""
    if info["rate_1yr"] == 0:
        return None, 0
    if today <= expiry:
        return expiry + datetime.timedelta(days=31), info["fine_50"]
    full, remainder = overdue_split(expiry, today)
    base = _anniversary(expiry, full)
    if remainder <= 30:
        return base + datetime.timedelta(days=31), info["fine_50"]
    if remainder <= 90:
        return base + datetime.timedelta(days=91), info["fine_100"] - info["fine_50"]
    # next anniversary: band 100% -> 250% for the completed year
    return _anniversary(expiry, full + 1), info["fine_250"] - info["fine_100"]


def calculate_renewal(
    service="regular",
    category="Car/Jeep",
    issue_date=None,
    expiry_date=None,
    years=5,
    include_facilitator=True,
    include_courier=True,
    include_platform=None,
    system_fee=None,
    as_of=None,
    include_duplicate=False,
):
    if not isinstance(service, str) or service.strip().lower() not in ("regular", "international"):
        raise ValueError("unknown service; expected 'regular' or 'international'")
    service = service.strip().lower()
    matched = resolve_category(category)
    _require_bool(include_facilitator, "include_facilitator")
    _require_bool(include_courier, "include_courier")
    _require_bool(include_duplicate, "include_duplicate")
    if include_platform is not None:
        _require_bool(include_platform, "include_platform")

    max_years = 3 if service == "international" else 5
    if isinstance(years, bool) or not isinstance(years, int):
        raise ValueError(f"years must be a whole number 1-{max_years}")
    if not 1 <= years <= max_years:
        raise ValueError(f"years must be 1-{max_years} for {service} renewal (no silent clamping)")

    today = _parse_date(as_of, "as_of") or datetime.date.today()
    expiry = _parse_date(expiry_date, "expiry", required=True)
    issue = _parse_date(issue_date, "issue")
    warnings = []
    if issue is not None:
        if issue > today:
            raise ValueError("issue date is in the future")
        if issue >= expiry:
            raise ValueError("issue date must be before expiry date (check they are not swapped)")
        if (expiry - issue).days > 5 * 366 + 31:
            warnings.append("Issue-to-expiry span is over 5 years, which is unusual - "
                            "check both dates on the card.")

    base_fee = matched["rate_1yr"] * years
    fine_amount, fine_desc, full_years, remainder, band_pct = _fine_detail(expiry, today, matched)
    fac_fee = FACILITATOR_FEE if include_facilitator else 0
    cour_fee = COURIER_FEE if include_courier else 0
    dup_fee = duplicate_fee_for(matched["parts"]) if include_duplicate else 0
    if system_fee is not None:
        plat_fee = system_fee
    elif include_platform is False:
        plat_fee = 0
    else:
        plat_fee = SYSTEM_FEE
    if isinstance(plat_fee, bool) or not isinstance(plat_fee, int) or not 0 <= plat_fee <= 100000:
        raise ValueError("system_fee must be a whole number between 0 and 100000")

    if expiry < PRE_2024_REGIME_CUTOFF and today > expiry:
        warnings.append(PRE_2024_WARNING)
    if service == "international":
        warnings.append(INTERNATIONAL_WARNING)
    retest = today > _anniversary(expiry, 3)
    if retest:
        warnings.append(RETEST_WARNING)
    commercial = any(len(_BASE[p]) > 3 and _BASE[p][3] for p in matched["parts"])
    inc_date, inc_amount = fine_increase(expiry, today, matched)

    total = base_fee + fine_amount + fac_fee + cour_fee + plat_fee + dup_fee
    return {
        "service": "Regular License Renewal" if service == "regular" else "International License Renewal",
        "category": matched["name"],
        "category_parts": matched["parts"],
        "rate_per_annum": matched["rate_1yr"],
        "years": years,
        "base_license_fee": base_fee,
        "issue_date": issue.isoformat() if issue else None,
        "expiry_date": expiry.isoformat(),
        "fine_amount": fine_amount,
        "fine_status": fine_desc,
        "full_years_overdue": full_years,
        "remainder_days": remainder if today > expiry else 0,
        "fine_increases_on": inc_date.isoformat() if inc_date else None,
        "fine_increase_amount": inc_amount,
        "retest_required": retest,
        "medical_certificate_note": commercial,
        "duplicate_fee": dup_fee,
        "facilitator_fee": fac_fee,
        "courier_fee": cour_fee,
        "system_fee": plat_fee,
        "platform_fee": plat_fee,
        "as_of": today.isoformat(),
        "rates_verified": RATES_VERIFIED,
        "warnings": warnings,
        "total_fee": total,
    }


def calculate_duplicate(category="Car/Jeep", include_courier=True,
                        include_facilitator=False, system_fee=None):
    """Standalone duplicate licence (original lost/damaged), no renewal.

    Official DLIMS duplicate table (dlims.punjab.gov.pk/fee_structure):
    motorcycle/rickshaw/tractor-commercial Rs. 100, car/LTV Rs. 150,
    combinations/HTV etc. Rs. 200, Invalid Carriage free. Courier Rs. 480
    and the Rs. 15 transaction/system fee apply as in renewal; Dastak
    doorstep facilitator Rs. 950 is optional. Documents: CNIC, medical
    certificate (fitness, esp. age 50+), police diary report if lost."""
    matched = resolve_category(category)
    _require_bool(include_courier, "include_courier")
    _require_bool(include_facilitator, "include_facilitator")
    dup_fee = duplicate_fee_for(matched["parts"])
    cour_fee = COURIER_FEE if include_courier else 0
    fac_fee = FACILITATOR_FEE if include_facilitator else 0
    plat_fee = SYSTEM_FEE if system_fee is None else system_fee
    if isinstance(plat_fee, bool) or not isinstance(plat_fee, int) or not 0 <= plat_fee <= 100000:
        raise ValueError("system_fee must be a whole number between 0 and 100000")
    return {
        "service": "Duplicate Driving Licence",
        "category": matched["name"],
        "category_parts": matched["parts"],
        "duplicate_fee": dup_fee,
        "courier_fee": cour_fee,
        "facilitator_fee": fac_fee,
        "system_fee": plat_fee,
        "platform_fee": plat_fee,
        "rates_verified": RATES_VERIFIED,
        "documents": ["CNIC", "Medical certificate (fitness; required esp. age 50+)",
                      "Police diary report (if licence is lost)"],
        "total_fee": dup_fee + cour_fee + fac_fee + plat_fee,
    }


def calculate_all_years_quote(service="regular", category="Car/Jeep", issue_date=None,
                              expiry_date=None, include_facilitator=True,
                              include_courier=True, include_platform=None,
                              system_fee=None, as_of=None, include_duplicate=False):
    if not isinstance(service, str) or service.strip().lower() not in ("regular", "international"):
        raise ValueError("unknown service; expected 'regular' or 'international'")
    service = service.strip().lower()
    max_years = 3 if service == "international" else 5
    breakdown, first = [], None
    for y in range(1, max_years + 1):
        res = calculate_renewal(service=service, category=category, issue_date=issue_date,
                                expiry_date=expiry_date, years=y,
                                include_facilitator=include_facilitator,
                                include_courier=include_courier,
                                include_platform=include_platform, system_fee=system_fee,
                                as_of=as_of, include_duplicate=include_duplicate)
        first = first or res
        breakdown.append({"years": y, "base_license_fee": res["base_license_fee"],
                          "total_fee": res["total_fee"]})
    return {
        "service": first["service"], "category": first["category"],
        "rate_per_annum": first["rate_per_annum"],
        "issue_date": first["issue_date"], "expiry_date": first["expiry_date"],
        "fine_amount": first["fine_amount"], "fine_status": first["fine_status"],
        "fine_increases_on": first["fine_increases_on"],
        "fine_increase_amount": first["fine_increase_amount"],
        "retest_required": first["retest_required"],
        "duplicate_fee": first["duplicate_fee"],
        "facilitator_fee": first["facilitator_fee"], "courier_fee": first["courier_fee"],
        "system_fee": first["system_fee"], "platform_fee": first["platform_fee"],
        "as_of": first["as_of"], "rates_verified": first["rates_verified"],
        "warnings": first["warnings"], "years_breakdown": breakdown,
    }


_PSId_EN = ("Pay only with the PSID issued after you apply on DLIMS/Dastak/ePay - "
            "this calculator does not generate a PSID. Check the name and amount "
            "on the payment screen before confirming, and never pay a personal "
            "number or agent.")
_PSId_UR = ("ادائیگی صرف اس PSID سے کریں جو DLIMS/دستک/ePay پر درخواست کے بعد ملے — "
            "یہ کیلکولیٹر PSID نہیں بناتا۔ ادائیگی سے پہلے اسکرین پر نام اور رقم چیک کریں، "
            "اور کبھی کسی ذاتی نمبر یا ایجنٹ کو ادائیگی نہ کریں۔")


def format_citizen_quote(quote_data, is_urdu=False):
    """Minimal copy/WhatsApp quote, exactly the owner's requested format:
    category, expiry | calculated-on, status, blank line, 1-5 year totals.
    Nothing else (disclaimer lives on the page/README, not in copied text)."""
    expiry = _parse_date(quote_data["expiry_date"], "expiry", required=True)
    as_of = _parse_date(quote_data["as_of"], "as_of", required=True)
    diff = (as_of - expiry).days
    if is_urdu:
        if diff > 0:
            status = f"ختم ہوئے {diff} دن ہو گئے"
        elif diff == 0:
            status = "درست ہے (آج ختم ہو رہا ہے)"
        else:
            status = f"درست ہے ({abs(diff)} دن باقی)"
        lines = [
            f"کیٹیگری: {quote_data['category']}",
            f"ختم ہونے کی تاریخ: {quote_data['expiry_date']} | حساب کی تاریخ: {quote_data['as_of']}",
            f"صورتحال: {status}",
            "",
        ]
        for item in quote_data["years_breakdown"]:
            lines.append(f"• {item['years']} سال: Rs. {item['total_fee']:,}")
    else:
        if diff > 0:
            status = f"Expired {diff} day{'s' if diff != 1 else ''} ago"
        elif diff == 0:
            status = "Valid (expires today)"
        else:
            status = f"Valid ({abs(diff)} day{'s' if abs(diff) != 1 else ''} left)"
        lines = [
            f"Category: {quote_data['category']}",
            f"Expiry: {quote_data['expiry_date']} | Calculated on: {quote_data['as_of']}",
            f"Status: {status}",
            "",
        ]
        for item in quote_data["years_breakdown"]:
            lines.append(f"• {item['years']} Year{'s' if item['years'] > 1 else ''}: Rs. {item['total_fee']:,}")
    return "\n".join(lines)


def print_renewal_slip(result):
    print("=" * 60)
    print("   UNOFFICIAL FEE ESTIMATE (VERIFY BEFORE PAYING)    ")
    print("        DRIVING LICENSE RENEWAL - NOT A CHALLAN      ")
    print("=" * 60)
    print(f" Service:            {result['service']}")
    print(f" Vehicle Category:   {result['category']}")
    print(f" Renewal Duration:   {result['years']} Year(s)")
    print(f" Calculated on:      {result['as_of']} (rates verified {result['rates_verified']})")
    if result.get("issue_date"):
        print(f" License Issue Date: {result['issue_date']}")
    print(f" License Expiry Date:{result['expiry_date']}")
    print(f" Expiry Status:      {result['fine_status']}")
    if result.get("fine_increases_on") and result["fine_increase_amount"]:
        print(f" Fine increases by Rs. {result['fine_increase_amount']:,} on {result['fine_increases_on']}")
    print("-" * 60)
    print(f" Base Government Fee ({result['rate_per_annum']} x {result['years']}y): Rs. {result['base_license_fee']:,}")
    if result["fine_amount"] > 0:
        print(f" Late Renewal Fine:                     Rs. {result['fine_amount']:,}")
    if result.get("duplicate_fee"):
        print(f" Duplicate Fee (original lost/damaged): Rs. {result['duplicate_fee']:,}")
    print(f" Dastak Doorstep Facilitator Fee:       Rs. {result['facilitator_fee']:,}")
    print(f" Smart Card Courier Delivery Fee:       Rs. {result['courier_fee']:,}")
    print(f" Transaction / System Fee:                 Rs. {result['system_fee']:,}")
    print("-" * 60)
    print(f" TOTAL ESTIMATE:                        Rs. {result['total_fee']:,} PKR")
    for warning in result.get("warnings", []):
        print(f" WARNING: {warning}")
    print(f" {_PSId_EN}")
    print(" Unofficial estimate - verify before paying. This is not a challan.")
    print("=" * 60)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Punjab License Renewal Calculator (unofficial estimate)")
    parser.add_argument("--service", choices=["regular", "international"], default="regular")
    parser.add_argument("--cat", required=True, help="Vehicle category, e.g. 'M/Cycle+Car/Jeep'")
    parser.add_argument("--issue", default=None, help="Issue date YYYY-MM-DD (optional, validated)")
    parser.add_argument("--expiry", required=True, help="Expiry date YYYY-MM-DD")
    parser.add_argument("--years", type=int, default=5, choices=[1, 2, 3, 4, 5])
    parser.add_argument("--no-facilitator", action="store_true", help="Exclude Dastak doorstep facilitator fee")
    parser.add_argument("--no-courier", action="store_true", help="Exclude courier fee")
    parser.add_argument("--duplicate", action="store_true",
                        help="Original licence lost/damaged: add official duplicate fee")
    parser.add_argument("--system-fee", type=int, default=None,
                        help="Transaction/system fee Rs. (default 15; pass 0 to exclude it)")
    parser.add_argument("--today", "--as-of", dest="as_of", default=None,
                        help="Calculation date YYYY-MM-DD (default today)")
    parser.add_argument("--all-years", action="store_true", help="Generate all-years quote")
    args = parser.parse_args()
    try:
        if args.all_years:
            quote = calculate_all_years_quote(
                service=args.service, category=args.cat, issue_date=args.issue,
                expiry_date=args.expiry, include_facilitator=not args.no_facilitator,
                include_courier=not args.no_courier, system_fee=args.system_fee,
                as_of=args.as_of, include_duplicate=args.duplicate)
            print(format_citizen_quote(quote))
        else:
            res = calculate_renewal(
                service=args.service, category=args.cat, issue_date=args.issue,
                expiry_date=args.expiry, years=args.years,
                include_facilitator=not args.no_facilitator,
                include_courier=not args.no_courier, system_fee=args.system_fee,
                as_of=args.as_of, include_duplicate=args.duplicate)
            print_renewal_slip(res)
    except ValueError as e:
        parser.exit(2, f"error: {e}\n")
