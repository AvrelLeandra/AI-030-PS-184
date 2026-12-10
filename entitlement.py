from datetime import date


def get_financial_year(work_date):
    if isinstance(work_date, str):
        work_date = date.fromisoformat(work_date)
    if work_date.month >= 4:
        return f"{work_date.year}-{work_date.year + 1}"
    return f"{work_date.year - 1}-{work_date.year}"


def get_limit(household, work_date, state):
    if isinstance(work_date, str):
        work_date = date.fromisoformat(work_date)

    # Forest-rights ST households get 150 days
    if household.get("forest_rights_st", False):
        return 150

    work_fy = get_financial_year(work_date)

    # Drought-notified blocks get 150 days from the notification date onward in that FY
    for notification in state.get("drought_notifications", []):
        notif_date = notification["date"]
        if isinstance(notif_date, str):
            notif_date = date.fromisoformat(notif_date)
        notif_fy = notification.get("fy") or get_financial_year(notif_date)

        if (notification["block_id"] == household.get("block_id")
                and notif_fy == work_fy
                and work_date >= notif_date):
            return 150

    return 100


def get_days_used(household_id, fy, state):
    records = state.get("entitlements", {}).get(household_id, {}).get(fy, [])
    return sum(1 for record in records if record["status"] == "SCHEME_FUNDED")


def get_state_funded_days(household_id, fy, state):
    records = state.get("entitlements", {}).get(household_id, {}).get(fy, [])
    return sum(1 for record in records if record["status"] == "STATE_FUNDED")


def get_remaining_days(household_id, ref_date, state):
    household = state["households"][household_id]
    if isinstance(ref_date, str):
        ref_date = date.fromisoformat(ref_date)
    fy = get_financial_year(ref_date)
    used = get_days_used(household_id, fy, state)
    limit = get_limit(household, ref_date, state)
    return max(0, limit - used)


def record_work_day(household_id, member_id, work_date, state, muster_id=None):
    if isinstance(work_date, str):
        work_date = date.fromisoformat(work_date)

    household = state["households"].get(household_id)
    if not household:
        raise ValueError("Household not found")

    member_ids = [m["member_id"] for m in household["members"]]
    if member_id not in member_ids:
        raise ValueError("Member does not belong to household")

    fy = get_financial_year(work_date)

    if household_id not in state["entitlements"]:
        state["entitlements"][household_id] = {}
    if fy not in state["entitlements"][household_id]:
        state["entitlements"][household_id][fy] = []

    records = state["entitlements"][household_id][fy]

    # Prevent the same member being counted twice on the same date
    for record in records:
        if (record["member_id"] == member_id
                and record["date"] == work_date.isoformat()):
            raise ValueError("Workday already recorded")

    days_used = sum(1 for record in records if record["status"] == "SCHEME_FUNDED")
    limit = get_limit(household, work_date, state)

    status = "SCHEME_FUNDED" if days_used < limit else "STATE_FUNDED"

    records.append({
        "member_id": member_id,
        "date": work_date.isoformat(),
        "muster_id": muster_id,
        "status": status,
    })

    return status


def recompute_household_fy_statuses(household_id, fy, state):
    """Re-evaluate SCHEME_FUNDED vs STATE_FUNDED in chronological date order."""
    household = state["households"].get(household_id)
    if not household:
        return
    records = state.get("entitlements", {}).get(household_id, {}).get(fy, [])
    if not records:
        return

    records.sort(key=lambda r: (r["date"], r["member_id"]))
    scheme_used = 0
    for record in records:
        rec_date = date.fromisoformat(record["date"])
        limit = get_limit(household, rec_date, state)
        if scheme_used < limit:
            record["status"] = "SCHEME_FUNDED"
            scheme_used += 1
        else:
            record["status"] = "STATE_FUNDED"


def check_entitlement(command, state):
    household_id = command["household_id"]
    work_date = date.fromisoformat(command["date"])

    household = state["households"].get(household_id)
    if not household:
        raise ValueError("Household not found")

    fy = get_financial_year(work_date)
    days_used = get_days_used(household_id, fy, state)
    limit = get_limit(household, work_date, state)

    print("Financial Year:", fy)
    print("Days Used:", days_used)
    print("Days Remaining:", max(0, limit - days_used))
    print("Total Limit:", limit)


def add_drought_notification(command, state):
    notif_date = date.fromisoformat(command["date"])
    notification = {
        "block_id": command["block_id"],
        "date": notif_date.isoformat(),
        "fy": command.get("fy") or get_financial_year(notif_date),
    }

    state.setdefault("drought_notifications", []).append(notification)
    print("Drought notification recorded for block", command["block_id"])


def handle_command(command, state):
    command_type = command["type"]

    if command_type == "ENTITLEMENT_CHECK":
        check_entitlement(command, state)

    elif command_type == "DROUGHT_NOTIFICATION":
        add_drought_notification(command, state)

    else:
        raise ValueError("Invalid entitlement command")
