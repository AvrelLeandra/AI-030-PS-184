from datetime import date
from entitlement import get_limit


def household_report(state):
    print("\n===== HOUSEHOLD ENTITLEMENT REPORT =====")

    for household_id, years in state["entitlements"].items():
        household = state["households"].get(household_id, {})
        print("\nHousehold ID:", household_id)

        for fy, records in sorted(years.items()):
            used = sum(1 for r in records if r["status"] == "SCHEME_FUNDED")
            state_funded = sum(1 for r in records if r["status"] == "STATE_FUNDED")

            # Use latest recorded date in this FY (or start of FY) to report limit
            if records:
                ref_date = max(date.fromisoformat(r["date"]) for r in records)
            else:
                start_yr = int(fy.split("-")[0])
                ref_date = date(start_yr, 4, 1)

            limit = get_limit(household, ref_date, state) if household else 100
            remaining = max(0, limit - used)

            print("Financial Year:", fy)
            print("Total Limit:", limit)
            print("Scheme Days Used:", used)
            print("Days Remaining:", remaining)
            print("State Funded Days:", state_funded)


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
    household_report(state)
    wage_report(state)
    allowance_report(state)
