from datetime import date, timedelta
from job_card import is_job_card_active, is_female
from entitlement import get_remaining_days
from work_demand import refresh_demand_status


# Give priority to workers: SC/ST -> women-headed -> disability -> FIFO
def get_priority_key(demand, state):
    household = state["households"][demand["household_id"]]

    if household.get("category") in ("SC", "ST"):
        tier = 1
    elif household.get("women_headed", False):
        tier = 2
    elif (household.get("has_disability", False)
          or any(m.get("has_disability", False) for m in household.get("members", []))):
        tier = 3
    else:
        tier = 4

    return (tier, demand["demand_date"], demand.get("seq", 0), demand["demand_id"])


# Check whether worker is already assigned that day
def already_assigned(member_id, work_date, state):
    for allocation in state["allocations"]:
        if (allocation["member_id"] == member_id
                and allocation["work_date"] == work_date
                and allocation["status"] == "OPEN"):
            return True
    return False


# Count worker's working days in the week (Mon-Sun)
def weekly_days(member_id, work_date, state):
    current_date = date.fromisoformat(work_date)
    week_start = current_date - timedelta(days=current_date.weekday())
    week_end = week_start + timedelta(days=6)

    count = 0
    for allocation in state["allocations"]:
        if (allocation["member_id"] == member_id
                and allocation["status"] == "OPEN"):
            allocated_date = date.fromisoformat(allocation["work_date"])
            if week_start <= allocated_date <= week_end:
                count += 1
    return count


def _member_lookup(state):
    members = {}
    for hh in state["households"].values():
        for m in hh["members"]:
            members[m["member_id"]] = m
    return members


def _open_allocations_for_work(work_id, work_date, state):
    return [
        a for a in state["allocations"]
        if a["work_id"] == work_id
        and a["work_date"] == work_date
        and a["status"] == "OPEN"
    ]


def _open_allocations_for_day(work_date, state):
    return [
        a for a in state["allocations"]
        if a["work_date"] == work_date
        and a["status"] == "OPEN"
    ]


def _nearer_works_have_capacity(target_work, work_date, state):
    """Return True if any approved <=5km work in the same GP still has capacity."""
    gp_id = target_work["gram_panchayat_id"]
    for w in state["works"].values():
        if (w["status"] == "APPROVED"
                and w["gram_panchayat_id"] == gp_id
                and w["distance_km"] <= 5):
            used = len(_open_allocations_for_work(w["work_id"], work_date, state))
            if used < w["daily_capacity"]:
                return True
    return False


def _select_with_women_rule(
    candidates,
    remaining_cap,
    day_women,
    day_total,
    members_by_id,
):
    """Select up to remaining_cap candidates preserving priority while enforcing >=1/3 women per day."""
    if remaining_cap <= 0 or not candidates:
        return []

    women_cands = [c for c in candidates if is_female(members_by_id[c[1]])]
    men_cands = [c for c in candidates if not is_female(members_by_id[c[1]])]

    women_rule_active = len(women_cands) > 0 or day_women > 0

    if not women_rule_active:
        return candidates[:remaining_cap]

    max_total_by_day = 3 * (day_women + len(women_cands))
    max_new_day = max(0, max_total_by_day - day_total)
    max_allowed_new = min(remaining_cap, len(candidates), max_new_day)

    if max_allowed_new == 0:
        # Allocate available women up to remaining_cap even if earlier batch had men only
        return women_cands[:remaining_cap]

    # Find largest feasible target_new <= max_allowed_new satisfying day_women + w >= (day_total + k) / 3
    target_new = 0
    for k in range(max_allowed_new, 0, -1):
        req_w = max(0, (day_total + k + 2) // 3 - day_women)
        if req_w <= len(women_cands):
            target_new = k
            break

    if target_new == 0:
        return []

    min_women_needed = max(0, (day_total + target_new + 2) // 3 - day_women)

    reserved_women = women_cands[:min_women_needed]
    reserved_ids = {m_id for _, m_id in reserved_women}

    extra_needed = target_new - len(reserved_women)
    extra_selected = []
    for cand in candidates:
        if len(extra_selected) >= extra_needed:
            break
        if cand[1] not in reserved_ids:
            extra_selected.append(cand)

    selected_set = {m_id for _, m_id in (reserved_women + extra_selected)}
    # Return in original priority order
    return [c for c in candidates if c[1] in selected_set]


def _in_open_muster_for_work_date(household_id, work_id, work_date_str, state):
    """Return True if household already has attendance in an OPEN muster covering work_date."""
    hh_members = {m["member_id"] for m in state["households"][household_id]["members"]}
    for muster in state["musters"].values():
        if (muster["status"] == "OPEN"
                and muster["work_id"] == work_id
                and muster["start_date"] <= work_date_str <= muster["end_date"]):
            if any(m_id in muster["attendance"] for m_id in hh_members):
                return True
    return False


# Allocate workers to a work site
def allocate_work(command, state):
    work_id = command["work_id"]
    work_date_str = command["work_date"]
    work_date = date.fromisoformat(work_date_str)

    if work_id not in state["works"]:
        raise ValueError("Work not found")

    work = state["works"][work_id]
    if work["status"] != "APPROVED":
        raise ValueError("Work is not approved")

    # Distance rule: prefer <= 5 km sites; use > 5 km sites only when nearer ones are full
    if work["distance_km"] > 5 and _nearer_works_have_capacity(work, work_date_str, state):
        print("Workers allocated: 0 (nearer sites still have capacity)")
        return 0

    existing_at_work = _open_allocations_for_work(work_id, work_date_str, state)
    remaining_cap = work["daily_capacity"] - len(existing_at_work)
    if remaining_cap <= 0:
        print("Workers allocated: 0 (site at capacity)")
        return 0

    members_by_id = _member_lookup(state)
    existing_women = sum(1 for a in existing_at_work if is_female(members_by_id[a["member_id"]]))
    existing_total = len(existing_at_work)

    day_allocs = _open_allocations_for_day(work_date_str, state)
    day_women = sum(1 for a in day_allocs if is_female(members_by_id[a["member_id"]]))
    day_total = len(day_allocs)

    # Find eligible demands sorted by priority
    demands = [
        d for d in state["demands"].values()
        if d["status"] in ("PENDING", "PARTIAL")
        and is_job_card_active(d["household_id"], state)
        and work_date_str >= d.get("effective_start_date", d["preferred_start_date"])
    ]
    demands.sort(key=lambda d: get_priority_key(d, state))

    candidates = []
    seen_members = set()

    for demand in demands:
        household_id = demand["household_id"]
        # Check remaining household entitlement in the work_date FY
        if (get_remaining_days(household_id, work_date, state) <= 0
                and not _in_open_muster_for_work_date(household_id, work_id, work_date_str, state)):
            continue

        allocated_map = demand.get("allocated_days", {})
        for member_id in demand["member_ids"]:
            if member_id in seen_members:
                continue
            if len(allocated_map.get(member_id, [])) >= demand["days_requested"]:
                continue
            if already_assigned(member_id, work_date_str, state):
                continue
            if weekly_days(member_id, work_date_str, state) >= 6:
                continue

            seen_members.add(member_id)
            candidates.append((demand, member_id))

    chosen = _select_with_women_rule(
        candidates=candidates,
        remaining_cap=remaining_cap,
        day_women=day_women,
        day_total=day_total,
        members_by_id=members_by_id,
    )

    for demand, member_id in chosen:
        state["allocations"].append({
            "demand_id": demand["demand_id"],
            "household_id": demand["household_id"],
            "member_id": member_id,
            "work_id": work_id,
            "work_date": work_date_str,
            "status": "OPEN",
        })
        demand.setdefault("allocated_days", {}).setdefault(member_id, []).append(work_date_str)
        refresh_demand_status(demand)

    print("Workers allocated:", len(chosen))
    return len(chosen)


# Handle allocation command
def handle_command(command, state):
    if command["type"] == "ALLOCATE_WORK":
        allocate_work(command, state)
    else:
        raise ValueError("Unknown command")
