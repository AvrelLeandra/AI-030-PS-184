from datetime import date
from decimal import Decimal
from entitlement import get_financial_year


def _resolve_fy(command, work=None):
    """Determine financial year from command or work metadata."""
    if command.get("fy"):
        return command["fy"]
    for date_key in ("approval_date", "registration_date", "date"):
        if command.get(date_key):
            return get_financial_year(date.fromisoformat(command[date_key]))
    if work:
        if work.get("fy"):
            return work["fy"]
        if work.get("registration_date"):
            return get_financial_year(date.fromisoformat(work["registration_date"]))
    return "DEFAULT"


# Register a new work
def register_work(command, state):
    work_id = command["work_id"]

    if work_id in state["works"]:
        raise ValueError("Work already exists")

    distance_km = command.get("distance_km")
    if distance_km is None and "distance_band" in command:
        band = str(command["distance_band"]).strip().upper()
        distance_km = 6 if band in ("BEYOND_5KM", ">5", ">5KM", "FAR") else 3

    if distance_km is None or distance_km < 0:
        raise ValueError("Distance cannot be negative")

    if command["daily_capacity"] <= 0:
        raise ValueError("Daily capacity must be positive")

    if command["labour_cost"] < 0 or command["material_cost"] < 0:
        raise ValueError("Costs cannot be negative")

    task_quantity = command.get("task_quantity", 1)
    if task_quantity <= 0:
        raise ValueError("Task quantity must be positive")

    reg_date = command.get("registration_date") or command.get("date")
    fy = command.get("fy") or (
        get_financial_year(date.fromisoformat(reg_date)) if reg_date else None
    )

    state["works"][work_id] = {
        "work_id": work_id,
        "name": command["name"],
        "gram_panchayat_id": command["gram_panchayat_id"],
        "site": command["site"],
        "distance_km": distance_km,
        "daily_capacity": command["daily_capacity"],
        "labour_cost": command["labour_cost"],
        "material_cost": command["material_cost"],
        "task_quantity": task_quantity,
        "registration_date": reg_date,
        "fy": fy,
        "approval_date": None,
        "status": "REGISTERED",
    }

    print("Work registered successfully")


# Approve a work
def approve_work(command, state):
    work_id = command["work_id"]

    if work_id not in state["works"]:
        raise ValueError("Work not found")

    work = state["works"][work_id]

    if work["status"] != "REGISTERED":
        raise ValueError("Work is already approved or unavailable")

    gp_id = work["gram_panchayat_id"]
    fy = _resolve_fy(command, work)

    total_material = Decimal(str(work["material_cost"]))
    total_cost = Decimal(str(work["labour_cost"])) + total_material

    # Add costs of already approved works in this GP and FY
    for old_work in state["works"].values():
        if (old_work["gram_panchayat_id"] == gp_id
                and old_work["status"] == "APPROVED"
                and (old_work.get("fy") or "DEFAULT") == fy):
            old_mat = Decimal(str(old_work["material_cost"]))
            old_lab = Decimal(str(old_work["labour_cost"]))
            total_material += old_mat
            total_cost += old_lab + old_mat

    # Check 40% material cost limit using exact decimal comparison
    if total_cost <= 0:
        raise ValueError("Total cost must be greater than zero")

    if total_material * Decimal("100") > total_cost * Decimal("40"):
        raise ValueError("Material cost cannot exceed 40%")

    work["fy"] = fy
    if command.get("approval_date"):
        work["approval_date"] = command["approval_date"]
    work["status"] = "APPROVED"

    print("Work approved successfully")


# Handle commands
def handle_command(command, state):
    if command["type"] == "WORK_REGISTER":
        register_work(command, state)

    elif command["type"] == "WORK_APPROVE":
        approve_work(command, state)

    else:
        raise ValueError("Unknown command")
