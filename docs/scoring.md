# Scoring

Every requirement has an **assessment status**: `met`, `partially_met`, `not_met`, `not_applicable` or `not_assessed`.

* A status set by a reviewer is authoritative (`status_source = assessed`).
* Evidence can only *suggest* a status. A requirement whose confirmed evidence includes a policy/procedure **and** an artifact (or an implemented control plus one of those) is suggested `met`; any confirmed evidence is suggested `partially_met`. Suggestions count toward a score only when you request `include_suggestions=true`, and every report says so.
* `not_assessed` is scored as **not met**. An incomplete assessment can never look better than it is.

## CMMC 2.0 Level 2 — SPRS

`110 − Σ deductions`, per the DoD Assessment Methodology (range 110 … −203).

* Each unimplemented requirement deducts its point value (1, 3 or 5). The 109 scored requirements sum to 313 (checked by a unit test).
* `partially_met` deducts the full value, except `IA.L2-3.5.3` (MFA) and `SC.L2-3.13.11` (FIPS-validated cryptography), which deduct 3.
* `CA.L2-3.12.4` (the SSP) carries no points, but without it the assessment cannot be scored: the result is flagged `scoreable: false`.
* **Level 2 status**
  * *Final* — all 110 met (or N/A) and an SSP exists.
  * *Conditional* — score ≥ 88, an SSP exists, and every unmet requirement is POA&M-eligible: point value ≤ 1 (or `SC.L2-3.13.11` when only partially met), and not one of `AC.L2-3.1.20`, `AC.L2-3.1.22`, `PE.L2-3.10.3`, `PE.L2-3.10.4`, `PE.L2-3.10.5`, `CA.L2-3.12.4`. Open items must close within 180 days. MachGRC does not block POA&M generation for ineligible items: they are included, flagged "Not eligible", and listed in a separate table so you can plan for them, but they cannot secure a conditional status.
  * Otherwise *not eligible*, with the blocking requirements listed.

## CMMC 2.0 Level 1

Pass/fail: all 17 practices must be met, and the CMMC rules allow **no** POA&M. MachGRC still lets you generate one for internal tracking: every item is flagged **not eligible**, every export says so, and it never changes the Level 1 determination.

## HIPAA, PCI DSS, ISO 27001, SOC 2 and custom frameworks

Weighted compliance: met = 100 %, partially met = 50 %, not met = 0 %, N/A excluded; weighted by `point_value` when the framework defines one. Rating bands: ≥ 90 Strong, ≥ 70 Moderate, ≥ 50 At risk, otherwise Critical gap.

## Verify before you submit

The point values and POA&M rules live in `backend/seeds/cmmc_framework.py` and `backend/app/services/scoring_service.py`. They were encoded from the published DoD Assessment Methodology (v1.2.1) and 32 CFR 170.21; confirm them against the current documents before submitting an SPRS score or claiming a conditional status.
