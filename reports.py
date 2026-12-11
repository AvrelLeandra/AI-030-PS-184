from datetime import date
from entitlement import get_financial_year, get_limit


def _report_years(state):
    """Financial years that appear anywhere in this run."""
    years = {fy for by_fy in state["entitlements"].values() for fy in by_fy}
    years.update(get_financial_year(d["effective_start_date"])
                 for d in state["demands"].values())
    years.update(get_financial_year(a["work_date"]) for a in state["allocations"])
    if not years:
        years.update(w["fy"] for w in state["works"].values()
                     if w["status"] == "APPROVED" and w["fy"] != "DEFAULT")
    return sorted(years)


def household_report(state):
    print("\n===== HOUSEHOLD ENTITLEMENT REPORT =====")

    years = _report_years(state)

    # Every registered household gets a statement, even with no work recorded
    for household_id, household in state["households"].items():
        print("\nHousehold ID:", household_id)

        for fy in years:
            records = state["entitlements"].get(household_id, {}).get(fy, [])
            used = sum(1 for r in records if r["status"] == "SCHEME_FUNDED")
            state_funded = sum(1 for r in records if r["status"] == "STATE_FUNDED")

            # Latest date that can affect the limit: FY start, workdays, drought notices
            ref_dates = [date(int(fy.split("-")[0]), 4, 1)]
            ref_dates += [date.fromisoformat(r["date"]) for r in records]
            ref_dates += [date.fromisoformat(n["date"])
                          for n in state["drought_notifications"] if n["fy"] == fy]

            limit = get_limit(household, max(ref_dates), state)
            remaining = max(0, limit - used)

            print("Financial Year:", fy)
            print("Total Limit:", limit)
            print("Scheme Days Used:", used)
            print("Days Remaining:", remaining)
            print("State Funded Days:", state_funded)


def allocation_report(state):
    print("\n===== ALLOCATION REGISTER =====")

    # Date order; same-day rows keep the priority order they were allocated in
    for allocation in sorted(state["allocations"], key=lambda a: a["work_date"]):
        print(
            "Date:", allocation["work_date"],
            "| Work:", allocation["work_id"],
            "| Household:", allocation["household_id"],
            "| Member:", allocation["member_id"],
            "| Demand:", allocation["demand_id"],
            "| Status:", "ALLOCATED" if allocation["status"] == "OPEN" else allocation["status"],
        )


def wage_report(state):
    print("\n===== MUSTER WAGE SHEET =====")

    for wage in state["wages"]:
        print(
            "Member:", wage["member_id"],
            "| Muster:", wage["muster_id"],
            "| Date:", wage["work_date"],
            "| Wage: Rs.", wage["wage"],
            "| Funding:", wage.get("funding_status", "SCHEME_FUNDED"),
            "| Status:", wage["payment_status"],
        )

    for muster_id, total in state.get("muster_totals", {}).items():
        print("Muster:", muster_id, "| Rounded Scheme Total: Rs.", total)


def allowance_report(state):
    print("\n===== ALLOWANCE REGISTER =====")

    for allowance in state["allowances"]:
        print(
            "Demand:", allowance["demand_id"],
            "| Household:", allowance["household_id"],
            "| Eligible Days:", allowance["eligible_days"],
            "| Amount: Rs.", allowance["amount"],
        )

    print("\n===== COMPENSATION REGISTER =====")

    for compensation in state["compensations"]:
        print(
            "Muster:", compensation["muster_id"],
            "| Delay Days:", compensation["delay_days"],
            "| Unpaid Wages: Rs.", compensation["unpaid_wages"],
            "| Amount: Rs.", compensation["amount"],
        )


def generate_reports(state):
    allocation_report(state)
    household_report(state)
    wage_report(state)
    allowance_report(state)
