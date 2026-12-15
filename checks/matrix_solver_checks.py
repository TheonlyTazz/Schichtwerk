"""Synthetic, database-free checks for the generic matrix optimizer."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import matrix_solver
from matrix_solver import solve, validate_result, monthly_target_minutes


def constraints(**updates):
    value = {"maxConsecutiveDays": None, "maxDaysPerWeek": None,
             "maxMinutesPerWeek": None, "allowedWeekdays": list(range(1, 8))}
    value.update(updates)
    return value


def employee(ident="person", **updates):
    value = {"id": ident, "name": "Synthetic person", "roleIds": ["role"],
             "active": True, "weeklyTargetMinutes": None, "constraints": constraints(),
             "unavailableDates": []}
    value.update(updates)
    return value


def shift(ident="morning", start="08:00", end="10:00"):
    return {"id": ident, "code": ident, "name": ident, "start": start, "end": end,
            "planRow": "Operativ", "companionShiftIds": [], "breakMinutes": 0, "allRoles": False, "roleIds": ["role"]}


def rule(ident="need", **updates):
    value = {"id": ident, "name": ident, "enabled": True, "scope": "day",
             "metric": "employees", "min": 1, "max": 1, "roleIds": [],
             "shiftIds": [], "weekdays": list(range(1, 8)), "dates": ["2027-02-01"]}
    value.update(updates)
    return value


def fixture():
    return {"schemaVersion": 6, "month": "2027-02",
            "roles": [{"id": "role", "name": "Generic role", "constraints": constraints()}],
            "employees": [], "shifts": [shift()], "rules": [], "assignments": [],
            "settings": {"preferredDaysPerWeek": None, "maxConsecutiveDays": 11,"minRestMinutes": 660, "maxMinutesPerDay": 600, "objective": "demand"}}


def assignment(ident, shift_id="morning", date="2027-02-01", **updates):
    value = {"id": ident, "employeeId": "person", "shiftId": shift_id, "date": date, "locked": True}
    value.update(updates)
    return value


def grouped_fixture():
    value = fixture()
    value["schemaVersion"] = 8
    value["settings"].update(targetCalendar="weekdays", targetExcludedDates=["2027-02-07"])
    value["roles"].extend([{"id": ident, "name": ident, "constraints": constraints()}
                           for ident in ("close", "trainee")])
    value["shifts"].extend([
        {**shift("closing", "12:00", "14:00"), "roleIds": ["close"]},
        {**shift("admin", "14:00", "15:00"), "allRoles": True, "roleIds": []},
        {**shift("trainee", "08:00", "10:00"), "roleIds": ["trainee"]},
    ])
    value["employees"] = [employee("flex", roleIds=["role", "close"]), employee("open"),
                          employee("learner", roleIds=["trainee"])]
    value["rules"] = [
        rule("open", staffingGroup="kueche", roleIds=["role"], shiftIds=["morning"], min=2, max=None,
             dates=["2027-02-07"]),
        rule("close", staffingGroup="kueche", roleIds=["close"], shiftIds=["closing"], min=1, max=None,
             dates=["2027-02-07"]),
    ]
    return value


def wish(person, date="2027-02-01", kind="free", shift_id=None):
    return {"employeeId": person, "date": date, "kind": kind, "shiftId": shift_id}


def wish_fixture():
    value = fixture()
    value["schemaVersion"] = 12
    value["employees"] = [employee(ident, absences=[], offWeekendAnchor=None) for ident in ("person", "other")]
    value["rules"] = [rule(staffingGroup=None)]
    value["settings"].update(targetCalendar="weekdays", targetExcludedDates=[])
    value["wishes"] = []
    return value


class MatrixChecks(unittest.TestCase):
    def test_wishes_break_equal_hours_before_preserving_draft(self):
        value = wish_fixture()
        value["assignments"] = [assignment("keep", locked=False)]
        value["wishes"] = [wish("person"), wish("other", kind="work", shift_id="morning")]
        selected = solve(value)
        self.assertEqual(selected["status"], "optimal")
        self.assertEqual([x["employeeId"] for x in selected["assignments"]], ["other"])
        self.assertEqual(selected["workingMinutes"], 120)
        self.assertEqual(validate_result(value, selected["assignments"]), [])
        # Locked and cutoff-fixed entries remain fixed even when no wish can be honored.
        value["assignments"][0]["locked"] = True
        self.assertEqual(solve(value)["assignments"], value["assignments"])
        value["assignments"][0]["locked"] = False
        self.assertEqual(solve({"plan": value, "fromDate": "2027-02-02"})["assignments"], value["assignments"])
        # A soft request cannot assign a person on a hard day off.
        value["employees"][1]["absences"] = [dict(date="2027-02-01", kind="dayOff", creditMinutes=None)]
        self.assertEqual(solve(value)["assignments"], value["assignments"])

    def test_wish_cannot_add_paid_minutes_or_worsen_contract_deviation(self):
        value = wish_fixture()
        value["shifts"].append(shift("long", "08:00", "12:00"))
        value["wishes"] = [wish("other", kind="work", shift_id="long")]
        result = solve(value)
        self.assertEqual(result["workingMinutes"], 120)
        self.assertEqual([x["shiftId"] for x in result["assignments"]], ["morning"])
        value["settings"]["objective"] = "targets"
        value["employees"][0]["weeklyTargetMinutes"] = 30  # 20 weekdays => 120 minutes.
        value["employees"][1]["weeklyTargetMinutes"] = 0
        value["wishes"] = [wish("other", kind="work"), wish("person")]
        result = solve(value)
        self.assertEqual(result["workingMinutes"], 120)
        self.assertEqual([x["employeeId"] for x in result["assignments"]], ["person"])

    def test_overnight_counts_against_following_free_wish_but_midnight_does_not(self):
        value = wish_fixture()
        value["rules"][0]["shiftIds"] = ["morning"]
        value["shifts"] = [shift("morning", "23:00", "02:00")]
        value["assignments"] = [assignment("before", locked=False)]
        value["wishes"] = [wish("person", "2027-02-02")]
        self.assertEqual([x["employeeId"] for x in solve(value)["assignments"]], ["other"])
        value["shifts"][0]["end"] = "00:00"
        self.assertEqual(solve(value)["assignments"], value["assignments"])

    def test_wishes_reject_duplicate_and_unverified_references(self):
        value = wish_fixture()
        for wishes in ([wish("person"), wish("person", kind="work")],
                       [wish("person", "2027-03-01")], [wish("unknown")],
                       [wish("person", shift_id="morning")],
                       [wish("person", kind="work", shift_id="missing")]):
            value["wishes"] = list(wishes)
            with self.subTest(wishes=wishes), self.assertRaises(matrix_solver.MatrixInputError):
                solve(value)

    def test_wish_limit_does_not_claim_optimality(self):
        value = wish_fixture()
        value["wishes"] = [wish("person")]
        calls = 0
        real = matrix_solver.milp

        def limited(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1: return real(*args, **kwargs)
            return SimpleNamespace(x=None, status=1)

        with patch.object(matrix_solver, "milp", side_effect=limited):
            result = solve(value)
        self.assertGreaterEqual(calls, 2)
        self.assertEqual(result["status"], "feasible")
        self.assertEqual(validate_result(value, result["assignments"]), [])

    def test_cross_month_rest_uses_latest_overnight_end_and_suggests_coverage(self):
        value = fixture()
        value["employees"] = [employee()]
        value["shifts"] += [shift("previous", "23:00", "03:00"), shift("earlier", "18:00", "22:00")]
        value["rules"] = [rule(shiftIds=["morning"])]
        value["assignments"] = [assignment("previous", "previous", "2027-01-31", locked=False),
                                assignment("earlier", "earlier", "2027-01-31", locked=False)]
        baseline = copy.deepcopy(value)
        result = solve(value)
        self.assertEqual(value, baseline)
        self.assertEqual(result["status"], "infeasible")
        self.assertTrue(any("2027-01-31" in item["message"] and "Ruhezeit" in item["message"] for item in result["issues"]))
        value["employees"].append(employee("replacement"))
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual([item["employeeId"] for item in result["assignments"]], ["replacement"])
        self.assertEqual(result["workingMinutes"], 120)
        self.assertEqual(validate_result(value, result["assignments"]), [])
        forced = assignment("bad", locked=False)
        self.assertTrue(any("Ruhezeit" in item["message"] for item in validate_result(value, [forced])))

    def test_cross_month_rest_after_last_day_applies_to_protected_assignment(self):
        value = fixture()
        value["month"] = "2026-12"
        value["employees"] = [employee()]
        value["shifts"] += [shift("closing", "20:00", "21:00"), shift("earliest", "07:59", "09:59")]
        value["assignments"] = [assignment("current", "closing", "2026-12-31"),
                                assignment("next", "earliest", "2027-01-01", locked=False),
                                assignment("later", "morning", "2027-01-01", locked=False)]
        result = solve(value)
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("2027-01-01", result["issues"][0]["message"])
        value["shifts"][-1].update(start="08:00", end="09:59")
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["assignments"], [value["assignments"][0]])
        self.assertEqual(result["workingMinutes"], 60)

    def test_cross_month_rejects_overlap_even_without_minimum_rest(self):
        value = fixture()
        value["employees"] = [employee()]
        value["settings"]["minRestMinutes"] = 0
        value["shifts"] += [shift("overnight", "23:00", "09:00")]
        value["assignments"] = [assignment("last-month", "overnight", "2027-01-31")]
        value["rules"] = [rule(shiftIds=["morning"])]
        self.assertEqual(solve(value)["status"], "infeasible")
        value["shifts"][-1]["end"] = "08:00"
        self.assertEqual(solve(value)["status"], "optimal")

    def test_week_caps_include_next_year_same_iso_week_without_counting_same_day_twice(self):
        value = fixture()
        value["month"] = "2026-12"
        value["employees"] = [employee(constraints=constraints(maxDaysPerWeek=2, maxMinutesPerWeek=150))]
        value["shifts"].append(shift("admin", "10:00", "10:30"))
        value["rules"] = [rule(dates=["2026-12-31"], shiftIds=["morning"])]
        value["assignments"] = [assignment("next", "morning", "2027-01-01", locked=False),
                                assignment("next-admin", "admin", "2027-01-01", locked=False)]
        baseline = copy.deepcopy(value)
        result = solve(value)
        self.assertEqual(value, baseline)
        self.assertEqual(result["status"], "infeasible")
        self.assertTrue(any("2026-W53" in issue["message"] and "270 / 150" in issue["message"]
                            for issue in result["issues"]))
        value["employees"][0]["constraints"]["maxMinutesPerWeek"] = 270
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["workingMinutes"], 120)
        self.assertEqual([x["date"] for x in result["assignments"]], ["2026-12-31"])
        self.assertEqual(validate_result(value, result["assignments"]), [])
        value["employees"][0]["constraints"]["maxDaysPerWeek"] = 1
        self.assertTrue(any("2 / 1" in x["message"] for x in validate_result(value, result["assignments"])))
        value["employees"].append(employee("replacement"))
        self.assertEqual([x["employeeId"] for x in solve(value)["assignments"]], ["replacement"])

    def test_previous_month_week_totals_reduce_available_capacity_for_multiple_days(self):
        value = fixture()
        value["month"] = "2027-01"
        value["employees"] = [employee(constraints=constraints(maxDaysPerWeek=2, maxMinutesPerWeek=240))]
        value["assignments"] = [assignment("prior", date="2026-12-31", locked=False)]
        value["rules"] = [rule(dates=["2027-01-01", "2027-01-02"])]
        # Each candidate fits on its own; together the new work exceeds both caps.
        self.assertEqual(solve(value)["status"], "infeasible")
        value["employees"].append(employee("replacement"))
        result = solve(value)
        self.assertEqual(result["workingMinutes"], 240)
        self.assertEqual(validate_result(value, result["assignments"]), [])
        value["rules"] = [rule(dates=["2027-01-04"])]
        value["employees"] = value["employees"][:1]
        self.assertEqual(solve(value)["status"], "optimal")  # New ISO week.

    def test_protected_shifts_report_combined_week_conflict_and_no_external_only_error(self):
        value = fixture()
        value["month"] = "2027-01"
        value["employees"] = [employee(constraints=constraints(maxDaysPerWeek=2))]
        value["assignments"] = [assignment("prior", date="2026-12-31", locked=False),
                                assignment("first", date="2027-01-01", locked=False),
                                assignment("second", date="2027-01-02", locked=False)]
        result = solve({"plan": value, "fromDate": "2027-01-03"})
        self.assertEqual(result["status"], "infeasible")
        self.assertTrue(any("3 / 2, davon 1" in issue["message"] for issue in result["issues"]))
        value["employees"][0]["constraints"]["maxDaysPerWeek"] = 0
        value["assignments"] = value["assignments"][:1]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["assignments"], [])
        self.assertEqual(validate_result(value, []), [])

    def test_consecutive_limit_checks_right_and_left_continuations(self):
        value = fixture()
        value["month"] = "2027-01"
        value["employees"] = [employee(constraints=constraints(maxConsecutiveDays=3))]
        value["assignments"] = [assignment("prior1", date="2026-12-30", locked=False),
                                assignment("prior2", date="2026-12-31", locked=False),
                                assignment("next1", date="2027-02-01", locked=False),
                                assignment("next2", date="2027-02-02", locked=False)]
        for actual in (["2027-01-01", "2027-01-02"], ["2027-01-30", "2027-01-31"]):
            value["rules"] = [rule(dates=actual)]
            self.assertEqual(solve(value)["status"], "infeasible")
            self.assertTrue(any("4 / 3, davon 2" in issue["message"] for issue in
                validate_result(value, [assignment(day, date=day, locked=False) for day in actual])))
        value["rules"] = [rule(dates=["2027-01-02", "2027-01-30"])]
        self.assertEqual(solve(value)["status"], "optimal")  # Empty start dates break a run.

    def test_consecutive_limit_can_span_both_edges_of_a_short_month(self):
        value = fixture()
        value["settings"]["maxConsecutiveDays"] = 29
        value["employees"] = [employee()]
        value["assignments"] = [assignment("prior", date="2027-01-31", locked=False),
                                assignment("next", date="2027-03-01", locked=False)]
        days = [f"2027-02-{day:02}" for day in range(1, 29)]
        value["rules"] = [rule(dates=days)]
        self.assertEqual(solve(value)["status"], "infeasible")
        value["rules"][0]["dates"] = days[:14] + days[15:]
        self.assertEqual(solve(value)["status"], "optimal")

    def test_boundary_windows_agree_with_calendar_day_reference(self):
        # Exhaust month-edge lengths on both sides; a single visible gap can split the run.
        for before in range(3):
            for after in range(3):
                for cap in (2, 28, 29, 30):
                    for gap in (None, "2027-02-14"):
                        with self.subTest(before=before, after=after, cap=cap, gap=gap):
                            value = fixture()
                            value["settings"]["maxConsecutiveDays"] = cap
                            value["employees"] = [employee()]
                            days = [f"2027-02-{day:02}" for day in range(1, 29)
                                    if f"2027-02-{day:02}" != gap]
                            neighboring = [f"2027-01-{31-i}" for i in range(before)]
                            neighboring += [f"2027-03-{1+i:02}" for i in range(after)]
                            value["rules"] = [rule(dates=days)]
                            value["assignments"] = [assignment(day, date=day, locked=False) for day in neighboring]
                            longest = before + 28 + after if gap is None else max(before + 13, 14 + after)
                            self.assertEqual(solve(value)["status"], "optimal" if longest <= cap else "infeasible")

    def test_replan_from_date_preserves_original_id_and_unlocked_flag(self):
        value = fixture()
        value["employees"] = [employee()]
        value["rules"] = [rule(dates=["2027-02-01", "2027-02-03"])]
        prior = assignment("prior", locked=False)
        future = assignment("future", date="2027-02-03")
        outside = assignment("outside", date="2027-03-01")
        value["assignments"] = [prior, future, outside]
        original = copy.deepcopy(value)
        result = solve({"plan": value, "fromDate": "2027-02-03"})
        self.assertEqual(value, original)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["assignments"], [prior, future])
        self.assertEqual(result["workingMinutes"], 240)
        self.assertEqual(validate_result(value, result["assignments"], from_date="2027-02-03"), [])

    def test_replan_does_not_fill_closed_coverage_gap(self):
        value = fixture()
        value["employees"] = [employee()]
        value["rules"] = [rule()]
        result = solve({"plan": value, "fromDate": "2027-02-02"})
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("früherer Stichtag", result["message"])
        self.assertEqual(result["issues"][0]["date"], "2027-02-01")
        self.assertEqual(solve({"plan": value, "fromDate": "2027-02-01"})["status"], "optimal")

    def test_replan_after_cutoff_does_not_suggest_changing_it_for_unrelated_gap(self):
        value = fixture()
        value["employees"] = [employee(unavailableDates=["2027-02-02"])]
        value["rules"] = [rule(dates=["2027-02-02"])]
        result = solve({"plan": value, "fromDate": "2027-02-02"})
        self.assertEqual(result["status"], "infeasible")
        self.assertNotIn("Stichtag", result["message"])
        self.assertNotIn("Stichtag", result["issues"][0]["message"])

    def test_replan_identifies_protected_group_gap_not_attributable_to_one_rule(self):
        value = grouped_fixture()
        value["employees"].append(employee("extra", roleIds=["role"]))
        value["assignments"] = [
            assignment("a", "morning", "2027-02-07", employeeId="flex", locked=False),
            assignment("b", "morning", "2027-02-07", employeeId="open", locked=False),
            assignment("c", "closing", "2027-02-07", employeeId="flex", locked=False),
        ]
        original = copy.deepcopy(value)
        result = solve({"plan": value, "fromDate": "2027-02-08"})
        self.assertEqual(value, original)
        self.assertEqual(result["status"], "infeasible")
        self.assertEqual(result["assignments"], [])
        self.assertIn("Sperren bleiben bestehen", result["message"])
        self.assertIn("liegt vor dem Stichtag", result["issues"][0]["message"])
        self.assertIn("Besetzungsgruppe", result["issues"][0]["message"])
        self.assertEqual(solve({"plan": value, "fromDate": "2027-02-07"})["status"], "optimal")

    def test_fixed_assignment_diagnoses_exact_eligibility_blocker(self):
        for updates, expected in (
            ({"active": False}, "inaktiv"),
            ({"unavailableDates": ["2027-02-06"]}, "nicht verfügbar"),
            ({"constraints": constraints(allowedWeekdays=[1])}, "Wochentag"),
            ({"roleIds": ["different"]}, "Keine Rolle"),
            ({"offWeekendAnchor": "2027-02-06"}, "freien Wochenende"),
            ({"absences": [{"date": "2027-02-06", "kind": "dayOff", "creditMinutes": None}]}, "Dienstfrei"),
            ({"absences": [{"date": "2027-02-06", "kind": "vacation", "creditMinutes": None}]}, "Urlaub"),
        ):
            for locked in (True, False):
                with self.subTest(expected=expected, locked=locked):
                    value = fixture()
                    value["schemaVersion"] = 10
                    value["settings"].update(targetCalendar="weekdays", targetExcludedDates=[])
                    value["roles"].append({"id": "different", "name": "Other role", "constraints": constraints()})
                    value["employees"] = [employee(**{"absences": [], "offWeekendAnchor": None, **updates})]
                    value["assignments"] = [assignment("prior", date="2027-02-06", locked=locked)]
                    original = copy.deepcopy(value)
                    request = value if locked else {"plan": value, "fromDate": "2027-02-07"}
                    result = solve(request)
                    self.assertEqual(value, original)
                    self.assertEqual(result["status"], "infeasible")
                    self.assertEqual(result["assignments"], [])
                    self.assertNotIn("früherer Stichtag", result["message"])
                    issue = result["issues"][0]
                    self.assertIn(expected, issue["message"])
                    self.assertIn("Gesperrter Einsatz" if locked else "Einsatz vor dem Stichtag", issue["message"])
                    self.assertEqual(issue["date"], "2027-02-06")
                    self.assertEqual(issue["employeeId"], "person")

    def test_replan_counts_rest_from_unlocked_protected_shift(self):
        value = fixture()
        value["employees"] = [employee(), employee("backup")]
        value["shifts"].append(shift("late", "20:00", "23:00"))
        value["rules"] = [rule(dates=["2027-02-02"], shiftIds=["morning"])]
        late = assignment("prior", "late", locked=False)
        value["assignments"] = [late]
        result = solve({"plan": value, "fromDate": "2027-02-02"})
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["assignments"][0], late)
        proposed = [a for a in result["assignments"] if a["date"] == "2027-02-02"]
        self.assertEqual([a["employeeId"] for a in proposed], ["backup"])

    def test_replan_reports_a_fixed_shift_now_incompatible_with_availability(self):
        value = fixture()
        value["employees"] = [employee(unavailableDates=["2027-02-01"])]
        value["assignments"] = [assignment("prior", locked=False)]
        result = solve({"plan": value, "fromDate": "2027-02-02"})
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("Einsatz vor dem Stichtag", result["issues"][0]["message"])

    def test_replan_independent_validation_rejects_mutation_and_insertion(self):
        value = fixture()
        value["employees"] = [employee()]
        value["assignments"] = [assignment("prior", locked=False)]
        issues = validate_result(value, [assignment("prior"), assignment("extra", date="2027-02-02")],
                                 from_date="2027-02-03")
        self.assertEqual([item["message"] for item in issues],
                         ["Einsatz vor dem Stichtag verändert", "Neuer Einsatz vor dem Stichtag"])

    def test_replan_rejects_invalid_scope(self):
        value = fixture()
        for bad in ("2027-01-31", "2027-03-01", "2027-02-29", "2027-02-2", "", None, 2):
            with self.subTest(bad=bad), self.assertRaises(matrix_solver.MatrixInputError):
                solve({"plan": value, "fromDate": bad})
        with self.assertRaises(matrix_solver.MatrixInputError):
            solve({"plan": value, "fromDate": "2027-02-02", "silentRelaxation": True})

    def test_alternating_weekends_remain_paired_across_a_split_month(self):
        value = fixture()
        value["schemaVersion"] = 10
        value["month"] = "2027-08"
        value["settings"].update(targetCalendar="calendarDays", targetExcludedDates=[])
        value["employees"] = [employee("rotating", absences=[], offWeekendAnchor="2027-07-31"),
                              employee("relief", absences=[], offWeekendAnchor=None)]
        days = ["2027-08-01", "2027-08-07", "2027-08-08", "2027-08-14", "2027-08-15"]
        value["rules"] = [{**rule(dates=days), "staffingGroup": None}]
        value["assignments"] = [assignment("eligible", date="2027-08-08", employeeId="rotating")]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        days_by_person = {a["date"]:a["employeeId"] for a in result["assignments"]}
        self.assertEqual(set(days_by_person), set(days))
        self.assertEqual(days_by_person["2027-08-08"], "rotating")
        for day in ("2027-08-01", "2027-08-14","2027-08-15"):
            self.assertEqual(days_by_person[day], "relief")

    def test_weekend_rotation_overnight_and_year_boundary(self):
        value = fixture()
        value["schemaVersion"] = 10
        value["month"] = "2026-12"
        value["settings"].update(targetCalendar="calendarDays", targetExcludedDates=[])
        value["employees"] = [employee(absences=[], offWeekendAnchor="2027-01-09")]
        value["shifts"] = [shift(start="23:00", end="00:01")]
        value["assignments"] = [assignment("locked", date="2026-12-25")]
        self.assertIn("freiem Wochenende am 2026-12-26", solve(value)["issues"][0]["message"])
        self.assertTrue(any("freiem Wochenende" in issue["message"] for issue in validate_result(value, value["assignments"])))
        value["shifts"][0]["end"] = "00:00"
        self.assertEqual(solve(value)["status"], "optimal")
        value["employees"][0]["offWeekendAnchor"] = "2027-01-10"
        with self.assertRaisesRegex(ValueError, "Samstag"):
            solve(value)

    def test_day_off_and_vacation_cannot_fill_sunday_requirements(self):
        value = grouped_fixture()
        value["schemaVersion"] = 9
        for person in value["employees"]:
            person["absences"] = []
        value["employees"].append(employee("third", absences=[]))
        value["employees"].append(employee("relief", absences=[]))
        for kind in ("dayOff", "vacation"):
            with self.subTest(kind=kind):
                value["employees"][-2]["absences"] = [{"date":"2027-02-07", "kind":kind, "creditMinutes":None}]
                result = solve(value)
                self.assertEqual(result["status"], "optimal")
                self.assertNotIn("third", [a["employeeId"] for a in result["assignments"]])
                value["assignments"] = [assignment("invalid", date="2027-02-07", employeeId="third")]
                result = solve(value)
                self.assertEqual(result["status"], "infeasible")
                self.assertIn("Dienstfrei" if kind == "dayOff" else "Urlaub", result["issues"][0]["message"])
                value["assignments"] = []

    def test_only_confirmed_current_month_vacation_reduces_target_work(self):
        value = fixture()
        value["schemaVersion"] = 9
        value["settings"].update(objective="targets", targetCalendar="calendarDays", targetExcludedDates=[])
        person = employee(weeklyTargetMinutes=60, absences=[
            {"date": "2027-02-01", "kind": "vacation", "creditMinutes": 120},
            {"date": "2027-02-02", "kind": "vacation", "creditMinutes": None},
            {"date": "2027-03-01", "kind": "vacation", "creditMinutes": 240},
            {"date": "2027-02-03", "kind": "dayOff", "creditMinutes": None},
        ])
        value["employees"] = [person]
        actual = solve(value)
        self.assertEqual(actual["status"], "optimal")
        self.assertEqual(actual["workingMinutes"], 120)
        person["absences"][0]["creditMinutes"] = 0
        self.assertEqual(solve(value)["workingMinutes"], 240)
        person["absences"][0]["creditMinutes"] = 300
        self.assertEqual(solve(value)["workingMinutes"], 0)

    def test_overnight_into_absence_across_months_and_midnight_boundary(self):
        value = fixture()
        value["schemaVersion"] = 9
        value["settings"].update(targetCalendar="calendarDays", targetExcludedDates=[])
        value["employees"] = [employee(absences=[{"date":"2027-03-01", "kind":"vacation", "creditMinutes":0}])]
        value["shifts"] = [shift(start="23:00", end="00:01")]
        value["assignments"] = [assignment("locked", date="2027-02-28")]
        self.assertIn("Urlaub am 2027-03-01", solve(value)["issues"][0]["message"])
        self.assertTrue(any("Urlaub am 2027-03-01" in i["message"] for i in validate_result(value, value["assignments"])))
        value["shifts"][0]["end"] = "00:00"
        self.assertEqual(solve(value)["status"], "optimal")

    def test_typed_absence_validation(self):
        value = fixture()
        value["schemaVersion"] = 9
        value["settings"].update(targetCalendar="calendarDays", targetExcludedDates=[])
        valid = {"date":"2027-02-01", "kind":"vacation", "creditMinutes":0}
        for entries in [[valid,valid], [{**valid,"kind":"dayOff"}], [{**valid,"kind":"unknown"}],
                        [{**valid,"creditMinutes":1441}], [{**valid,"creditMinutes":True}],
                        [{**valid,"date":"2027-02-29"}]]:
            with self.subTest(entries=entries):
                value["employees"] = [employee(absences=entries)]
                with self.assertRaises(ValueError):
                    solve(value)

    def test_grouped_two_plus_one_needs_three_people_on_sunday(self):
        value = grouped_fixture()
        day = "2027-02-07"
        value["assignments"] = [assignment("trainee-lock", "trainee", day, employeeId="learner"),
                                assignment("admin-lock", "admin", day, employeeId="flex")]
        result = solve(value)
        self.assertEqual(result["status"], "infeasible")
        self.assertEqual(result["assignments"], [])
        self.assertIn("höchstens 2 Plätze besetzbar", result["issues"][0]["message"])
        self.assertEqual(result["issues"][0]["date"], day)
        double_counted = value["assignments"] + [
            assignment("open1", "morning", day, employeeId="flex"),
            assignment("open2", "morning", day, employeeId="open"),
            assignment("close1", "closing", day, employeeId="flex"),
        ]
        self.assertTrue(any("Besetzungsgruppe" in i["message"] for i in validate_result(value, double_counted)))
        value["employees"].append(employee("third"))
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        produced = result["assignments"]
        self.assertEqual(len({a["employeeId"] for a in produced if a["shiftId"] in ("morning", "closing")}), 3)
        self.assertIn(("flex", "closing"), {(a["employeeId"], a["shiftId"]) for a in produced})
        self.assertIn(("flex", "admin"), {(a["employeeId"], a["shiftId"]) for a in produced})
        self.assertEqual({a["id"] for a in produced if a["locked"]}, {"trainee-lock", "admin-lock"})
        self.assertEqual(validate_result(value, produced), [])

    def test_group_scope_and_caps_stay_independent(self):
        value = grouped_fixture()
        value["rules"][1]["staffingGroup"] = "other"
        self.assertEqual(solve(value)["status"], "optimal", "Other groups can reuse a person")
        value["rules"][1]["staffingGroup"] = None
        self.assertEqual(solve(value)["status"], "optimal", "Ungrouped rules keep their old semantics")
        value["rules"][1]["staffingGroup"] = "kueche"
        value["rules"][1]["enabled"] = False
        self.assertEqual(solve(value)["status"], "optimal", "Disabled rules reserve no places")
        value["rules"][0]["max"] = 2
        value["employees"].append(employee("third"))
        value["assignments"] = [
            assignment(e, "morning", "2027-02-07", employeeId=e) for e in ("flex","open","third")
        ]
        result = solve(value)
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("Durch Sperren festgelegt: 3 Personen", result["issues"][0]["message"])

    def test_group_required_filters_and_bounds(self):
        for updates in ({"scope":"week"}, {"metric":"assignments"}, {"min":0}, {"min":None, "max":2},
                        {"min":101}, {"roleIds":[]}, {"shiftIds":[]}, {"staffingGroup":"x\n"}):
            with self.subTest(updates=updates):
                value = grouped_fixture()
                value["rules"][0].update(updates)
                with self.assertRaisesRegex(ValueError, "Besetzungsgruppe"):
                    solve(value)

    def test_group_matching_detects_shared_qualification_bottleneck(self):
        needs = [(1, {"one"}), (1, {"one"}), (1, {"two", "three", "four"})]
        self.assertEqual(matrix_solver._maximum_coverage(needs), 2)
        needs = [(2, {"flex", "open", "third"}), (1, {"flex"})]
        self.assertEqual(matrix_solver._maximum_coverage(needs), 3)

    def test_group_matching_agrees_with_exhaustive_small_graphs(self):
        from itertools import product
        people = ("a", "b", "c")
        for masks in product(range(8), repeat=3):
            sets = [{e for i, e in enumerate(people) if mask & (1 << i)} for mask in masks]
            capacities = [1, 2, 1]
            best = 0
            for plan in product(range(-1, 3), repeat=len(people)):
                if any(index != -1 and e not in sets[index] for e, index in zip(people, plan)):
                    continue
                if any(plan.count(i) > cap for i, cap in enumerate(capacities)):
                    continue
                best = max(best, len(people) - plan.count(-1))
            self.assertEqual(matrix_solver._maximum_coverage(list(zip(capacities, sets))), best)

    def test_contract_calendar_keeps_service_open_and_changes_solver_target(self):
        value = fixture()
        value["schemaVersion"] = 7
        value["employees"] = [employee(weeklyTargetMinutes=30)]
        value["rules"] = [rule()]
        settings = value["settings"]
        settings.update(objective="targets", targetCalendar="weekdays",
                        targetExcludedDates=["2027-02-01", "2027-02-06", "2027-03-01"])
        self.assertEqual(monthly_target_minutes(30, "2027-02", "weekdays", settings["targetExcludedDates"]), 114)
        self.assertEqual(monthly_target_minutes(7, "2027-02", "weekdays", settings["targetExcludedDates"]), 27)
        self.assertEqual(monthly_target_minutes(1500, "2028-02", "weekdays"), 6300)
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual([a["date"] for a in result["assignments"]], ["2027-02-01"])

        # 62-minute shifts straddle the midpoint: target 91 picks one,
        # whereas the old 96-minute target picks two.
        value["rules"] = []
        value["employees"][0]["weeklyTargetMinutes"] = 24
        value["shifts"] = [shift(end="09:02")]
        self.assertEqual(solve(value)["workingMinutes"], 62)
        settings["targetCalendar"] = "calendarDays"
        self.assertEqual(solve(value)["workingMinutes"], 124)

    def test_contract_calendar_rejects_bad_exclusions_and_unknown_mode(self):
        value = fixture()
        value["schemaVersion"] = 7
        settings = value["settings"]
        settings.update(targetCalendar="weekdays", targetExcludedDates=["2027-02-01", "2027-02-01"])
        with self.assertRaises(ValueError):
            solve(value)
        settings["targetExcludedDates"] = ["2027-02-29"]
        with self.assertRaises(ValueError):
            solve(value)
        settings["targetExcludedDates"] = []
        settings["targetCalendar"] = "invalid"
        with self.assertRaises(ValueError):
            solve(value)

    def test_replan_retains_tied_assignments_and_only_changes_ineligible_work(self):
        value = fixture()
        value["employees"] = [employee("alternate"), employee("original", unavailableDates=["2027-02-02"])]
        value["rules"] = [rule(dates=["2027-02-01", "2027-02-02"])]
        value["assignments"] = [
            assignment("retain-id", employeeId="original", locked=False),
            assignment("replace-id", employeeId="original", date="2027-02-02", locked=False),
            assignment("extra-id", employeeId="original", date="2027-02-03", locked=False),
        ]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        by_date = {a["date"]: a for a in result["assignments"]}
        self.assertEqual(set(by_date), {"2027-02-01", "2027-02-02"})
        self.assertEqual(by_date["2027-02-01"]["id"], "retain-id")
        self.assertFalse(by_date["2027-02-01"]["locked"])
        self.assertEqual(by_date["2027-02-02"]["employeeId"], "alternate")
        self.assertNotEqual(by_date["2027-02-02"]["id"], "replace-id")

    def test_replan_timeout_keeps_a_verified_primary_plan(self):
        value = fixture()
        value["employees"] = [employee()]
        value["rules"] = [rule()]
        value["assignments"] = [assignment("keep-id", locked=False)]
        real_milp = matrix_solver.milp
        calls = 0

        def stop_after_primary(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                return real_milp(*args, **kwargs)
            return SimpleNamespace(status=1, x=None)

        with patch("matrix_solver.milp", side_effect=stop_after_primary):
            result = solve(value)
        self.assertEqual(calls, 2)
        self.assertEqual(result["status"], "feasible")
        self.assertEqual(result["assignments"], value["assignments"])
        self.assertEqual(validate_result(value, result["assignments"]), [])

    def test_shortage_report_counts_eligible_people_not_shift_options(self):
        value = fixture()
        value["employees"] = [employee("available"), employee("away", unavailableDates=["2027-02-01"])]
        value["shifts"].append(shift("later", "11:00", "12:00"))
        value["rules"] = [rule(min=2, max=None)]
        original = copy.deepcopy(value)
        with patch("matrix_solver.milp", side_effect=AssertionError("proof needs no MILP")):
            result = solve(value)
        self.assertEqual(value, original)
        self.assertEqual(result["status"], "infeasible")
        self.assertEqual(result["assignments"], [])
        self.assertEqual(result["issues"][0]["date"], "2027-02-01")
        self.assertEqual(result["issues"][0]["ruleId"], "need")
        self.assertIn("höchstens 1", result["issues"][0]["message"])
        self.assertIn("Fehlzahl: mindestens 1", result["issues"][0]["message"])
        value["rules"][0]["metric"] = "assignments"
        self.assertEqual(solve(value)["status"], "optimal")

    def test_report_for_weekly_rule_and_missing_companion(self):
        value = fixture()
        value["employees"] = [employee()]
        value["shifts"].append(shift("admin", "11:00", "12:00"))
        value["roles"].append({"id": "admin", "name": "Generic admin role", "constraints": constraints()})
        value["shifts"][1]["roleIds"] = ["admin"]
        value["shifts"][0]["companionShiftIds"] = ["admin"]
        value["shifts"][1]["companionShiftIds"] = ["morning"]
        value["rules"] = [rule(scope="week", dates=["2027-02-01", "2027-02-02"])]
        result = solve(value)
        issue = result["issues"][0]
        self.assertEqual(result["status"], "infeasible")
        self.assertEqual(issue["ruleId"], "need")
        self.assertNotIn("date", issue)
        self.assertIn("2027-W05", issue["message"])
        self.assertIn("höchstens 0", issue["message"])

    def test_locked_ceiling_and_ineligible_lock_have_concrete_explanations(self):
        value = fixture()
        value["employees"] = [employee()]
        value["assignments"] = [assignment("held")]
        value["rules"] = [rule(min=None, max=0)]
        result = solve(value)
        self.assertIn("Durch Sperren festgelegt: 1 Person", result["issues"][0]["message"])
        self.assertEqual(result["issues"][0]["date"], "2027-02-01")
        value["employees"][0]["unavailableDates"] = ["2027-02-01"]
        result = solve(value)
        self.assertEqual(result["issues"][0]["employeeId"], "person")
        self.assertIn("Gesperrter Einsatz morning", result["issues"][0]["message"])

    def test_joint_rule_conflict_does_not_invent_a_shortage(self):
        value = fixture()
        value["employees"] = [employee()]
        value["rules"] = [rule(), rule("prohibited", min=None, max=0)]
        result = solve(value)
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("keinen eindeutigen Engpass", result["issues"][0]["message"])
        self.assertNotIn("date", result["issues"][0])

    def test_empty_matrix_has_no_hidden_baseline(self):
        value = fixture()
        value["shifts"] = []
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["assignments"], [])

    def test_positive_requirement_with_zero_employees_is_infeasible(self):
        value = fixture(); value["rules"] = [rule()]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_exact_headcount(self):
        value = fixture(); value["employees"] = [employee(), employee("second")]
        value["rules"] = [rule(min=2, max=2)]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 2)

    def test_split_shifts_are_two_assignments_but_one_employee_day(self):
        value = fixture(); value["employees"] = [employee(constraints=constraints(maxDaysPerWeek=1))]
        value["shifts"].append(shift("afternoon", "10:00", "12:00"))
        value["rules"] = [rule(), rule("two-shifts", metric="assignments", min=2, max=2)]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 2)
        self.assertEqual(result["workingMinutes"], 240)

    def test_missing_qualified_role_cannot_be_faked_by_indicator(self):
        value = fixture(); value["employees"] = [employee()]
        value["roles"].append({"id": "management", "name": "Management", "constraints": constraints()})
        value["rules"] = [rule(roleIds=["management"])]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_weekly_management_shift_requirement(self):
        value = fixture(); value["employees"] = [employee()]
        value["rules"] = [rule(scope="week", metric="assignments", min=2, max=2, dates=[])]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 8)

    def test_weekly_day_cap_does_not_become_monthly_cap(self):
        value = fixture(); value["employees"] = [employee(constraints=constraints(maxDaysPerWeek=1))]
        value["rules"] = [rule(scope="week", metric="assignments", dates=[])]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 4)

    def test_stricter_role_weekly_cap_wins(self):
        value = fixture(); value["employees"] = [employee(constraints=constraints(maxDaysPerWeek=4))]
        value["roles"][0]["constraints"]["maxDaysPerWeek"] = 2
        value["rules"] = [rule(scope="week", metric="assignments", min=3, max=3, dates=[])]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_maximum_consecutive_days(self):
        value = fixture(); value["employees"] = [employee(constraints=constraints(maxConsecutiveDays=3))]
        value["rules"] = [rule(dates=[f"2027-02-0{day}" for day in range(1, 5)])]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_locked_unavailability_is_not_dropped(self):
        value = fixture(); value["employees"] = [employee(constraints=constraints(allowedWeekdays=[]))]
        value["assignments"] = [assignment("locked")]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_overnight_overlap_and_same_day_overlap_are_forbidden(self):
        value = fixture(); value["employees"] = [employee()]
        value["settings"]["minRestMinutes"] = 0
        value["shifts"] = [shift("night", "22:00", "06:00"), shift("early", "05:00", "07:00")]
        value["assignments"] = [assignment("one", "night"), assignment("two", "early", "2027-02-02")]
        self.assertEqual(solve(value)["status"], "infeasible")
        value["shifts"] = [shift(), shift("overlap", "09:00", "11:00")]
        value["assignments"] = [assignment("one"), assignment("two", "overlap")]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_targets_use_unbounded_deviation_slack(self):
        value = fixture(); value["employees"] = [employee(weeklyTargetMinutes=90)]
        value["settings"]["objective"] = "targets"
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(result["workingMinutes"], 360)

    def test_candidate_validator_checks_coverage_and_locks(self):
        value = fixture(); value["employees"] = [employee()]
        value["rules"] = [rule()]; value["assignments"] = [assignment("lock")]
        errors = validate_result(value, [])
        self.assertTrue(any("ruleId" in error for error in errors))
        self.assertTrue(any("Gesperrter" in error["message"] for error in errors))

    def test_invalid_references_ranges_and_shapes_are_rejected(self):
        mutations = [lambda x: x["employees"][0].update(roleIds=["missing"]),
                     lambda x: x["rules"].append(rule(min=2, max=1)),
                     lambda x: x["shifts"][0].update(end="08:00"),
                     lambda x: x["settings"].update(maxMinutesPerDay=0),
                     lambda x: x.update(month="2027-+2")]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                value = fixture(); value["employees"] = [employee()]; mutation(value)
                with self.assertRaises(ValueError): solve(value)

    def test_input_and_lock_values_are_preserved(self):
        value = fixture(); value["employees"] = [employee()]
        value["assignments"] = [assignment("keep")]
        original = copy.deepcopy(value)
        result = solve(value)
        self.assertEqual(value, original)
        self.assertIn(value["assignments"][0], result["assignments"])

    def test_candidate_with_unknown_employee_returns_issues(self):
        value = fixture(); value["employees"] = [employee()]
        value["rules"] = [rule()]
        malformed = assignment("bad", employeeId="not-an-employee")
        self.assertTrue(validate_result(value, [malformed]))

    def test_global_consecutive_limit_cannot_be_relaxed_by_person(self):
        value = fixture(); value["employees"] = [employee()]
        value["employees"][0]["constraints"]["maxConsecutiveDays"] = 20
        value["assignments"] = [assignment(f"lock-{day}", date=f"2027-02-{day:02d}", locked=True) for day in range(1,13)]
        self.assertTrue(validate_result(value, value["assignments"]))
        self.assertEqual(solve(value)["status"], "infeasible")
        value["assignments"] = value["assignments"][:11]
        self.assertEqual(solve(value)["status"], "optimal")
        value["employees"][0]["constraints"]["maxConsecutiveDays"] = 3
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_companions_are_same_person_same_day_and_bidirectional(self):
        value = fixture(); value["employees"] = [employee(), employee("second")]
        value["shifts"] = [shift(), shift("admin", "10:00", "10:30")]
        value["shifts"][0]["companionShiftIds"] = ["admin"]
        value["shifts"][1]["companionShiftIds"] = ["morning"]
        value["shifts"][1]["planRow"] = "Verwaltung"
        value["rules"] = [rule(shiftIds=["morning"])]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 2)
        self.assertEqual(len({(item["employeeId"],item["date"]) for item in result["assignments"]}), 1)
        self.assertTrue(validate_result(value, [assignment("one")]))
        self.assertTrue(validate_result(value, [assignment("two", "admin")]))
        value["assignments"] = [assignment("locked", "admin")]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 2)
        value["shifts"][0]["end"] = "10:15"
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_companion_eligibility_and_person_caps_remain_binding(self):
        value = fixture(); value["employees"] = [employee(constraints=constraints(maxMinutesPerWeek=120))]
        value["shifts"] = [shift(), shift("admin", "10:00", "10:30")]
        value["shifts"][0]["companionShiftIds"] = ["admin"]
        value["shifts"][1]["companionShiftIds"] = ["morning"]
        value["rules"] = [rule(shiftIds=["morning"])]
        self.assertEqual(solve(value)["status"], "infeasible")
        value["employees"][0]["constraints"] = constraints()
        value["roles"].append({"id":"other", "name":"Other", "constraints":constraints()})
        value["shifts"][1]["roleIds"] = ["other"]
        self.assertEqual(solve(value)["status"], "infeasible")

    def test_companion_graph_must_be_symmetric_and_known(self):
        value = fixture(); value["shifts"][0]["companionShiftIds"] = ["missing"]
        self.assertRaises(ValueError, solve, value)
        value["shifts"][0]["companionShiftIds"] = ["morning"]
        self.assertRaises(ValueError, solve, value)
        value["shifts"].append(shift("admin", "10:00", "10:30"))
        value["shifts"][0]["companionShiftIds"] = ["admin"]
        self.assertRaises(ValueError, solve, value)

    def test_three_companion_shifts_share_one_headcount(self):
        value = fixture(); value["employees"] = [employee()]
        value["shifts"] = [shift(), shift("admin", "10:00", "10:30"), shift("third", "10:30", "11:00")]
        value["shifts"][0]["companionShiftIds"] = ["admin"]
        value["shifts"][1]["companionShiftIds"] = ["morning", "third"]
        value["shifts"][2]["companionShiftIds"] = ["admin"]
        value["rules"] = [rule(), rule("three", metric="assignments", min=3, max=3)]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 3)
        self.assertEqual(result["workingMinutes"], 180)
        value["employees"].append(employee("second"))
        partial = [assignment("one"), assignment("two", "admin", employeeId="second")]
        self.assertTrue(validate_result(value, partial))

    def test_weekly_target_calendar_prorating(self):
        self.assertEqual(monthly_target_minutes(2310, "2027-02"), 9240)
        self.assertEqual(monthly_target_minutes(2310, "2028-02"), 9570)
        self.assertEqual(monthly_target_minutes(2310, "2027-04"), 9900)
        self.assertEqual(monthly_target_minutes(2310, "2026-12"), 10230)
        self.assertEqual(monthly_target_minutes(0, "2026-12"), 0)
        self.assertEqual(monthly_target_minutes(1, "2026-12"), 4)
        self.assertRaises(ValueError, monthly_target_minutes, -1, "2026-12")

    def test_administration_role_permission_blocks_kitchen_help(self):
        value = fixture()
        value["roles"].append({"id":"management", "name":"Management", "constraints":constraints()})
        value["employees"] = [employee()]
        value["shifts"][0]["roleIds"] = ["management"]
        value["rules"] = [rule()]
        self.assertEqual(solve(value)["status"], "infeasible")
        self.assertTrue(validate_result(value, [assignment("forbidden")]))
        value["employees"][0]["roleIds"].append("management")
        self.assertEqual(solve(value)["status"], "optimal")

    def test_soft_five_day_goal_does_not_add_unneeded_work(self):
        value = fixture(); value["employees"] = [employee()]
        value["settings"]["preferredDaysPerWeek"] = 5
        self.assertEqual(solve(value)["assignments"], [])

    def test_soft_weekly_goal_distributes_days_without_changing_work(self):
        value = fixture(); value["employees"] = [employee()]
        value["settings"]["preferredDaysPerWeek"] = 5
        value["rules"] = [rule(scope="month", metric="assignments", min=20, max=20, dates=[])]
        result = solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]), 20)
        from datetime import date
        weeks = {}
        for item in result["assignments"]:
            week = date.fromisoformat(item["date"]).isocalendar().week
            weeks.setdefault(week,set()).add(item["date"])
        self.assertEqual(sorted(len(days) for days in weeks.values()), [5,5,5,5])
        value["employees"][0]["constraints"]["maxDaysPerWeek"] = 4
        value["rules"][0].update(min=16,max=16)
        result=solve(value)
        self.assertEqual(result["status"], "optimal")
        self.assertEqual(len(result["assignments"]),16)
        self.assertFalse(validate_result(value,result["assignments"]))

    def test_soft_goal_preserves_hour_targets_and_locks(self):
        value=fixture();value["employees"]=[employee(weeklyTargetMinutes=600)]
        value["settings"].update(preferredDaysPerWeek=5,objective="targets")
        value["assignments"]=[assignment("locked")]
        result=solve(value)
        self.assertEqual(result["workingMinutes"],2400)
        self.assertIn("locked",[item["id"] for item in result["assignments"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
