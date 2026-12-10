from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from entitlement import get_days_used, get_financial_year, get_limit
from job_card import is_job_card_active

DAILY_WAGE = Decimal("370")
PAISE = Decimal("0.01")


# Calculate unemployment allowance
def calculate_allowance(command, state):
    demand_id = command["demand_id"]

    if demand_id not in state["demands"]:
        raise ValueError("Demand not found")

    demand = state["demands"][demand_id]
    household_id = demand["household_id"]

    if demand["status"] == "CANCELLED" or not is_job_card_active(household_id, state):
        raise ValueError("Demand is cancelled or job card is not active")

    deadline = date.fromisoformat(demand["work_deadline"])
    today = date.fromisoformat(command["calculation_date"])

    if today <= deadline:
        raise ValueError("15-day waiting period is not over")

    household = state["households"][household_id]

    # Allowance starts on day 16 (the day after the 15-day deadline)
    allowance_start = deadline + timedelta(days=1)

    # Track prior allowance person-days already granted in an FY for this household
    prior_allowance_by_fy = {}
    for prev in state["allowances"]:
        if prev["household_id"] == household_id:
            for fy_k, cnt in prev.get("fy_days", {}).items():
                prior_allowance_by_fy[fy_k] = prior_allowance_by_fy.get(fy_k, 0) + cnt

    prior_member_days = demand.setdefault("allowance_days_paid", {})
    last_calc_by_member = demand.setdefault("allowance_last_date", {})

    fy_days_added = {}
    total_allowance = Decimal("0.00")
    total_eligible_person_days = 0

    for member_id in demand["member_ids"]:
        alloc_date_strs = demand.get("allocated_days", {}).get(member_id, [])
        alloc_dates = sorted(date.fromisoformat(d) for d in alloc_date_strs)

        # If work started on or before day 15, 15-day guarantee was satisfied
        if alloc_dates and alloc_dates[0] <= deadline:
            continue

        # Stop when work is provided (if provided after deadline)
        if alloc_dates:
            end_date = min(today, alloc_dates[0] - timedelta(days=1))
        else:
            end_date = today

        start_for_member = allowance_start
        if member_id in last_calc_by_member:
            prev_last = date.fromisoformat(last_calc_by_member[member_id])
            start_for_member = max(start_for_member, prev_last + timedelta(days=1))

        if end_date < start_for_member:
            continue

        unmet_requested = max(0, demand["days_requested"] - len(alloc_dates))
        already_paid_days = prior_member_days.get(member_id, 0)
        if already_paid_days >= unmet_requested:
            continue

        member_days = already_paid_days
        current = start_for_member
        while current <= end_date and member_days < unmet_requested:
            fy = get_financial_year(current)
            limit = get_limit(household, current, state)
            work_used = get_days_used(household_id, fy, state)
            prior_used = prior_allowance_by_fy.get(fy, 0) + fy_days_added.get(fy, 0)

            if work_used + prior_used < limit:
                member_days += 1
                total_eligible_person_days += 1
                fy_days_added[fy] = fy_days_added.get(fy, 0) + 1

                if member_days <= 30:
                    rate = DAILY_WAGE * Decimal("0.25")
                else:
                    rate = DAILY_WAGE * Decimal("0.50")

                total_allowance += rate

            current += timedelta(days=1)

        prior_member_days[member_id] = member_days
        last_calc_by_member[member_id] = end_date.isoformat()

    total_allowance = total_allowance.quantize(PAISE, rounding=ROUND_HALF_UP)

    state["allowances"].append({
        "demand_id": demand_id,
        "household_id": household_id,
        "eligible_days": total_eligible_person_days,
        "members": len(demand["member_ids"]),
        "calculation_date": today.isoformat(),
        "fy_days": fy_days_added,
        "amount": float(total_allowance),
        "total_allowance": float(total_allowance),
        "status": "PENDING",
    })

    print("Unemployment allowance:", float(total_allowance))


# Handle commands
def handle_command(command, state):
    if command["type"] == "ALLOWANCE_CALCULATE":
        calculate_allowance(command, state)
    else:
        raise ValueError("Unknown command")
