from datetime import date, timedelta
from entitlement import (
    get_financial_year,
    recompute_household_fy_statuses,
    record_work_day,
)


def _find_household_for_member(member_id, state):
    for household_id, household in state["households"].items():
        for member in household["members"]:
            if member["member_id"] == member_id:
                return household_id
    raise ValueError("Member not found in any household")


def _weekly_attended_days(member_id, work_date, state):
    week_start = work_date - timedelta(days=work_date.weekday())
    week_end = week_start + timedelta(days=6)
    seen_dates = set()
    for muster in state["musters"].values():
        for d_str in muster["attendance"].get(member_id, []):
            d = date.fromisoformat(d_str)
            if week_start <= d <= week_end:
                seen_dates.add(d_str)
    return len(seen_dates)


def _site_attended_on_date(work_id, work_date_str, state):
    workers = set()
    for muster in state["musters"].values():
        if muster["work_id"] == work_id:
            for member_id, dates in muster["attendance"].items():
                if work_date_str in dates:
                    workers.add(member_id)
    return len(workers)


# Create a 7-day muster roll
def create_muster(command, state):
    muster_id = command["muster_id"]
    work_id = command["work_id"]

    if muster_id in state["musters"]:
        raise ValueError("Muster already exists")

    if work_id not in state["works"]:
        raise ValueError("Work not found")

    if state["works"][work_id]["status"] != "APPROVED":
        raise ValueError("Work is not approved")

    start_date = date.fromisoformat(command["start_date"])
    end_date = start_date + timedelta(days=6)

    state["musters"][muster_id] = {
        "muster_id": muster_id,
        "work_id": work_id,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "close_date": None,
        "attendance": {},
        "attendance_status": {},
        "measurements": [],
        "wages_calculated": False,
        "scheme_wage_total": 0.0,
        "status": "OPEN",
    }

    print("7-day muster roll created")


# Record worker attendance
def record_attendance(command, state):
    muster_id = command["muster_id"]
    member_id = command["member_id"]
    work_date_str = command["work_date"]

    if muster_id not in state["musters"]:
        raise ValueError("Muster not found")

    muster = state["musters"][muster_id]
    if muster["status"] != "OPEN":
        raise ValueError("Muster is closed")

    work_date = date.fromisoformat(work_date_str)
    start = date.fromisoformat(muster["start_date"])
    end = date.fromisoformat(muster["end_date"])

    if not start <= work_date <= end:
        raise ValueError("Date is outside the muster period")

    # Check worker allocation
    allocated = any(
        allocation["member_id"] == member_id
        and allocation["work_id"] == muster["work_id"]
        and allocation["work_date"] == work_date.isoformat()
        and allocation["status"] == "OPEN"
        for allocation in state["allocations"]
    )
    if not allocated:
        raise ValueError("Worker was not allocated to this work")

    # Check duplicate attendance across all musters on the same date
    for other_muster in state["musters"].values():
        if work_date.isoformat() in other_muster["attendance"].get(member_id, []):
            raise ValueError("Worker cannot appear on two musters on the same date")

    # Maximum 6 working days per worker per week (and within 7-day muster)
    if len(muster["attendance"].get(member_id, [])) >= 6:
        raise ValueError("Worker cannot work more than 6 days in a muster week")

    if _weekly_attended_days(member_id, work_date, state) >= 6:
        raise ValueError("Worker cannot work more than 6 days in a week")

    # Site daily capacity cannot be exceeded
    work = state["works"][muster["work_id"]]
    if _site_attended_on_date(muster["work_id"], work_date.isoformat(), state) >= work["daily_capacity"]:
        raise ValueError("Site daily capacity exceeded")

    household_id = _find_household_for_member(member_id, state)
    funding_status = record_work_day(
        household_id, member_id, work_date, state, muster_id=muster_id
    )

    muster["attendance"].setdefault(member_id, []).append(work_date.isoformat())
    muster["attendance_status"].setdefault(member_id, {})[work_date.isoformat()] = funding_status

    print("Attendance recorded")


# Record measured output
def record_measurement(command, state):
    muster_id = command["muster_id"]
    if muster_id not in state["musters"]:
        raise ValueError("Muster not found")

    muster = state["musters"][muster_id]
    if muster["status"] != "OPEN":
        raise ValueError("Muster is closed")

    work_date = date.fromisoformat(command["work_date"])
    start = date.fromisoformat(muster["start_date"])
    end = date.fromisoformat(muster["end_date"])
    if not start <= work_date <= end:
        raise ValueError("Measurement date is outside the muster period")

    work_date_str = work_date.isoformat()
    if any(m["work_date"] == work_date_str for m in muster["measurements"]):
        raise ValueError("Measurement already recorded for this date")

    output = command["measured_output"]
    if output < 0:
        raise ValueError("Output cannot be negative")

    present_workers = [
        member_id
        for member_id, dates in muster["attendance"].items()
        if work_date_str in dates
    ]

    if not present_workers:
        raise ValueError("No workers were present on this date")

    muster["measurements"].append({
        "work_date": work_date_str,
        "measured_output": output,
        "workers": present_workers,
    })

    print("Measurement recorded")


# Close a 7-day muster roll
def close_muster(command, state):
    muster_id = command["muster_id"]
    if muster_id not in state["musters"]:
        raise ValueError("Muster not found")

    muster = state["musters"][muster_id]
    if muster["status"] != "OPEN":
        raise ValueError("Muster is already closed")

    start_date = date.fromisoformat(muster["start_date"])
    close_date_str = command.get("close_date") or muster["end_date"]
    close_date = date.fromisoformat(close_date_str)

    if close_date < start_date:
        raise ValueError("Close date cannot be before muster start date")

    # Ensure chronological entitlement evaluation for all households/FYs in this muster
    touched = set()
    for member_id, dates in muster["attendance"].items():
        hh_id = _find_household_for_member(member_id, state)
        for d_str in dates:
            touched.add((hh_id, get_financial_year(d_str)))

    for hh_id, fy in touched:
        recompute_household_fy_statuses(hh_id, fy, state)

    # Sync muster attendance_status from recomputed entitlements
    for hh_id, fy in touched:
        for rec in state["entitlements"].get(hh_id, {}).get(fy, []):
            if rec.get("muster_id") == muster_id:
                muster["attendance_status"].setdefault(rec["member_id"], {})[rec["date"]] = rec["status"]

    muster["close_date"] = close_date.isoformat()
    muster["status"] = "CLOSED"
    print("Muster closed successfully")


# Handle commands
def handle_command(command, state):
    command_type = command["type"]

    if command_type == "MUSTER_CREATE":
        create_muster(command, state)

    elif command_type == "ATTENDANCE_RECORD":
        record_attendance(command, state)

    elif command_type == "MEASUREMENT_RECORD":
        record_measurement(command, state)

    elif command_type == "MUSTER_CLOSE":
        close_muster(command, state)

    else:
        raise ValueError("Unknown command")
