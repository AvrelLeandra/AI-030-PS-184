from decimal import Decimal, ROUND_HALF_UP

DAILY_WAGE = Decimal("370")
PAISE = Decimal("0.01")
RUPEE = Decimal("1")


def round_paise(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


def round_rupee(value: Decimal) -> Decimal:
    return value.quantize(RUPEE, rounding=ROUND_HALF_UP)


# Calculate wages for a muster
def calculate_wages(command, state):
    muster_id = command["muster_id"]

    if muster_id not in state["musters"]:
        raise ValueError("Muster not found")

    muster = state["musters"][muster_id]

    if muster["status"] != "CLOSED":
        raise ValueError("Muster must be closed first")

    if muster.get("wages_calculated"):
        raise ValueError("Wages already calculated for this muster")

    work_id = muster["work_id"]
    work = state["works"][work_id]

    task_quantity = Decimal(str(work["task_quantity"]))
    if task_quantity <= 0:
        raise ValueError("Task quantity must be positive")

    muster_scheme_sum = Decimal("0.00")

    # Calculate wage for each measurement
    for measurement in muster["measurements"]:
        output = Decimal(str(measurement["measured_output"]))
        workers = measurement["workers"]
        work_date = measurement["work_date"]

        if not workers:
            continue

        # Divide group output equally across workers present
        output_per_worker = output / Decimal(len(workers))

        # Normal wage capped at Rs 370
        base_wage = (output_per_worker / task_quantity) * DAILY_WAGE
        base_wage = min(base_wage, DAILY_WAGE)

        # Add 10% extra transport allowance for distance above 5 km
        if work["distance_km"] > 5:
            wage = base_wage * Decimal("1.10")
        else:
            wage = base_wage

        # Round wage per worker-day half-up to the paise
        wage_paise = round_paise(wage)

        for member_id in workers:
            funding_status = (
                muster.get("attendance_status", {})
                .get(member_id, {})
                .get(work_date, "SCHEME_FUNDED")
            )

            if funding_status == "STATE_FUNDED":
                state["wages"].append({
                    "muster_id": muster_id,
                    "member_id": member_id,
                    "work_date": work_date,
                    "wage": 0.0,
                    "computed_wage": float(wage_paise),
                    "funding_status": "STATE_FUNDED",
                    "payment_status": "EXCLUDED_STATE_FUNDED",
                })
            else:
                muster_scheme_sum += wage_paise
                state["wages"].append({
                    "muster_id": muster_id,
                    "member_id": member_id,
                    "work_date": work_date,
                    "wage": float(wage_paise),
                    "computed_wage": float(wage_paise),
                    "funding_status": "SCHEME_FUNDED",
                    "payment_status": "PENDING",
                })

    # Muster totals rounded half-up to the rupee
    muster_total_rupee = round_rupee(muster_scheme_sum)
    muster["scheme_wage_total"] = float(muster_total_rupee)
    muster["wages_calculated"] = True
    state.setdefault("muster_totals", {})[muster_id] = float(muster_total_rupee)

    print("Wages calculated successfully")


# Handle commands
def handle_command(command, state):
    if command["type"] == "WAGE_CALCULATE":
        calculate_wages(command, state)
    else:
        raise ValueError("Unknown command")
