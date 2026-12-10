from datetime import date, timedelta
from job_card import is_job_card_active


# Submit a work demand
def submit_demand(command, state):
    household_id = command["household_id"]
    demand_id = command["demand_id"]
    member_ids = command["member_ids"]
    days_requested = command["days_requested"]

    # Check whether household exists
    if household_id not in state["households"]:
        raise ValueError("Household not found")

    # Check whether job card is active
    if not is_job_card_active(household_id, state):
        raise ValueError("Job card is not active")

    # Check whether demand ID already exists
    if demand_id in state["demands"]:
        raise ValueError("Demand already exists")

    # Check requested days
    if not isinstance(days_requested, int) or isinstance(days_requested, bool) or days_requested <= 0:
        raise ValueError("Days requested must be a positive whole number")

    # Check member list
    if not member_ids or len(member_ids) != len(set(member_ids)):
        raise ValueError("Enter valid, non-duplicate member IDs")

    household_members = [
        member["member_id"]
        for member in state["households"][household_id]["members"]
    ]

    for member_id in member_ids:
        if member_id not in household_members:
            raise ValueError("Member does not belong to this household")

    # Read dates
    demand_date = date.fromisoformat(command["demand_date"])
    start_date = date.fromisoformat(command["preferred_start_date"])

    if start_date < demand_date:
        raise ValueError("Preferred start date cannot be before demand date")

    # Calculate the latest date for providing work (15 days from later of demand/start date)
    effective_start = max(demand_date, start_date)
    deadline = effective_start + timedelta(days=15)

    seq = len(state["demands"])

    # Save demand
    state["demands"][demand_id] = {
        "demand_id": demand_id,
        "household_id": household_id,
        "member_ids": list(member_ids),
        "days_requested": days_requested,
        "demand_date": demand_date.isoformat(),
        "preferred_start_date": start_date.isoformat(),
        "effective_start_date": effective_start.isoformat(),
        "work_deadline": deadline.isoformat(),
        "allocated_days": {m_id: [] for m_id in member_ids},
        "seq": seq,
        "status": "PENDING",
    }

    print("Work demand submitted successfully")


def refresh_demand_status(demand):
    """Update demand status from allocated_days counts."""
    if demand["status"] == "CANCELLED":
        return
    days_req = demand["days_requested"]
    allocated_map = demand.get("allocated_days", {})
    counts = [len(allocated_map.get(m_id, [])) for m_id in demand["member_ids"]]
    if all(c >= days_req for c in counts):
        demand["status"] = "FULFILLED"
    elif any(c > 0 for c in counts):
        demand["status"] = "PARTIAL"
    else:
        demand["status"] = "PENDING"


# Handle work demand command
def handle_command(command, state):
    if command["type"] == "WORK_DEMAND":
        submit_demand(command, state)
    else:
        raise ValueError("Unknown command")
