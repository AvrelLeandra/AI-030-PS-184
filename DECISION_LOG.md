# Decision Log — AI-030-PS-184

This log records key architectural and business-rule interpretation decisions made during development of the PS-184 MGNREGA Engine.

---

### DL-01: Language & Zero-Dependency Runtime
- **Decision**: Use Python 3 (standard library only: `json`, `sys`, `datetime`, `decimal`, `unittest`).
- **Rationale**: Keeps the command-file engine portable, deterministic, and easy to execute and verify without external package installation.

### DL-02: JSON Command Array Interface & Explicit Lifecycle Commands
- **Decision**: Keep the JSON array command schema in `main.py` and extend it with `MUSTER_CLOSE` and `DROUGHT_NOTIFICATION`.
- **Rationale**: `wage_engine.py` and `payment_engine.py` require a muster to be `CLOSED` before calculating wages or recording payments, and `entitlement.py` already implemented `DROUGHT_NOTIFICATION` without being wired in `main.py`.

### DL-03: Exact Decimal Arithmetic with `ROUND_HALF_UP`
- **Decision**: Replace binary floating-point arithmetic and `round(x + 1e-9, 2)` hacks with `decimal.Decimal` and `ROUND_HALF_UP` in `wage_engine.py`, `payment_engine.py`, `allowance_engine.py`, and `work_management.py`.
- **Rationale**: Prevents floating-point representation errors on exact boundaries (such as 40% material cost checks, paise rounding of `Rs 370 * 0.0005 = 0.185 -> 0.19`, and rupee rounding of muster totals).

### DL-04: Strict >= 1/3 Daily Women Allocation Rule
- **Decision**: Enforce `3 * women_allocated >= total_allocated` across each day whenever women demanders exist (e.g., if only 1 woman and 5 men demand work, allocate 1 woman + at most 2 men = 3 workers).
- **Rationale**: Satisfies the strict mathematical invariant "at least one-third of each day's allocated workers must be women where women demanders exist" while still respecting priority ordering among eligible candidates.

### DL-05: Scoped 40% Material Cost Check per Gram Panchayat and Financial Year
- **Decision**: Evaluate cumulative material cost `<= 40%` of total cost grouped by `(gram_panchayat_id, fy)`.
- **Rationale**: PS-184 specifies the *gram panchayat's cumulative FY material cost*; scoping by both GP and FY ensures prior-FY approvals do not distort the next FY's budget ratio.

### DL-06: Mid-Muster Entitlement Exhaustion & `STATE_FUNDED` Exclusion
- **Decision**: Link `ATTENDANCE_RECORD` directly to `entitlement.record_work_day()` and re-sort chronologically on `MUSTER_CLOSE`; allow already-open musters to continue recording days beyond the 100/150 cap as `STATE_FUNDED`, while excluding those days (`wage = 0.0`, `EXCLUDED_STATE_FUNDED`) from scheme wages and payments.
- **Rationale**: Directly models the edge case where a household reaches 100 days mid-muster (e.g., on day 4 of a 7-day muster) without blocking attendance recording or misallocating scheme funds.

### DL-07: Per-Muster Delayed Payment Compensation
- **Decision**: Compute delayed-payment compensation at the muster level (`unpaid_muster_total * 0.0005 * delay_days`, rounded half-up to paise) where `delay_days = max(0, (payment_date - (close_date + 15 days)).days)`.
- **Rationale**: Matches both the day-15 vs day-16 cutoff rule and "compensation rounded per muster" in PS-184.

### DL-08: Incremental Unemployment Allowance Without Consuming Work Entitlement
- **Decision**: Track `allowance_days_paid` and `allowance_last_date` per demand/member so repeated `ALLOWANCE_CALCULATE` calls do not double-pay, evaluate FY limits day-by-day across March–April boundaries, and never increment `state["entitlements"]`.
- **Rationale**: Handles the 20 March FY-crossing edge case cleanly while ensuring allowance days never reduce the household's 100/150 work-day balance.

### DL-09: Job Card Issuance Past 15 Days Flagged
- **Decision**: Keep `issued_on_time = (days <= 15)` and `issue_delay_days` on `JOB_CARD_ISSUE` rather than rejecting late issuances.
- **Rationale**: Preserves compatibility with downstream commands in command-file simulations while recording late-issuance compliance for auditing.
