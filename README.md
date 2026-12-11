# AI-030-PS-184 — MGNREGA Job-Card, Work-Allocation & Wage Engine

Command-file driven Python 3 engine implementing **PS-184** for Gram Panchayat and Block Office MGNREGA operations: household & job-card lifecycle, work approvals with labour-material ratio enforcement, daily priority & distance-aware allocation, 7-day muster rolls, measurement-based wages, unemployment allowance, delayed-payment compensation, and FY entitlement statements.

---

## Features & Business Rules

- **Job Card Lifecycle (`job_card.py`)**: `APPLIED -> ISSUED -> ACTIVE -> SUSPENDED -> DELETED`; adult member validation (`age >= 18`); 15-day issuance tracking; rejects demands from non-`ACTIVE` cards; cancels open allocations (and open demands) on suspension.
- **Work Approval & 40% Ratio (`work_management.py`)**: Enforces cumulative material cost `<= 40%` of total cost per Gram Panchayat per Financial Year using exact `Decimal` arithmetic.
- **Work Demand (`work_demand.py`)**: Computes `work_deadline = max(demand_date, preferred_start_date) + 15 days` and tracks per-member allocated days (`PENDING -> PARTIAL -> FULFILLED`).
- **Daily Allocation (`allocation.py`)**: Priority tiers (`SC/ST` > `women_headed` > `has_disability` > FIFO by `demand_date`), `<= 5 km` site preference before `> 5 km` spillover, strict `>= 1/3` daily women ratio when women demanders exist, capacity caps, weekly 6-day limit, and FY entitlement checks.
- **7-Day Muster Rolls (`muster_roll.py`)**: Enforces one muster per worker per date, max 6 working days per week, site `daily_capacity`, `MUSTER_CLOSE` chronological finalization, and mid-muster `STATE_FUNDED` flagging.
- **Wages (`wage_engine.py`)**: `(output / workers / task_quantity) * Rs 370`, capped at Rs 370, +10% transport bonus for `> 5 km`, `ROUND_HALF_UP` to paise per worker-day, muster totals `ROUND_HALF_UP` to rupee, and `STATE_FUNDED` days excluded from scheme wages.
- **Unemployment Allowance (`allowance_engine.py`)**: Day 16+ allowance at 25% (`Rs 92.50`) for first 30 days and 50% (`Rs 185.00`) thereafter until work starts, `days_requested` ends, or FY entitlement is exhausted (without consuming work entitlement).
- **Delayed Payment Compensation (`payment_engine.py`)**: `0.00` through day 15 after muster close; `0.05%/day` of unpaid muster wages from day 16 onward, rounded per muster.
- **Entitlement Tracking (`entitlement.py`)**: 100 days/FY (`1 Apr–31 Mar`) shared across adult household members; 150 days for `forest_rights_st` households and drought-notified blocks (`DROUGHT_NOTIFICATION`) from the notification date onward.
- **Statements & Registers (`reports.py`)**: Prints Household Entitlement Report, Muster Wage Sheet, Allowance Register, and Compensation Register.

---

## Project Structure

```text
MGNREGA_Project/
├── main.py                # CLI entrypoint & JSON command dispatcher
├── job_card.py            # Household registration, adult members, job card lifecycle
├── work_management.py     # Work registration & GP/FY 40% material ratio approval
├── work_demand.py         # Work demands & 15-day guarantee deadline calculation
├── allocation.py          # Priority, distance, 1/3 women rule & daily capacity allocation
├── muster_roll.py         # 7-day muster rolls, attendance, measurements & closure
├── wage_engine.py         # Measurement wage computation, caps, bonus & rounding
├── allowance_engine.py    # Unemployment allowance calculation across FYs
├── payment_engine.py      # Wage payments & per-muster delayed compensation
├── entitlement.py         # FY limits, drought notifications & STATE_FUNDED tracking
├── reports.py             # Console reports & registers
├── input.json             # End-to-end sample command file
├── tests/
│   └── test_engine.py     # Unit & edge-case test suite (11 tests)
├── DESIGN_DOCUMENT.pdf    # Architecture, BR-01..BR-13 register, edge cases & ownership
├── DECISION_LOG.md        # Engineering & rule-interpretation decisions
└── README.md
```

---

## Requirements & How to Run

- **Python**: Python 3.10+ (tested on Python 3.13.7; uses Python standard library only at runtime).

### Run with a Command File

```bash
python main.py input.json
```

### Run the Test Suite

```bash
python -m unittest discover -s tests -v -b
```

---

## Supported JSON Commands

Each command file is a JSON array of command objects with a `"type"` field:

| Command Type | Key Fields |
| :--- | :--- |
| `HOUSEHOLD_REGISTER` | `household_id`, `village`, `block_id`, `category`, `women_headed`, `has_disability`, `forest_rights_st` |
| `HOUSEHOLD_MEMBER_ADD` | `household_id`, `member_id`, `name`, `age`, `gender` |
| `JOB_CARD_APPLY` | `household_id`, `application_date` |
| `JOB_CARD_ISSUE` | `household_id`, `issue_date` |
| `JOB_CARD_ACTIVATE` / `SUSPEND` / `DELETE` | `household_id` |
| `WORK_REGISTER` | `work_id`, `name`, `gram_panchayat_id`, `site`, `distance_km` (or `distance_band`), `daily_capacity`, `labour_cost`, `material_cost`, `task_quantity`, `fy` |
| `WORK_APPROVE` | `work_id`, `fy` (or `approval_date`) |
| `WORK_DEMAND` | `household_id`, `demand_id`, `member_ids`, `days_requested`, `demand_date`, `preferred_start_date` |
| `ALLOCATE_WORK` | `work_id`, `work_date` |
| `MUSTER_CREATE` | `muster_id`, `work_id`, `start_date` |
| `ATTENDANCE_RECORD` | `muster_id`, `member_id`, `work_date` |
| `MEASUREMENT_RECORD` | `muster_id`, `work_date`, `measured_output` |
| `MUSTER_CLOSE` | `muster_id`, `close_date` (optional, defaults to `end_date`) |
| `WAGE_CALCULATE` | `muster_id` |
| `ALLOWANCE_CALCULATE` | `demand_id`, `calculation_date` |
| `PAYMENT_RECORD` | `muster_id`, `payment_date` |
| `ENTITLEMENT_CHECK` | `household_id`, `date` |
| `DROUGHT_NOTIFICATION` | `block_id`, `date`, `fy` (optional) |
---
## Demo Video
Demo Video link:- https://drive.google.com/file/d/1f-yFl7dSEuVoRUN_uNif9TNanCGQh3Qq/view?usp=sharing
