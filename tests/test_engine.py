import unittest
from datetime import date, timedelta

from main import run_commands


def setup_household(cmds, hh_id, members, block_id="B001", category="OTHER",
                    women_headed=False, has_disability=False, forest_rights_st=False,
                    activate=True):
    cmds.append({
        "type": "HOUSEHOLD_REGISTER",
        "household_id": hh_id,
        "village": "V1",
        "block_id": block_id,
        "category": category,
        "women_headed": women_headed,
        "has_disability": has_disability,
        "forest_rights_st": forest_rights_st,
    })
    for m_id, name, age, gender in members:
        cmds.append({
            "type": "HOUSEHOLD_MEMBER_ADD",
            "household_id": hh_id,
            "member_id": m_id,
            "name": name,
            "age": age,
            "gender": gender,
        })
    cmds.append({"type": "JOB_CARD_APPLY", "household_id": hh_id, "application_date": "2026-04-01"})
    cmds.append({"type": "JOB_CARD_ISSUE", "household_id": hh_id, "issue_date": "2026-04-10"})
    if activate:
        cmds.append({"type": "JOB_CARD_ACTIVATE", "household_id": hh_id})


def setup_work(cmds, work_id, gp_id="GP001", distance_km=3, daily_capacity=10,
               labour_cost=60000, material_cost=40000, task_quantity=100, fy="2026-2027"):
    cmds.append({
        "type": "WORK_REGISTER",
        "work_id": work_id,
        "name": f"Work {work_id}",
        "gram_panchayat_id": gp_id,
        "site": f"Site {work_id}",
        "distance_km": distance_km,
        "daily_capacity": daily_capacity,
        "labour_cost": labour_cost,
        "material_cost": material_cost,
        "task_quantity": task_quantity,
        "fy": fy,
    })
    cmds.append({"type": "WORK_APPROVE", "work_id": work_id, "fy": fy})


class TestMgnregaEngine(unittest.TestCase):

    def test_job_card_lifecycle_and_suspension_cancels_allocations(self):
        cmds = []
        setup_household(cmds, "H1", [("M1", "Asha", 30, "F")], activate=False)
        # Demand before ACTIVE should fail
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1"], "days_requested": 5,
            "demand_date": "2026-04-12", "preferred_start_date": "2026-04-12",
        })
        state = run_commands(cmds, generate_report=False)
        self.assertEqual(len(state["errors"]), 1)
        self.assertNotIn("D1", state["demands"])

        # Activate, allocate, then suspend -> open allocations cancelled
        cmds = []
        setup_household(cmds, "H1", [("M1", "Asha", 30, "F")])
        setup_work(cmds, "W1")
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1"], "days_requested": 5,
            "demand_date": "2026-04-12", "preferred_start_date": "2026-04-12",
        })
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-04-12"})
        cmds.append({"type": "JOB_CARD_SUSPEND", "household_id": "H1"})
        state = run_commands(cmds, generate_report=False)
        self.assertEqual(state["errors"], [])
        self.assertEqual(state["allocations"][0]["status"], "CANCELLED")
        self.assertEqual(state["demands"]["D1"]["status"], "CANCELLED")

    def test_labour_material_40_percent_ratio_per_gp_and_fy(self):
        cmds = []
        # Exact 40% passes
        setup_work(cmds, "W1", gp_id="GP1", labour_cost=60000, material_cost=40000, fy="2026-2027")
        # Adding material-heavy work in same GP & FY fails
        cmds.append({
            "type": "WORK_REGISTER", "work_id": "W2", "name": "Culvert",
            "gram_panchayat_id": "GP1", "site": "S2", "distance_km": 2,
            "daily_capacity": 5, "labour_cost": 1000, "material_cost": 5000,
            "task_quantity": 10, "fy": "2026-2027",
        })
        cmds.append({"type": "WORK_APPROVE", "work_id": "W2", "fy": "2026-2027"})
        # Same work in next FY passes if <= 40% in that FY
        setup_work(cmds, "W3", gp_id="GP1", labour_cost=60000, material_cost=40000, fy="2027-2028")
        state = run_commands(cmds, generate_report=False)
        self.assertEqual(state["works"]["W1"]["status"], "APPROVED")
        self.assertEqual(state["works"]["W2"]["status"], "REGISTERED")
        self.assertEqual(state["works"]["W3"]["status"], "APPROVED")
        self.assertEqual(len(state["errors"]), 1)

    def test_priority_ordering_and_distance_preference_and_transport_wage(self):
        cmds = []
        # Register in reverse priority order with same demand date
        setup_household(cmds, "H_GEN", [("M_GEN", "Gen", 25, "F")], category="OTHER")
        setup_household(cmds, "H_PWD", [("M_PWD", "Pwd", 25, "F")], has_disability=True)
        setup_household(cmds, "H_WH", [("M_WH", "Wh", 25, "F")], women_headed=True)
        setup_household(cmds, "H_SC", [("M_SC", "Sc", 25, "F")], category="SC")

        setup_work(cmds, "W_NEAR", distance_km=3, daily_capacity=2, task_quantity=100)
        setup_work(cmds, "W_FAR", distance_km=7, daily_capacity=5, task_quantity=100)

        for hh, m, d in [("H_GEN", "M_GEN", "D_GEN"), ("H_PWD", "M_PWD", "D_PWD"),
                         ("H_WH", "M_WH", "D_WH"), ("H_SC", "M_SC", "D_SC")]:
            cmds.append({
                "type": "WORK_DEMAND", "household_id": hh, "demand_id": d,
                "member_ids": [m], "days_requested": 1,
                "demand_date": "2026-05-01", "preferred_start_date": "2026-05-01",
            })

        # Trying far work before near work is full allocates 0
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W_FAR", "work_date": "2026-05-01"})
        state_early = run_commands(cmds, generate_report=False)
        self.assertEqual(len(state_early["allocations"]), 0)

        # Allocate near (cap 2) -> gets SC and WH; then far (cap 5) -> gets PWD and GEN
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W_NEAR", "work_date": "2026-05-01"})
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W_FAR", "work_date": "2026-05-01"})
        cmds.append({"type": "MUSTER_CREATE", "muster_id": "MFAR", "work_id": "W_FAR", "start_date": "2026-05-01"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "MFAR", "member_id": "M_PWD", "work_date": "2026-05-01"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "MFAR", "member_id": "M_GEN", "work_date": "2026-05-01"})
        cmds.append({"type": "MEASUREMENT_RECORD", "muster_id": "MFAR", "work_date": "2026-05-01", "measured_output": 200})
        cmds.append({"type": "MUSTER_CLOSE", "muster_id": "MFAR"})
        cmds.append({"type": "WAGE_CALCULATE", "muster_id": "MFAR"})

        state = run_commands(cmds, generate_report=False)
        self.assertEqual(state["errors"], [])
        near_members = [a["member_id"] for a in state["allocations"] if a["work_id"] == "W_NEAR"]
        far_members = [a["member_id"] for a in state["allocations"] if a["work_id"] == "W_FAR"]
        self.assertEqual(near_members, ["M_SC", "M_WH"])
        self.assertEqual(far_members, ["M_PWD", "M_GEN"])
        # 370 * 1.10 = 407.00 per worker on >5km site
        self.assertEqual(state["wages"][0]["wage"], 407.0)
        self.assertEqual(state["muster_totals"]["MFAR"], 814.0)

    def test_edge_case_women_one_third_when_only_one_woman_demands(self):
        cmds = []
        setup_household(cmds, "H1", [
            ("W1", "Sita", 25, "F"),
            ("M1", "Ram", 28, "M"),
            ("M2", "Shyam", 30, "M"),
            ("M3", "Mohan", 32, "M"),
            ("M4", "Rohan", 34, "M"),
            ("M5", "Karan", 36, "M"),
        ])
        setup_work(cmds, "W1", daily_capacity=10)
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1", "M2", "M3", "M4", "M5", "W1"],
            "days_requested": 1,
            "demand_date": "2026-05-01", "preferred_start_date": "2026-05-01",
        })
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-05-01"})
        state = run_commands(cmds, generate_report=False)
        allocated = [a["member_id"] for a in state["allocations"]]
        self.assertEqual(allocated, ["M1", "M2", "W1"])
        self.assertEqual(len(allocated), 3)

    def test_edge_case_measured_output_above_task_quantity_capped(self):
        cmds = []
        setup_household(cmds, "H1", [("M1", "A", 25, "F"), ("M2", "B", 26, "F")])
        setup_work(cmds, "W1", distance_km=3, task_quantity=50)
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1", "M2"], "days_requested": 1,
            "demand_date": "2026-05-01", "preferred_start_date": "2026-05-01",
        })
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-05-01"})
        cmds.append({"type": "MUSTER_CREATE", "muster_id": "M_CAP", "work_id": "W1", "start_date": "2026-05-01"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "M_CAP", "member_id": "M1", "work_date": "2026-05-01"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "M_CAP", "member_id": "M2", "work_date": "2026-05-01"})
        # Group output 200 -> 100 per worker (> task_quantity 50) -> capped at 370
        cmds.append({"type": "MEASUREMENT_RECORD", "muster_id": "M_CAP", "work_date": "2026-05-01", "measured_output": 200})
        cmds.append({"type": "MUSTER_CLOSE", "muster_id": "M_CAP"})
        cmds.append({"type": "WAGE_CALCULATE", "muster_id": "M_CAP"})
        state = run_commands(cmds, generate_report=False)
        self.assertEqual([w["wage"] for w in state["wages"]], [370.0, 370.0])
        self.assertEqual(state["muster_totals"]["M_CAP"], 740.0)

    def test_edge_case_worker_added_to_second_muster_same_date(self):
        cmds = []
        setup_household(cmds, "H1", [("M1", "A", 25, "F")])
        setup_work(cmds, "W1")
        setup_work(cmds, "W2")
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1"], "days_requested": 2,
            "demand_date": "2026-05-01", "preferred_start_date": "2026-05-01",
        })
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-05-01"})
        cmds.append({"type": "MUSTER_CREATE", "muster_id": "MU1", "work_id": "W1", "start_date": "2026-05-01"})
        cmds.append({"type": "MUSTER_CREATE", "muster_id": "MU2", "work_id": "W1", "start_date": "2026-05-01"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "MU1", "member_id": "M1", "work_date": "2026-05-01"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "MU2", "member_id": "M1", "work_date": "2026-05-01"})
        state = run_commands(cmds, generate_report=False)
        self.assertEqual(len(state["errors"]), 1)
        self.assertIn("two musters", state["errors"][0])

    def test_edge_case_payment_day_15_vs_day_16(self):
        def run_with_pay_offset(offset_days):
            cmds = []
            setup_household(cmds, "H1", [("M1", "A", 25, "F")])
            setup_work(cmds, "W1", task_quantity=100)
            cmds.append({
                "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
                "member_ids": ["M1"], "days_requested": 1,
                "demand_date": "2026-05-01", "preferred_start_date": "2026-05-01",
            })
            cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-05-01"})
            cmds.append({"type": "MUSTER_CREATE", "muster_id": "MU1", "work_id": "W1", "start_date": "2026-05-01"})
            cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "MU1", "member_id": "M1", "work_date": "2026-05-01"})
            cmds.append({"type": "MEASUREMENT_RECORD", "muster_id": "MU1", "work_date": "2026-05-01", "measured_output": 100})
            cmds.append({"type": "MUSTER_CLOSE", "muster_id": "MU1", "close_date": "2026-05-07"})
            cmds.append({"type": "WAGE_CALCULATE", "muster_id": "MU1"})
            pay_date = (date(2026, 5, 7) + timedelta(days=offset_days)).isoformat()
            cmds.append({"type": "PAYMENT_RECORD", "muster_id": "MU1", "payment_date": pay_date})
            return run_commands(cmds, generate_report=False)

        s15 = run_with_pay_offset(15)
        self.assertEqual(s15["compensations"][0]["delay_days"], 0)
        self.assertEqual(s15["compensations"][0]["amount"], 0.0)

        s16 = run_with_pay_offset(16)
        self.assertEqual(s16["compensations"][0]["delay_days"], 1)
        # 370 * 0.0005 * 1 = 0.185 -> rounded half-up per muster to 0.19
        self.assertEqual(s16["compensations"][0]["amount"], 0.19)

    def test_edge_case_household_reaches_100_days_on_day_4_of_7_day_muster(self):
        cmds = []
        # 2 members working 48 days prior = 96 person-days used
        setup_household(cmds, "H1", [("M1", "A", 25, "F"), ("M2", "B", 26, "F")])
        setup_work(cmds, "W1", daily_capacity=10, task_quantity=100)
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D_HIST",
            "member_ids": ["M1", "M2"], "days_requested": 48,
            "demand_date": "2026-04-10", "preferred_start_date": "2026-04-10",
        })
        start = date(2026, 4, 10)
        # Build 8 weekly musters of 6 days each (48 days * 2 members = 96 days)
        for wk in range(8):
            wk_start = start + timedelta(days=wk * 7)
            m_id = f"MH{wk}"
            for d_off in range(6):
                d_str = (wk_start + timedelta(days=d_off)).isoformat()
                cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": d_str})
            cmds.append({"type": "MUSTER_CREATE", "muster_id": m_id, "work_id": "W1", "start_date": wk_start.isoformat()})
            for d_off in range(6):
                d_str = (wk_start + timedelta(days=d_off)).isoformat()
                cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": m_id, "member_id": "M1", "work_date": d_str})
                cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": m_id, "member_id": "M2", "work_date": d_str})
                cmds.append({"type": "MEASUREMENT_RECORD", "muster_id": m_id, "work_date": d_str, "measured_output": 200})
            cmds.append({"type": "MUSTER_CLOSE", "muster_id": m_id})

        # Now H1 has 96 days used. M1 demands 6 days in a 7-day muster -> hits 100 on day 4!
        muster_start = start + timedelta(days=8 * 7)
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D_MID",
            "member_ids": ["M1"], "days_requested": 6,
            "demand_date": muster_start.isoformat(), "preferred_start_date": muster_start.isoformat(),
        })
        for d_off in range(6):
            cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": (muster_start + timedelta(days=d_off)).isoformat()})
        cmds.append({"type": "MUSTER_CREATE", "muster_id": "M_CROSS", "work_id": "W1", "start_date": muster_start.isoformat()})
        for d_off in range(6):
            d_str = (muster_start + timedelta(days=d_off)).isoformat()
            cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "M_CROSS", "member_id": "M1", "work_date": d_str})
            cmds.append({"type": "MEASUREMENT_RECORD", "muster_id": "M_CROSS", "work_date": d_str, "measured_output": 100})
        cmds.append({"type": "MUSTER_CLOSE", "muster_id": "M_CROSS"})
        cmds.append({"type": "WAGE_CALCULATE", "muster_id": "M_CROSS"})

        state = run_commands(cmds, generate_report=False)
        self.assertEqual(state["errors"], [])
        cross_wages = [w for w in state["wages"] if w["muster_id"] == "M_CROSS"]
        self.assertEqual([w["funding_status"] for w in cross_wages], [
            "SCHEME_FUNDED", "SCHEME_FUNDED", "SCHEME_FUNDED", "SCHEME_FUNDED",
            "STATE_FUNDED", "STATE_FUNDED",
        ])
        # Only the 4 SCHEME_FUNDED days are included in scheme wages (4 * 370 = 1480)
        self.assertEqual(state["muster_totals"]["M_CROSS"], 1480.0)

    def test_edge_case_drought_notification_after_100_days_used(self):
        cmds = []
        setup_household(cmds, "H1", [("M1", "A", 25, "F"), ("M2", "B", 26, "F")], block_id="B001")
        setup_work(cmds, "W1", daily_capacity=10)
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1", "M2"], "days_requested": 55,
            "demand_date": "2026-04-10", "preferred_start_date": "2026-04-10",
        })
        start = date(2026, 4, 10)
        # 50 days * 2 members = 100 days used (9 weeks: 8*6 + 2)
        day_count = 0
        wk = 0
        while day_count < 50:
            wk_start = start + timedelta(days=wk * 7)
            m_id = f"MD{wk}"
            days_in_wk = min(6, 50 - day_count)
            for d_off in range(days_in_wk):
                cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": (wk_start + timedelta(days=d_off)).isoformat()})
            cmds.append({"type": "MUSTER_CREATE", "muster_id": m_id, "work_id": "W1", "start_date": wk_start.isoformat()})
            for d_off in range(days_in_wk):
                d_str = (wk_start + timedelta(days=d_off)).isoformat()
                cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": m_id, "member_id": "M1", "work_date": d_str})
                cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": m_id, "member_id": "M2", "work_date": d_str})
            cmds.append({"type": "MUSTER_CLOSE", "muster_id": m_id})
            day_count += days_in_wk
            wk += 1

        # Before drought notification: 100/100 used, cannot allocate on 2026-07-01
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-07-01"})
        s_before = run_commands(cmds, generate_report=False)
        self.assertFalse(any(a["work_date"] == "2026-07-01" for a in s_before["allocations"]))

        # Drought notification arrives on 2026-07-02 -> limit rises to 150!
        cmds.append({"type": "DROUGHT_NOTIFICATION", "block_id": "B001", "date": "2026-07-02"})
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W1", "work_date": "2026-07-02"})
        cmds.append({"type": "MUSTER_CREATE", "muster_id": "M_POST", "work_id": "W1", "start_date": "2026-07-02"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "M_POST", "member_id": "M1", "work_date": "2026-07-02"})
        cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": "M_POST", "member_id": "M2", "work_date": "2026-07-02"})
        cmds.append({"type": "MUSTER_CLOSE", "muster_id": "M_POST"})
        s_after = run_commands(cmds, generate_report=False)
        self.assertEqual(s_after["errors"], [])
        post_recs = [
            r for r in s_after["entitlements"]["H1"]["2026-2027"]
            if r["date"] == "2026-07-02"
        ]
        self.assertEqual(len(post_recs), 2)
        self.assertTrue(all(r["status"] == "SCHEME_FUNDED" for r in post_recs))

    def test_edge_case_20_march_demand_crosses_into_new_fy(self):
        cmds = []
        setup_household(cmds, "H1", [("M1", "A", 25, "F"), ("M2", "B", 26, "F")])
        setup_work(cmds, "W_OLD", fy="2025-2026")
        setup_work(cmds, "W_NEW", fy="2026-2027")

        # Exhaust 100 days in FY 2025-2026 using 2025-04-01..
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D_OLD",
            "member_ids": ["M1", "M2"], "days_requested": 50,
            "demand_date": "2025-04-05", "preferred_start_date": "2025-04-05",
        })
        start = date(2025, 4, 5)
        day_count = 0
        wk = 0
        while day_count < 50:
            wk_start = start + timedelta(days=wk * 7)
            m_id = f"MO{wk}"
            days_in_wk = min(6, 50 - day_count)
            for d_off in range(days_in_wk):
                cmds.append({"type": "ALLOCATE_WORK", "work_id": "W_OLD", "work_date": (wk_start + timedelta(days=d_off)).isoformat()})
            cmds.append({"type": "MUSTER_CREATE", "muster_id": m_id, "work_id": "W_OLD", "start_date": wk_start.isoformat()})
            for d_off in range(days_in_wk):
                d_str = (wk_start + timedelta(days=d_off)).isoformat()
                cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": m_id, "member_id": "M1", "work_date": d_str})
                cmds.append({"type": "ATTENDANCE_RECORD", "muster_id": m_id, "member_id": "M2", "work_date": d_str})
            cmds.append({"type": "MUSTER_CLOSE", "muster_id": m_id})
            day_count += days_in_wk
            wk += 1

        # Demand on 20 March 2026 -> 15-day deadline is 2026-04-04 (new FY 2026-2027!)
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D_MAR20",
            "member_ids": ["M1"], "days_requested": 40,
            "demand_date": "2026-03-20", "preferred_start_date": "2026-03-20",
        })
        # On 2026-03-25 (old FY exhausted), cannot allocate
        cmds.append({"type": "ALLOCATE_WORK", "work_id": "W_OLD", "work_date": "2026-03-25"})
        # On 2026-04-06 (past deadline 2026-04-04, in new FY 2026-2027), check allowance for 2 days (Apr 5 & Apr 6)
        cmds.append({"type": "ALLOWANCE_CALCULATE", "demand_id": "D_MAR20", "calculation_date": "2026-04-06"})
        state = run_commands(cmds, generate_report=False)
        self.assertEqual(state["errors"], [])
        self.assertEqual(state["demands"]["D_MAR20"]["work_deadline"], "2026-04-04")
        self.assertFalse(any(a["work_date"] == "2026-03-25" for a in state["allocations"]))
        # 2 days at 25% of 370 = 2 * 92.50 = 185.0
        self.assertEqual(state["allowances"][0]["eligible_days"], 2)
        self.assertEqual(state["allowances"][0]["amount"], 185.0)
        # Allowance does NOT consume 2026-2027 entitlement
        self.assertEqual(state["entitlements"]["H1"].get("2026-2027", []), [])

    def test_allowance_rates_25_and_50_percent_and_entitlement_cap(self):
        cmds = []
        setup_household(cmds, "H1", [("M1", "A", 25, "F")])
        cmds.append({
            "type": "WORK_DEMAND", "household_id": "H1", "demand_id": "D1",
            "member_ids": ["M1"], "days_requested": 35,
            "demand_date": "2026-04-01", "preferred_start_date": "2026-04-01",
        })
        # Deadline = 2026-04-16; allowance_start = 2026-04-17; 40 days later = 2026-05-26
        # Capped at days_requested=35: 30 * 92.50 + 5 * 185.00 = 2775 + 925 = 3700.0
        cmds.append({"type": "ALLOWANCE_CALCULATE", "demand_id": "D1", "calculation_date": "2026-05-26"})
        state = run_commands(cmds, generate_report=False)
        self.assertEqual(state["allowances"][0]["eligible_days"], 35)
        self.assertEqual(state["allowances"][0]["amount"], 3700.0)


if __name__ == "__main__":
    unittest.main()
