from datetime import date


def is_female(member):
    """Return True if member's gender represents female."""
    gender = str(member.get("gender", "")).strip().upper()
    return gender in ("F", "FEMALE")


# Register a household
def register_household(command, state):
    household_id = command["household_id"]

    if household_id in state["households"]:
        raise ValueError("Household already exists")

    state["households"][household_id] = {
        "household_id": household_id,
        "village": command["village"],
        "block_id": command.get("block_id"),
        "category": command.get("category", "OTHER"),
        "women_headed": bool(command.get("women_headed", False)),
        "has_disability": bool(command.get("has_disability", False)),
        "forest_rights_st": bool(command.get("forest_rights_st", False)),
        "members": []
    }

    print("Household registered successfully")


# Add an adult member
def add_member(command, state):
    household_id = command["household_id"]

    if household_id not in state["households"]:
        raise ValueError("Household not found")

    if command["age"] < 18:
        raise ValueError("Member must be 18 or older")

    for household in state["households"].values():
        for member in household["members"]:
            if member["member_id"] == command["member_id"]:
                raise ValueError("Member ID already exists")

    member = {
        "member_id": command["member_id"],
        "name": command["name"],
        "age": command["age"],
        "gender": command["gender"],
        "has_disability": bool(command.get("has_disability", False)),
    }

    state["households"][household_id]["members"].append(member)
    if member["has_disability"]:
        state["households"][household_id]["has_disability"] = True

    print("Member added successfully")


# Apply for a job card
def apply_job_card(command, state):
    household_id = command["household_id"]

    if household_id not in state["households"]:
        raise ValueError("Household not found")

    if household_id in state["job_cards"]:
        raise ValueError("Job card application already exists")

    application_date = date.fromisoformat(command["application_date"])

    state["job_cards"][household_id] = {
        "household_id": household_id,
        "status": "APPLIED",
        "application_date": application_date.isoformat(),
        "issue_date": None,
        "issued_on_time": None,
        "issue_delay_days": None,
    }

    print("Job card application submitted")


# Issue a job card
def issue_job_card(command, state):
    household_id = command["household_id"]

    if household_id not in state["job_cards"]:
        raise ValueError("Job card application not found")

    card = state["job_cards"][household_id]

    if card["status"] != "APPLIED":
        raise ValueError("Invalid job card status")

    issue_date = date.fromisoformat(command["issue_date"])
    application_date = date.fromisoformat(card["application_date"])

    if issue_date < application_date:
        raise ValueError("Issue date cannot be before application date")

    days = (issue_date - application_date).days

    card["status"] = "ISSUED"
    card["issue_date"] = issue_date.isoformat()
    card["issued_on_time"] = days <= 15
    card["issue_delay_days"] = max(0, days - 15)

    print("Job card issued successfully")


# Change job card status
def change_status(command, state, new_status):
    household_id = command["household_id"]

    if household_id not in state["job_cards"]:
        raise ValueError("Job card not found")

    card = state["job_cards"][household_id]
    old_status = card["status"]

    allowed_changes = {
        "ISSUED": "ACTIVE",
        "ACTIVE": "SUSPENDED",
        "SUSPENDED": "DELETED",
    }

    if allowed_changes.get(old_status) != new_status:
        raise ValueError("Invalid status change")

    card["status"] = new_status

    # Cancel open allocations (and open demands if suspended/deleted)
    if new_status in ("SUSPENDED", "DELETED"):
        for allocation in state["allocations"]:
            if (allocation["household_id"] == household_id
                    and allocation["status"] == "OPEN"):
                allocation["status"] = "CANCELLED"

        for demand in state["demands"].values():
            if (demand["household_id"] == household_id
                    and demand["status"] in ("PENDING", "PARTIAL")):
                demand["status"] = "CANCELLED"

    print("Job card status changed to", new_status)


# Check whether job card is active
def is_job_card_active(household_id, state):
    return (
        household_id in state["job_cards"]
        and state["job_cards"][household_id]["status"] == "ACTIVE"
    )


# Connect commands to functions
def handle_command(command, state):
    command_type = command["type"]

    if command_type == "HOUSEHOLD_REGISTER":
        register_household(command, state)

    elif command_type == "HOUSEHOLD_MEMBER_ADD":
        add_member(command, state)

    elif command_type == "JOB_CARD_APPLY":
        apply_job_card(command, state)

    elif command_type == "JOB_CARD_ISSUE":
        issue_job_card(command, state)

    elif command_type == "JOB_CARD_ACTIVATE":
        change_status(command, state, "ACTIVE")

    elif command_type == "JOB_CARD_SUSPEND":
        change_status(command, state, "SUSPENDED")

    elif command_type == "JOB_CARD_DELETE":
        change_status(command, state, "DELETED")

    else:
        raise ValueError("Unknown command")
