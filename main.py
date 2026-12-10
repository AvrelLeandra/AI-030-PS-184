import json
import sys

import job_card
import work_demand
import work_management
import allocation
import muster_roll
import wage_engine
import allowance_engine
import payment_engine
import entitlement
import reports


# Connect each command to its module
handlers = {
    "HOUSEHOLD_REGISTER": job_card,
    "HOUSEHOLD_MEMBER_ADD": job_card,
    "JOB_CARD_APPLY": job_card,
    "JOB_CARD_ISSUE": job_card,
    "JOB_CARD_ACTIVATE": job_card,
    "JOB_CARD_SUSPEND": job_card,
    "JOB_CARD_DELETE": job_card,

    "WORK_DEMAND": work_demand,
    "WORK_REGISTER": work_management,
    "WORK_APPROVE": work_management,

    "ALLOCATE_WORK": allocation,
    "MUSTER_CREATE": muster_roll,
    "ATTENDANCE_RECORD": muster_roll,
    "MEASUREMENT_RECORD": muster_roll,
    "MUSTER_CLOSE": muster_roll,

    "WAGE_CALCULATE": wage_engine,
    "ALLOWANCE_CALCULATE": allowance_engine,
    "PAYMENT_RECORD": payment_engine,
    "ENTITLEMENT_CHECK": entitlement,
    "DROUGHT_NOTIFICATION": entitlement,
}


def create_initial_state():
    return {
        "households": {},
        "job_cards": {},
        "demands": {},
        "works": {},
        "allocations": [],
        "musters": {},
        "muster_totals": {},
        "wages": [],
        "allowances": [],
        "payments": [],
        "compensations": [],
        "entitlements": {},
        "drought_notifications": [],
        "errors": [],
    }


# Default module-level state for direct script usage
state = create_initial_state()


# Read commands from JSON file
def read_file(filename):
    with open(filename, "r", encoding="utf-8") as file:
        return json.load(file)


# Process one command
def process_command(command, current_state=None):
    target_state = state if current_state is None else current_state
    command_type = command.get("type")

    if command_type not in handlers:
        raise ValueError("Invalid command: " + str(command_type))

    module = handlers[command_type]
    module.handle_command(command, target_state)


# Run a list of commands on a fresh state
def run_commands(commands, generate_report=True):
    local_state = create_initial_state()

    for command in commands:
        try:
            process_command(command, local_state)
        except Exception as error:
            local_state["errors"].append(str(error))
            print("Error:", error)

    if generate_report:
        reports.generate_reports(local_state)

    return local_state


# Run the complete project
def run_project(filename):
    global state
    commands = read_file(filename)
    state = run_commands(commands, generate_report=True)

    print("Project completed!")
    print("Errors:", len(state["errors"]))
    return state


# Start the program
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Please provide an input file.")
    else:
        run_project(sys.argv[1])
