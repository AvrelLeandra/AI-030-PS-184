from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

PAISE = Decimal("0.01")
RUPEE = Decimal("1")
DAILY_COMP_RATE = Decimal("0.0005")


# Calculate delayed payment compensation and record wage payments
def record_payment(command, state):
    muster_id = command["muster_id"]
    payment_date = date.fromisoformat(command["payment_date"])

    if muster_id not in state["musters"]:
        raise ValueError("Muster not found")

    muster = state["musters"][muster_id]

    if muster["status"] != "CLOSED":
        raise ValueError("Muster must be closed")

    if not muster.get("wages_calculated"):
        raise ValueError("Wages must be calculated before recording payment")

    close_date = date.fromisoformat(muster.get("close_date") or muster["end_date"])
    if payment_date < close_date:
        raise ValueError("Payment date cannot be before muster closure")

    # Find pending scheme wages for this muster
    pending_wages = [
        wage for wage in state["wages"]
        if wage["muster_id"] == muster_id
        and wage["payment_status"] == "PENDING"
        and wage.get("funding_status", "SCHEME_FUNDED") == "SCHEME_FUNDED"
    ]

    if not pending_wages:
        # Check if muster had only state-funded days (0 scheme wages due)
        has_state_only = any(
            w["muster_id"] == muster_id and w.get("funding_status") == "STATE_FUNDED"
            for w in state["wages"]
        )
        already_paid = any(
            w["muster_id"] == muster_id and w["payment_status"] == "PAID"
            for w in state["wages"]
        )
        if has_state_only and not already_paid:
            print("No scheme wages due (all days STATE_FUNDED)")
            return
        raise ValueError("No pending wages found")

    # Payment due within 15 days of muster close; compensation accrues from day 16
    due_date = close_date + timedelta(days=15)
    delay_days = max(0, (payment_date - due_date).days)

    unpaid_sum = sum(Decimal(str(w["wage"])) for w in pending_wages)
    unpaid_muster_total = unpaid_sum.quantize(RUPEE, rounding=ROUND_HALF_UP)

    # Compensation rounded per muster (to paise, half-up)
    compensation = (
        unpaid_muster_total * DAILY_COMP_RATE * Decimal(delay_days)
    ).quantize(PAISE, rounding=ROUND_HALF_UP)

    for wage in pending_wages:
        state["payments"].append({
            "muster_id": muster_id,
            "member_id": wage["member_id"],
            "work_date": wage["work_date"],
            "amount": wage["wage"],
            "payment_date": payment_date.isoformat(),
        })
        wage["payment_status"] = "PAID"

    state["compensations"].append({
        "muster_id": muster_id,
        "unpaid_wages": float(unpaid_muster_total),
        "delay_days": delay_days,
        "amount": float(compensation),
        "payment_date": payment_date.isoformat(),
    })

    print("Payments recorded successfully")


# Handle commands
def handle_command(command, state):
    if command["type"] == "PAYMENT_RECORD":
        record_payment(command, state)
    else:
        raise ValueError("Unknown command")
