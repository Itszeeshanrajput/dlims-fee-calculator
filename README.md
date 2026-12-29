# Punjab Licence & Vehicle Fee Calculator (Unofficial Estimate)

An **unofficial** fee **estimator** for Punjab driving licences (DLIMS:
renewal + standalone duplicate), vehicle registration/transfer/token-tax
renewal, plus Form B / Form F print fillers and official links. **Not affiliated with the Government of Punjab
or DLIMS. This is not a challan** — always confirm the PSID amount on
DLIMS/Dastak/ePay before paying, check the name + amount on the payment
screen, and never pay a personal number or agent. This calculator does not
generate a PSID.

**Rates verified 30 Dec 2026** against https://dlims.punjab.gov.pk/fee_structure
(learner fee: CTP Lahore/Rawalpindi; Dastak facilitator: doorstep listings).
District pages publish older conflicting schedules — the DLIMS table / PSID
amount governs; do not "fix" rates from district pages.

## Licence renewal model

- Annual fee by **highest category** in any combination (Bike 450, Car/Jeep
  and Bike+Car 1,350, LTV/HTV 1,850, Rickshaw 400, Tractor Commercial 1,400,
  Tractor Agri 950, Agriculture 1,350, Invalid Carriage free). Regular 1–5
  years, international 1–3 years.
- **Late fine accumulates** (not capped at 250%):
  `fine = full calendar years overdue × 250% of annual fee + remainder band`
  (remainder after last expiry anniversary: 0–30 days = 0, 31–90 = 50%,
  91 days–<1 year = 100%). Feb 29 anniversaries fall on Feb 28.
  Example: Bike+Car, expiry 2024-10-15, calculated 2026-12-30, 5 years,
  Dastak + courier → base 6,750 + fine 7,425 + facilitator 950 + courier 480
  + transaction/system 15 = **Rs. 15,620**. (The verified official Dastak
  calculation for this case showed system fee 0 and total Rs. 15,605; the
  Rs. 15 transaction tax is added by default per owner instruction, so this
  estimate = official + Rs. 15. Pass `--system-fee 0` to match the official
  screenshot exactly.)
- **Channel fees:** Dastak doorstep facilitator Rs. 950 (doorstep only);
  Khidmat Markaz/centre Rs. 0. Courier Rs. 480 (toggleable; whether
  self-collection avoids it is unverified). A Rs. 15 transaction/system fee
  is included by default in every estimate (owner instruction; some Dastak
  listings report Rs. 15, while the verified official calculation showed
  system fee 0 — so estimates run Rs. 15 above that official total).
  Exclude it with `--system-fee 0` (CLI) / `system_fee=0` (API).
- **Original licence lost/damaged:** official duplicate fee is added
  (Rs. 100/150/200 by category) — UI toggle / CLI `--duplicate` / API
  `duplicate=true`.
- **Duplicate licence only** (no renewal): licence tab mode toggle /
  `calculate_duplicate()` / `GET /api/duplicate?cat=Car%2FJeep`. Official
  DLIMS table: motorcycle/rickshaw/tractor-commercial Rs. 100, car/LTV
  Rs. 150, combinations/HTV etc. Rs. 200, Invalid Carriage free; courier
  Rs. 480, optional Dastak Rs. 950, Rs. 15 transaction fee by default.
  Documents: CNIC, medical certificate (fitness, esp. age 50+), police
  diary report if lost.

### Known unverified (labelled in the UI, never presented as certainty)

- Tractor Agri renewal: official page prints 980, but its fines/total are
  950-based; 950 is used — verify this category before paying.
- International renewal late fine: no official fine table found; the regular
  fine model is applied and flagged unverified.
- Expiries before 16 Jan 2024 may fall under the older fine regime; the total
  shown may not apply (estimate only, strong warning shown).
- Exact fine boundaries (official bands are month-labelled), validity start
  (old expiry vs payment date), standalone PSV rate (inferred 1,850),
  duplicate fees for unlisted combinations (extrapolated 200), courier
  charged once on renewal+duplicate, re-test threshold (>3 years warned;
  test fee not included), endorsement/new/learner pricing (data recorded,
  not implemented as calculators).

## Vehicle registration / transfer / token renewal

Punjab Excise + FBR estimates (provincial fee, token/LTT, Sec. 231B, Sec. 234,
CVT, HPA, late penalties). Transfer age is **exact completed years** (the old
"5–9 years" bucket overcharged LTT). EV leased HPA uses effective cc
(kW × 18.77) in both registration and transfer. All rounding is half-up in
Python and JS. Inputs are strictly validated — empty/invalid fields show no
total instead of a guessed one. Copy/print fee rows always sum to the total.

Official (excise.punjab.gov.pk/motorvehicle_tax, checked 2026-12-30):
transfer fee motorcycle Rs. 910, car ≤1000cc Rs. 4,540, 1001–1800cc
Rs. 9,075, >1800cc Rs. 18,150; smart card Rs. 1,300; duplicate registration
certificate Rs. 500; lifetime token at transfer within 10 years
(bike base Rs. 1,500, car ≤1000cc base Rs. 20,000, −10%/year).

**Token-tax renewal** (registration tab mode / `calculate_token_renewal()` /
`GET /api/vehicle/token?type=car&cc=1300&value=4500000`): motorcycle and
car ≤1000cc pay lifetime token once — renewal is Rs. 0 unless it was never
paid (one-time base then charged). Car 1001–2000cc: annual token 0.3% of
invoice value; >2000cc: 0.4%; plus income tax by cc (filer Rs. 1,500–10,000,
non-filer 3×) and Rs. 200 professional tax, per year due. Optional 10%
token rebate if paid by 31 Aug (one year's token).

Unverified vehicle items (labelled in UI/API, never presented as certainty):
late-transfer fine bands (secondary source Oct 2025: 31–60d bike 1,000 /
car 10,000; 61–90d 2,000/20,000; 91d+ 4,000/30,000 — no official table
found), transfer CVT depreciation method (1% of value depreciated 10%/year
assumed, opt-in, car >1300cc), vehicle platform fee Rs. 15 vs 19.

## Forms & links tab

Form B (medical certificate) and Form F (vehicle registration) print
fillers — client-only, nothing is saved, stored or sent; sample layouts,
verify against the official forms (Form F field list may be incomplete).
Official .gov.pk links only (DLIMS, Excise, Traffic Police, Punjab Police,
Dastak, district services); no government PDFs are hosted. Domicile section:
documents/process with fee **unverified** (reports ~Rs. 200–550 total, so no
exact total is shown; timeline is district-dependent). Birth/death/
marriage/divorce certificates link to the official Dastak/district portals.

## Run

```bash
python3 server.py 8080        # http://127.0.0.1:8080 (HOST env to change bind)
python3 calculator.py --cat "M/Cycle+Car/Jeep" --expiry 2024-10-15 --today 2026-12-30 --years 5
python3 calculator.py --cat "Car/Jeep" --expiry 2024-10-15 --all-years --duplicate
```

Web UI: licence tab first (renewal/duplicate modes, category tiles, expiry
only, years with totals, channel choice, sticky total, WhatsApp/Copy/Print),
vehicle registration (new/token modes), transfer, and Forms & Links tabs
(no sticky total there).
English/Urdu dictionary-driven with RTL. Inputs + language saved locally
(versioned, Reset clears); shareable URL state (`?cat=&expiry=&years=&channel=`).
Serve over HTTP so the fee JSON loads; on load failure no totals are shown.

## API (strict — no silent defaults)

```http
GET /api/calculate?cat=M/Cycle%2BCar/Jeep&expiry=2024-10-15&as_of=2026-12-30&years=5
GET /api/vehicle/register?type=car&cc=1300&value=4500000&filer=true
GET /api/vehicle/transfer?type=car&cc=1300&age=2
GET /api/duplicate?cat=Car%2FJeep
GET /api/vehicle/token?type=car&cc=1300&value=4500000
GET /api/rates
```

`cat`+`expiry` are required for licence; blank/duplicate/unknown params and
non-boolean booleans return 400 JSON. Static files are allowlisted (source,
tests and `.git` are never served). Non-GET methods return 405 JSON.

## Test

```bash
python3 -m unittest discover -v   # licence, boundaries, validation, vehicle, server, JS parity
node js_parity_test.js            # golden JS↔Python parity (ground truth + boundaries)
```

## Data

Single source of truth: `dlims_fee_data.json` (`base_categories`, `fees`,
`duplicate_license`, provenance notes). Do not hardcode rates in HTML/Python.

License: MIT — see [LICENSE](LICENSE).
