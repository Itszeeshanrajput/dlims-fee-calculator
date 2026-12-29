# DLIMS Punjab Driving License Fee Calculator

An **unofficial** web-based fee **estimator** for Punjab driving licences (DLIMS). It is **not affiliated with the Government of Punjab or DLIMS**, and figures can be wrong or outdated — always confirm before paying. Rates were recorded from:
🔗 **https://dlims.punjab.gov.pk/fee_structure**

---

## ✨ Features

- **Few-Clicks Interaction**: Calculate fees in just 1 to 2 clicks with quick presets and an intuitive visual stepper.
- **Dedicated Renewal Fee Engine**:
  - Choose a **1 to 5 year** validity period (international: 1 to 3 years).
  - **Late Renewal Fine Calculator — the fine ACCUMULATES, it is not capped at 250%:**
    `fine = full calendar years overdue x 250% of the annual fee + remainder band`
    where the remainder is the days after the last expiry anniversary:
    - *Remainder 0–30 days*: **0** (first month exempt, including after each anniversary)
    - *Remainder 31–90 days*: **50%** of the 1-year fee
    - *Remainder 91 days to under 1 year*: **100%** of the 1-year fee
    - Each **full year** overdue adds another **250%**. Examples (car/bike+car, Rs. 1,350/yr):
      exactly 1y = Rs. 3,375; 1y+31d = Rs. 4,050 (300%); exactly 2y = Rs. 6,750 (500%);
      2y+76d = Rs. 7,425 (550%); exactly 3y = Rs. 10,125 (750%).
    - Feb 29 expiry anniversaries fall on **Feb 28** in non-leap years (chosen convention).
    - Exact boundary inclusivity is not stated on the official DLIMS page; verify near a boundary.
    - ⚠️ **Licences expired before 16 Jan 2024 may fall under the older fine regime, which is
      NOT modelled here.** The calculator warns for such expiries instead of silently applying
      the current formula.
  - **Smart Expiry Date Picker**: Pick your physical card's expiry date; the calculator automatically figures out the exact overdue days and applies the correct fine bracket.
  - **Multi-Year Comparison Matrix**: Live view of 1–5 year fees side-by-side for your selected category.
- **Implemented services** (anything else is rejected with an error, not silently approximated):
  1. 🔄 **Regular License Renewal** (1–5 years)
  2. 🌍 **International Driving Permit renewal** (1–3 years; modelled with the same annual
     rate/fine as regular — verify, the official international table has no fine column)
  - ❌ **Not implemented:** new licence, duplicate licence, learner permit, category
    endorsement. (Some recorded data for these sits unused in `dlims_fee_data.json`.)
- **All Vehicle Categories (15 Categories)**:
  - Motorcycle (M/Cycle)
  - Motor Car / Jeep
  - Motorcycle + Car / Jeep Combo
  - LTV (Light Transport Vehicle)
  - Motorcycle + LTV
  - HTV (Heavy Transport Vehicle)
  - LTV + PSV (Public Service Vehicle)
  - HTV + PSV
  - Motorcycle + PSV
  - Motorcycle + LTV + Tractor Commercial
  - Rickshaw (Three-Wheeler)
  - Tractor Commercial
  - Tractor Agriculture
  - Agriculture (Other)
  - Invalid Carriage (Free for Persons with Disabilities)
- **Postal Courier Delivery**:
  - Includes standard DLIMS **Rs. 480 courier fee** (with option to toggle off for self-collection or digital e-License).
- **Dastak facilitator / system fee**:
  - Doorstep facilitator **Rs. 950** (optional, toggleable).
  - System/platform fee defaults to **Rs. 0**: the verified official calculation showed 0,
    while Dastak listings report a Rs. 15 platform fee for licence services. It is
    channel-dependent — opt in explicitly (`--system-fee 15`) only if your channel charges it.
- **Highest Fee Category Rule**:
  - Properly applies the DLIMS rule where combined categories (e.g. Motorcycle + Car) are charged based on the highest category rate.
- **Bilingual English / Urdu (اردو)**: Full RTL support and translation for Pakistani citizens.
- **Printable summary**: fee breakdown for your own reference (not an official challan).
- **Lightweight Built-in Server & REST API**: Run locally with Python, query fees via JSON REST API.

---

## 🚀 Quick Start

### 1. Open the Web Application
You can open `index.html` directly in any web browser, or launch the built-in Python web server:

```bash
cd dlims-fee-calculator  # your clone
python3 server.py 8080
```

Then visit:
👉 **http://localhost:8080**

---

### 2. Command Line Interface (CLI)

Run calculation directly in your terminal:

```bash
# 5-year bike+car renewal, pinned calculation date (reproducible quote)
python3 calculator.py --service regular --cat "M/Cycle+Car/Jeep" --expiry 2024-10-15 --today 2026-12-30 --years 5
# -> base 6,750 + fine 7,425 + facilitator 950 + courier 480 + system 0 = Rs. 15,605

# 1-year car renewal without facilitator/courier, system fee opted in
python3 calculator.py --cat "Car/Jeep" --expiry 2026-01-01 --years 1 --no-facilitator --no-courier --system-fee 15

# 1-5 years citizen quote (--as-of is an alias of --today)
python3 calculator.py --cat "Car/Jeep" --expiry 2024-10-15 --as-of 2026-12-30 --all-years
```

---

### 3. REST API Endpoints

The web server includes an automated JSON API:

#### Calculate Fee
```http
GET /api/calculate?service=regular&cat=M/Cycle%2BCar/Jeep&years=5&expiry=2024-10-15&as_of=2026-12-30
```

Response:
```json
{
  "status": "success",
  "data": {
    "service": "Regular License Renewal",
    "category": "Motorcycle (M/Cycle) + Motor Car / Jeep",
    "rate_per_annum": 1350,
    "years": 5,
    "base_license_fee": 6750,
    "issue_date": null,
    "expiry_date": "2024-10-15",
    "fine_amount": 7425,
    "fine_status": "Expired 806 days ago: 2 full year(s) overdue x 250% (Rs. 3,375 each) + 76 remainder day(s) at 50% (Rs. 675) = 550% Fine (Rs. 7,425)",
    "facilitator_fee": 950,
    "courier_fee": 480,
    "system_fee": 0,
    "platform_fee": 0,
    "as_of": "2026-12-30",
    "warnings": [],
    "total_fee": 15605
  }
}
```

Optional API params: `facilitator`, `courier` (true/false), `system_fee` (Rs., default 0),
`as_of`/`today` (YYYY-MM-DD). Unknown `service` values (only `regular`/`international`)
and unknown category parts return HTTP 400.

#### Get Raw Fee Structure Data
```http
GET /api/rates
```

---

## 📊 Summary of Renewal Fees (DLIMS Punjab)

| Category | 1 Year Base | Courier Fee | Total 1Y (No Fine) | Remainder 31–90d (50%) | Remainder 91d–&lt;1y (100%) | Fine per Full Year Overdue (250%, accumulates) | 5 Year Total (No Fine, incl. courier, excl. facilitator) |
|---|---|---|---|---|---|---|---|
| **Motorcycle (M/Cycle)** | Rs. 450 | Rs. 480 | **Rs. 930** | Rs. 225 | Rs. 450 | Rs. 1,125 | **Rs. 2,730** |
| **Motor Car / Jeep** | Rs. 1,350 | Rs. 480 | **Rs. 1,830** | Rs. 675 | Rs. 1,350 | Rs. 3,375 | **Rs. 7,230** |
| **M/Cycle + Car/Jeep** | Rs. 1,350 | Rs. 480 | **Rs. 1,830** | Rs. 675 | Rs. 1,350 | Rs. 3,375 | **Rs. 7,230** |
| **LTV** | Rs. 1,850 | Rs. 480 | **Rs. 2,330** | Rs. 925 | Rs. 1,850 | Rs. 4,625 | **Rs. 9,730** |
| **HTV** | Rs. 1,850 | Rs. 480 | **Rs. 2,330** | Rs. 925 | Rs. 1,850 | Rs. 4,625 | **Rs. 9,730** |
| **Rickshaw** | Rs. 400 | Rs. 480 | **Rs. 880** | Rs. 200 | Rs. 400 | Rs. 1,000 | **Rs. 2,480** |
| **Tractor Commercial** | Rs. 1,400 | Rs. 480 | **Rs. 1,880** | Rs. 700 | Rs. 1,400 | Rs. 3,500 | **Rs. 7,480** |
| **Tractor Agriculture** | Rs. 950 | Rs. 480 | **Rs. 1,430** | Rs. 475 | Rs. 950 | Rs. 2,375 | **Rs. 5,230** |
| **Invalid Carriage** | Free (Rs. 0) | Rs. 480 | **Rs. 480** | Free (Rs. 0) | Free (Rs. 0) | Free (Rs. 0) | **Rs. 480** |

Notes: Tractor Agriculture — the official DLIMS page prints Rs. 980 renewal for that row,
but its fines (475/950/2,375) and total (1,430 = 950+480) are based on **Rs. 950**; this
calculator uses 950 and flags the inconsistency in `dlims_fee_data.json`. Whether new
validity runs from the old expiry or from payment/approval is not stated officially —
check the issued e-licence expiry; this calculator does not assert either.

---

## 🧪 Verification & Unit Testing

Run the included automated verification test suite:

```bash
cd dlims-fee-calculator  # your clone
python3 -m unittest discover -v
```
*(Unit tests verify the arithmetic against the recorded rate table; they cannot verify that the recorded rates still match DLIMS.)*

## Data governance

- **Single source of truth:** `dlims_fee_data.json` (`base_categories`, `fees`). `calculator.py` loads it and `index.html` fetches it; do not hardcode rates elsewhere. Serve over HTTP (`python3 server.py`) so the fetch works — opening via `file://` will show a load error instead of stale figures.
- **Source / retrieved:** `source_url` and `source_retrieved` in the JSON. The recorded rates predate 2026-12-29 with no original retrieval date, so re-verify against the source and update `source_retrieved` when you do.
- **Disclaimer:** unofficial estimator, not affiliated with Government of Punjab/DLIMS; confirm fees before paying.
- **License:** MIT — see [LICENSE](LICENSE) (no license was previously claimed; MIT added 2026-12-29).
