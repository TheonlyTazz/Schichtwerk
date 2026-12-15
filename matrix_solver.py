"""Generic role/rule matrix optimizer (SciPy MILP, no application-specific defaults)."""
from __future__ import annotations

import calendar
import datetime as dt
import math
import re
import time
import uuid
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple, cast

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

JsonMap = Mapping[str, object]


class MatrixInputError(ValueError):
    pass


@dataclass(frozen=True)
class Candidate:
    employee: str
    shift: str
    date: str
    minutes: int
    start: int
    end: int


def _map(x: object, label: str) -> JsonMap:
    if not isinstance(x, Mapping):
        raise MatrixInputError(f"{label} must be an object")
    return cast(JsonMap, x)


def _exact(value: JsonMap, fields: Sequence[str], label: str) -> None:
    if set(value) != set(fields):
        raise MatrixInputError(f"{label} has missing or unknown fields")


def _str(m: JsonMap, k: str) -> str:
    v = m.get(k)
    if not isinstance(v, str) or not v:
        raise MatrixInputError(f"{k} must be a non-empty string")
    return v


def _int(m: JsonMap, k: str, *, nonnegative: bool = True) -> int:
    v = m.get(k)
    if isinstance(v, bool) or not isinstance(v, int) or abs(v)>9007199254740991 or (nonnegative and v < 0):
        raise MatrixInputError(f"{k} must be an integer")
    return v


def _bool(m: JsonMap, k: str) -> bool:
    v = m.get(k)
    if not isinstance(v, bool):
        raise MatrixInputError(f"{k} must be boolean")
    return v


def _list(m: JsonMap, k: str) -> List[object]:
    v = m.get(k)
    if not isinstance(v, list):
        raise MatrixInputError(f"{k} must be an array")
    return v


def _date(s: str) -> dt.date:
    if not isinstance(s, str) or re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) is None:
        raise MatrixInputError(f"invalid date: {s}")
    try:
        return dt.date.fromisoformat(s)
    except ValueError as exc:
        raise MatrixInputError(f"invalid date: {s}") from exc


def _month_days(month: str) -> List[str]:
    if re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month) is None or int(month[:4]) < 1:
        raise MatrixInputError("month must be YYYY-MM")
    try:
        y, m = (int(x) for x in month.split("-"))
        n = calendar.monthrange(y, m)[1]
    except (ValueError, IndexError) as exc:
        raise MatrixInputError("month must be YYYY-MM") from exc
    return [f"{y:04d}-{m:02d}-{d:02d}" for d in range(1, n + 1)]


def _constraints(m: JsonMap) -> Dict[str, object]:
    required = ("maxConsecutiveDays", "maxDaysPerWeek", "maxMinutesPerWeek", "allowedWeekdays")
    _exact(m, required, "constraints")
    if any(k not in m for k in required):
        raise MatrixInputError("constraints has missing fields")
    out: Dict[str, object] = {}
    for k in ("maxConsecutiveDays", "maxDaysPerWeek", "maxMinutesPerWeek"):
        v = m.get(k)
        if v is not None:
            if isinstance(v, bool) or not isinstance(v, int) or not 0<=v<=9007199254740991:
                raise MatrixInputError(f"{k} must be null or a nonnegative integer")
        out[k] = v
    days = _list(m, "allowedWeekdays")
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 or v > 7 for v in days) or len(set(days)) != len(days):
        raise MatrixInputError("allowedWeekdays must contain ISO weekdays 1..7")
    out["allowedWeekdays"] = set(cast(List[int], days))
    return out


def _time_minutes(s: str) -> int:
    if not isinstance(s, str) or re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]",s) is None:
        raise MatrixInputError("shift time must be HH:MM")
    try:
        h, m = int(s[:2]), int(s[3:])
    except ValueError as exc:
        raise MatrixInputError("shift time must be HH:MM") from exc
    if not (0 <= h < 24 and 0 <= m < 60):
        raise MatrixInputError("shift time out of range")
    return h * 60 + m


def _periods(rule: JsonMap, days: Sequence[str]) -> List[Tuple[str, List[str]]]:
    weekdays = cast(List[int], _list(rule, "weekdays"))
    dates = cast(List[str], _list(rule, "dates"))
    selected = [d for d in days if _date(d).isoweekday() in weekdays and (not dates or d in dates)]
    scope = _str(rule, "scope")
    if scope == "day":
        return [(d, [d]) for d in selected]
    if scope == "month":
        return [(days[0][:7], selected)] if selected else []
    if scope != "week":
        raise MatrixInputError("scope must be day, week, or month")
    grouped: Dict[Tuple[int, int], List[str]] = {}
    for d in selected:
        x = _date(d).isocalendar()
        grouped.setdefault((x.year, x.week), []).append(d)
    return [(f"{y}-W{w:02d}", xs) for (y, w), xs in sorted(grouped.items())]


def _prepare(state: JsonMap) -> Tuple[str, List[str], List[JsonMap], List[JsonMap], List[JsonMap], List[JsonMap], List[JsonMap], JsonMap, List[JsonMap]]:
    version = state.get("schemaVersion")
    if type(version) is not int or version not in (6, 7, 8, 9, 10, 12):
        raise MatrixInputError("schemaVersion must be 6, 7, 8, 9, 10 or 12")
    _exact(state, ('schemaVersion','month','roles','employees','shifts','rules','assignments','settings')
           + (('wishes',) if version == 12 else ()), 'planner')
    month = _str(state, "month")
    days = _month_days(month)
    roles = [_map(x, "role") for x in _list(state, "roles")]
    employees = [_map(x, "employee") for x in _list(state, "employees")]
    shifts = [_map(x, "shift") for x in _list(state, "shifts")]
    rules = [_map(x, "rule") for x in _list(state, "rules")]
    assignments = [_map(x, "assignment") for x in _list(state, "assignments")]
    settings = _map(state.get("settings"), "settings")
    ids: Set[str] = set()
    for group, name in ((roles, "role"), (employees, "employee"), (shifts, "shift"), (rules, "rule")):
        ids = set()
        for item in group:
            ident = _str(item, "id")
            if ident in ids: raise MatrixInputError(f"duplicate id: {ident}")
            ids.add(ident)
    for e in employees:
        _exact(e, ("id","name","roleIds","active","weeklyTargetMinutes","constraints","unavailableDates") + (("absences",) if version >= 9 else ()) + (("offWeekendAnchor",) if version >= 10 else ()), "employee")
        _str(e, "name"); _bool(e, "active"); _constraints(_map(e.get("constraints"), "constraints"))
        er = _list(e, "roleIds")
        if not er or any(not isinstance(x, str) or not x for x in er) or len(set(er)) != len(er): raise MatrixInputError("invalid employee roleIds")
        if e.get("weeklyTargetMinutes") is not None:
            monthly_target_minutes(_int(e, "weeklyTargetMinutes"), month)
        unavailable = _list(e, "unavailableDates")
        if any(not isinstance(x, str) for x in unavailable) or len(set(unavailable)) != len(unavailable): raise MatrixInputError("duplicate unavailableDates")
        for d in _list(e, "unavailableDates"):
            if not isinstance(d, str): raise MatrixInputError("unavailableDates must contain dates")
            _date(d)
        if version >= 10 and e["offWeekendAnchor"] is not None:
            if _date(_str(e, "offWeekendAnchor")).isoweekday() != 6:
                raise MatrixInputError("Für den Wochenendrhythmus bitte einen tatsächlich freien Samstag wählen.")
        if version >= 9:
            seen_absences: Set[str] = set()
            for value in _list(e, "absences"):
                absence = _map(value, "absence")
                _exact(absence, ("date", "kind", "creditMinutes"), "absence")
                date = _str(absence, "date")
                _date(date)
                if date in seen_absences: raise MatrixInputError("duplicate typed absence date")
                seen_absences.add(date)
                kind = absence["kind"]
                if kind not in ("dayOff", "vacation"): raise MatrixInputError("invalid absence kind")
                if absence["creditMinutes"] is not None and (kind != "vacation" or _int(absence, "creditMinutes") > 1440):
                    raise MatrixInputError("invalid absence credit")
    role_ids = {cast(str, r["id"]) for r in roles}
    emp_ids = {cast(str, e["id"]) for e in employees}
    for r in roles:
        _exact(r, ("id","name","constraints"), "role")
        _str(r, "name")
        _constraints(_map(r.get("constraints"), "constraints"))
    for e in employees:
        if any(cast(str, x) not in role_ids for x in _list(e, "roleIds")): raise MatrixInputError("employee references unknown role")
    shift_ids: Set[str] = set(); shift_codes: Set[str] = set()
    for s in shifts:
        _exact(s, ("id","code","name","start","end","breakMinutes","allRoles","roleIds","planRow","companionShiftIds"), "shift")
        sid = _str(s, "id"); shift_ids.add(sid); code = _str(s, "code")
        if code in shift_codes: raise MatrixInputError("duplicate shift code")
        shift_codes.add(code); _str(s, "name"); start = _time_minutes(_str(s, "start")); end = _time_minutes(_str(s, "end"));
        if start == end: raise MatrixInputError("shift start and end cannot be equal")
        break_minutes = _int(s, "breakMinutes")
        if break_minutes >= (end if end > start else end + 1440) - start: raise MatrixInputError("shift break must be shorter than elapsed duration")
        _str(s, "planRow")
        _bool(s, "allRoles")
        rs = _list(s, "roleIds")
        if any(not isinstance(x, str) or x not in role_ids for x in rs) or len(set(rs)) != len(rs): raise MatrixInputError("invalid shift roleIds")
        if not s["allRoles"] and not rs: raise MatrixInputError("invalid shift roleIds")
    shift_by_id = {cast(str, item["id"]): item for item in shifts}
    for shift in shifts:
        linked = _list(shift, "companionShiftIds")
        if any(not isinstance(ident, str) for ident in linked) or len(set(linked)) != len(linked): raise MatrixInputError("invalid companion shifts")
        for ident in linked:
            if ident == shift["id"] or ident not in shift_by_id or shift["id"] not in _list(shift_by_id[cast(str,ident)], "companionShiftIds"): raise MatrixInputError("companion shifts must reference each other")
    for r in rules:
        fields = ("id","name","enabled","scope","metric","min","max","roleIds","shiftIds","weekdays","dates")
        _exact(r, fields + (("staffingGroup",) if version >= 8 else ()), "rule")
        _str(r, "name"); _bool(r, "enabled"); _str(r, "scope"); _str(r, "metric")
        if r.get("min") is None and r.get("max") is None: raise MatrixInputError("rule requires min or max")
        for k in ("min", "max"):
            if r.get(k) is not None: _int(r, k)
        if r.get("min") is not None and r.get("max") is not None and cast(int, r["min"]) > cast(int, r["max"]): raise MatrixInputError("rule min exceeds max")
        if r.get("metric") not in ("employees", "assignments") or r.get("scope") not in ("day", "week", "month"): raise MatrixInputError("invalid rule metric or scope")
        for k, valid in (("roleIds", role_ids), ("shiftIds", shift_ids)):
            vals = _list(r, k)
            if any(not isinstance(x, str) or x not in valid for x in vals) or len(set(vals)) != len(vals): raise MatrixInputError(f"invalid rule {k}")
        ws = _list(r, "weekdays")
        if not ws or any(isinstance(x, bool) or not isinstance(x, int) or x < 1 or x > 7 for x in ws) or len(set(ws)) != len(ws): raise MatrixInputError("invalid rule weekdays")
        for d in _list(r, "dates"):
            if not isinstance(d, str): raise MatrixInputError("invalid rule dates")
            _date(d)
        if len(set(_list(r, "dates"))) != len(_list(r, "dates")): raise MatrixInputError("duplicate rule dates")
        group = r.get("staffingGroup")
        if group is not None and (
            not isinstance(group, str) or re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", group) is None
            or r["scope"] != "day" or r["metric"] != "employees" or r["min"] is None
            or not 1 <= cast(int, r["min"]) <= 100 or not r["roleIds"] or not r["shiftIds"]
        ):
            raise MatrixInputError("Besetzungsgruppe erfordert Tagesregel, Personen, Mindestzahl 1–100 und Rollen-/Schichtfilter")
    assignment_ids: Set[str] = set(); assignment_keys: Set[Tuple[str, str, str]] = set()
    for a in assignments:
        _exact(a, ("id","employeeId","shiftId","date","locked"), "assignment")
        _str(a, "id"); eid = _str(a, "employeeId"); sid = _str(a, "shiftId"); ad = _str(a, "date"); _bool(a, "locked")
        if eid not in emp_ids or sid not in shift_ids: raise MatrixInputError("assignment references unknown id")
        if cast(str, a["id"]) in assignment_ids or (eid, sid, ad) in assignment_keys: raise MatrixInputError("duplicate assignment")
        assignment_ids.add(cast(str, a["id"])); assignment_keys.add((eid, sid, ad))
        _date(ad)
    fields = ("minRestMinutes", "maxMinutesPerDay", "objective", "maxConsecutiveDays", "preferredDaysPerWeek")
    if version >= 7:
        fields += ("targetCalendar", "targetExcludedDates")
    _exact(settings, fields, "settings")
    if version >= 7:
        if settings["targetCalendar"] not in ("calendarDays", "weekdays"):
            raise MatrixInputError("invalid targetCalendar")
        excluded = _list(settings, "targetExcludedDates")
        if any(not isinstance(value, str) for value in excluded) or len(set(excluded)) != len(excluded):
            raise MatrixInputError("invalid or duplicate targetExcludedDates")
        for value in excluded:
            _date(cast(str, value))
    else:
        settings = {**settings, "targetCalendar": "calendarDays", "targetExcludedDates": []}
    if settings["preferredDaysPerWeek"] is not None and not 1 <= _int(settings, "preferredDaysPerWeek") <= 7: raise MatrixInputError("preferredDaysPerWeek must be 1 to 7")
    _int(settings, "maxConsecutiveDays");
    if cast(int, settings["maxConsecutiveDays"]) < 1: raise MatrixInputError("maxConsecutiveDays must be positive")
    _int(settings, "minRestMinutes"); _int(settings, "maxMinutesPerDay");
    if cast(int, settings["maxMinutesPerDay"]) <= 0: raise MatrixInputError("maxMinutesPerDay must be positive")
    if settings.get("objective") not in ("demand", "targets"): raise MatrixInputError("invalid objective")
    wishes = [_map(x, "wish") for x in _list(state, "wishes")] if version == 12 else []
    if len(wishes) > min(5000, len(employees) * len(days)):
        raise MatrixInputError("Zu viele Schichtwünsche.")
    seen_wishes: Set[Tuple[str,str]] = set()
    for wish in wishes:
        _exact(wish, ("employeeId", "date", "kind", "shiftId"), "wish")
        key = (_str(wish, "employeeId"), _str(wish, "date"))
        kind, sid = wish["kind"], wish["shiftId"]
        if key[0] not in emp_ids or key[1] not in days or kind not in ("free", "work"):
            raise MatrixInputError("Ungültige Person, Datum oder Art im Schichtwunsch.")
        if sid is not None and (kind != "work" or not isinstance(sid, str) or sid not in shift_ids):
            raise MatrixInputError("Ungültige Wunschschicht.")
        if key in seen_wishes:
            raise MatrixInputError("Pro Person und Tag ist nur ein Schichtwunsch möglich.")
        seen_wishes.add(key)
    return month, days, roles, employees, shifts, rules, assignments, settings, wishes


def monthly_target_minutes(weekly_minutes: int, month: str, mode: str = "calendarDays", excluded_dates: Iterable[str] = ()) -> int:
    if isinstance(weekly_minutes, bool) or not isinstance(weekly_minutes, int) or weekly_minutes < 0 or weekly_minutes * 31 > 9007199254740991:
        raise MatrixInputError("invalid weekly target")
    days = _month_days(month)
    if mode == "weekdays":
        excluded = set(excluded_dates)
        counted = sum(1 for date in days if _date(date).weekday() < 5 and date not in excluded)
        return (weekly_minutes * counted + 2) // 5
    return (weekly_minutes * len(days) + 3) // 7


def _candidate_minutes(s: JsonMap) -> Tuple[int, int, int]:
    start, end = _time_minutes(cast(str, s["start"])), _time_minutes(cast(str, s["end"]))
    raw_end = end if end > start else end + 1440
    minutes = raw_end - start - cast(int, s["breakMinutes"])
    if minutes <= 0: raise MatrixInputError(f"shift {s['id']} has non-positive net duration")
    return minutes, start, raw_end


def _issue(message: str, **kwargs: str) -> Dict[str, object]:
    out: Dict[str, object] = {"severity": "error", "message": message}; out.update(kwargs); return out


def _infeasible(message: str, issues: List[Dict[str, object]]) -> Dict[str, object]:
    return {"status": "infeasible", "message": message, "assignments": [], "issues": issues[:20],
            "workingMinutes": 0}


def _maximum_coverage(needs: Sequence[Tuple[int, Set[str]]]) -> int:
    """Maximum number of required seats fillable by distinct people (capacitated matching)."""
    options: Dict[str, List[int]] = {}
    owners: List[List[str]] = [[] for _ in needs]
    for index, (_, people) in enumerate(needs):
        for employee in sorted(people):
            options.setdefault(employee, []).append(index)

    def allocate(employee: str, seen: Set[int]) -> bool:
        for index in options[employee]:
            if index in seen:
                continue
            seen.add(index)
            seats = owners[index]
            if len(seats) < needs[index][0]:
                seats.append(employee)
                return True
            for seat, previous in enumerate(seats):
                if allocate(previous, seen):
                    seats[seat] = employee
                    return True
        return False

    return sum(allocate(employee, set()) for employee in options)


def _group_issue(day: str, group: str, needed: int, possible: int) -> Dict[str, object]:
    return _issue(f"{day} · Besetzungsgruppe {group}: {needed} verschiedene Personen benötigt, "
                  f"höchstens {possible} Plätze besetzbar. Fehlzahl: mindestens {needed - possible}.",
                  date=day)


def _typed_absences(employee: JsonMap) -> Dict[int, str]:
    return {_date(cast(str, item["date"])).toordinal(): ("Urlaub" if item["kind"] == "vacation" else "Dienstfrei")
            for item in cast(List[JsonMap], employee.get("absences", []))}


def _weekend_anchor(employee: JsonMap) -> Optional[int]:
    value = employee.get("offWeekendAnchor")
    return _date(cast(str, value)).toordinal() if value is not None else None


def _rotation_off(day: int, anchor: Optional[int]) -> bool:
    return anchor is not None and (day - anchor) % 14 in (0, 1)


def _overlapping_absence(absences: Dict[int, str], day: int, end: int, anchor: Optional[int] = None) -> Optional[Tuple[str, str]]:
    for ordinal in (day, day + 1) if end > 1440 else (day,):
        if ordinal in absences:
            return absences[ordinal], dt.date.fromordinal(ordinal).isoformat()
        if ordinal <= dt.date.max.toordinal() and _rotation_off(ordinal, anchor):
            return "freiem Wochenende", dt.date.fromordinal(ordinal).isoformat()
    return None


def _fixed_assignments(existing: Sequence[JsonMap], month: str, from_date: Optional[str]):
    return [a for a in existing
            if cast(str, a["date"])[:7] == month
            and (a["locked"] or (from_date is not None and cast(str, a["date"]) < from_date))]


def _edge_shifts(existing: Sequence[JsonMap], shifts: Mapping[str, JsonMap], month: str) -> Tuple[Dict[str, Tuple[int, str]], Dict[str, Tuple[int, str]]]:
    """For each employee, keep the latest prior end and the earliest later start."""
    prior: Dict[str, Tuple[int, str]] = {}
    later: Dict[str, Tuple[int, str]] = {}
    for item in existing:
        day = cast(str, item["date"])
        if day[:7] == month: continue
        eid = cast(str, item["employeeId"])
        _, start, end = _candidate_minutes(shifts[cast(str, item["shiftId"])])
        base = _date(day).toordinal()*1440
        if day[:7] < month:
            prior[eid] = max(prior.get(eid, (0, "")), (base+end, day))
        else:
            later[eid] = min(later.get(eid, (base+start, day)), (base+start, day))
    return prior, later


def _edge_rest(start: int, end: int, prior: Optional[Tuple[int, str]],
               later: Optional[Tuple[int, str]], rest: int) -> Optional[str]:
    if prior is not None and start-prior[0] < rest:
        return prior[1]
    if later is not None and later[0]-end < rest:
        return later[1]
    return None


def _edge_issue(eid: str, day: str, other_day: str) -> Dict[str, object]:
    return _issue(f"{day}: Ruhezeit zum bestehenden Dienst am {other_day} unterschritten.",
                  employeeId=eid, date=day)


def _outside_work(existing: Sequence[JsonMap], shifts: Mapping[str, JsonMap], month: str) -> Dict[str, Dict[str, int]]:
    """Net minutes by shift start date, with one key per distinct worked date."""
    totals: Dict[str, Dict[str, int]] = {}
    for item in existing:
        day = cast(str, item["date"])
        if day[:7] == month: continue
        per_day = totals.setdefault(cast(str, item["employeeId"]), {})
        minutes, _, _ = _candidate_minutes(shifts[cast(str, item["shiftId"])])
        per_day[day] = per_day.get(day, 0) + minutes
    return totals


def _week_key(day: str) -> Tuple[int, int]:
    iso = _date(day).isocalendar()
    return iso.year, iso.week


def _work_weeks(per_day: Mapping[str, int]) -> Dict[Tuple[int, int], Tuple[int, int]]:
    weeks: Dict[Tuple[int, int], Tuple[int, int]] = {}
    for day, minutes in per_day.items():
        key = _week_key(day)
        count, total = weeks.get(key, (0, 0))
        weeks[key] = (count + 1, total + minutes)
    return weeks


def _boundary_runs(days: List[str], outside: Mapping[str, int]) -> Tuple[int, int]:
    recorded = {_date(day).toordinal() for day in outside}
    first, last = _date(days[0]).toordinal(), _date(days[-1]).toordinal()
    left = right = 0
    while first - left - 1 in recorded: left += 1
    while last + right + 1 in recorded: right += 1
    return left, right


def _cap_issue(eid: str, day: str, limit: str, scope: str, total: int, maximum: int, outside: int) -> Dict[str, object]:
    from_other_months = f", davon {outside} aus anderen Monaten" if outside else ""
    return _issue(f"{scope}: {limit} überschritten ({total} / {maximum}{from_other_months}).",
                  employeeId=eid, date=day)


def _work_limit_issues(eid: str, working: Mapping[str, int], outside: Mapping[str, int],
                       limits: Mapping[str, Optional[int]]) -> List[Dict[str, object]]:
    """Check actual selections independently of candidate pruning and MILP windows."""
    issues: List[Dict[str, object]] = []
    if not working: return issues
    weeks = _work_weeks({**outside, **working})
    carried = _work_weeks(outside)
    days_per_week: Dict[Tuple[int, int], str] = {}
    for day in sorted(working):
        days_per_week.setdefault(_week_key(day), day)
    for (year, week), day in days_per_week.items():
        for index, field, label in ((0, "maxDaysPerWeek", "Arbeitstage pro Woche"),
                                    (1, "maxMinutesPerWeek", "Arbeitsminuten pro Woche")):
            cap = limits[field]
            if cap is not None and weeks[year, week][index] > cap:
                issues.append(_cap_issue(eid, day, label, f"ISO-Woche {year}-W{week:02}",
                                         weeks[year, week][index], cap, carried.get((year, week), (0, 0))[index]))
    cap = limits["maxConsecutiveDays"]
    if cap is not None:
        run: List[str] = []
        visible: List[str] = []

        def check_run() -> None:
            if len(run) > cap and visible:
                issues.append(_cap_issue(eid, visible[-1], "Arbeitstage in Folge", f"{run[0]} bis {run[-1]}",
                                         len(run), cap, len(run) - len(visible)))

        previous = -1
        for day in sorted(outside.keys() | working.keys()):
            ordinal = _date(day).toordinal()
            if ordinal != previous + 1:
                check_run()
                run, visible = [], []
            run.append(day)
            if day in working: visible.append(day)
            previous = ordinal
        check_run()
    return issues


def optimize(state: Mapping[str, object], timeout_seconds: float = 25.0, *, from_date: Optional[str] = None) -> Dict[str, object]:
    started = time.monotonic()
    month, days, roles, employees, shifts, rules, existing, settings, wishes = _prepare(cast(JsonMap, state))
    if from_date is not None and from_date not in days:
        raise MatrixInputError("Der Stichtag muss im sichtbaren Monat liegen.")
    fixed = _fixed_assignments(existing, month, from_date)
    fixed_keys = {(a["employeeId"], a["date"], a["shiftId"]) for a in fixed}
    protected_gap_hint = " Ein früherer Stichtag erlaubt Änderungen an diesen Tagen; Sperren bleiben bestehen."
    role_map = {cast(str, r["id"]): _constraints(_map(r["constraints"], "constraints")) for r in roles}
    role_ids_by_emp = {cast(str, e["id"]): set(cast(List[str], _list(e, "roleIds"))) for e in employees}
    shift_map = {cast(str, s["id"]): s for s in shifts}; emp_map = {cast(str, e["id"]): e for e in employees}
    prior, later = _edge_shifts(existing, shift_map, month)
    rest = cast(int, settings["minRestMinutes"])
    outside_work = _outside_work(existing, shift_map, month)
    carried_weeks = {eid: _work_weeks(work) for eid, work in outside_work.items()}
    edge_runs = {eid: _boundary_runs(days, work) for eid, work in outside_work.items()}
    blocked: Dict[Tuple[str, str, str], Dict[str, object]] = {}
    effective_limits: Dict[str, Dict[str, Optional[int]]] = {}
    for e in employees:
        eid = cast(str, e["id"]); ec = _constraints(_map(e["constraints"], "constraints")); limits: Dict[str, Optional[int]] = {}
        for key in ("maxConsecutiveDays", "maxDaysPerWeek", "maxMinutesPerWeek"):
            vals = [cast(Optional[int], ec[key])] + [cast(Optional[int], role_map[rid][key]) for rid in role_ids_by_emp[eid]]
            nonnull = [v for v in vals if v is not None]; limits[key] = min(nonnull) if nonnull else None
        limits["maxConsecutiveDays"] = min(cast(int, settings["maxConsecutiveDays"]), limits["maxConsecutiveDays"]) if limits["maxConsecutiveDays"] is not None else cast(int, settings["maxConsecutiveDays"])
        effective_limits[eid] = limits
    typed_by_emp = {eid: _typed_absences(e) for eid, e in emp_map.items()}
    anchors = {eid: _weekend_anchor(e) for eid, e in emp_map.items()}
    allowed_days_by_emp = {}
    for e in employees:
        eid = cast(str, e["id"])
        allowed_days = set(cast(Set[int], _constraints(_map(e["constraints"], "constraints"))["allowedWeekdays"]))
        for rid in role_ids_by_emp[eid]:
            allowed_days &= cast(Set[int], role_map[rid]["allowedWeekdays"])
        allowed_days_by_emp[eid] = allowed_days

    def day_rejection(eid: str, d: str, day: dt.date) -> Optional[str]:
        e = emp_map[eid]
        if not e["active"]:
            return "Die Person ist inaktiv."
        ordinal = day.toordinal()
        absence = typed_by_emp[eid].get(ordinal)
        if absence:
            return f"{absence} ist für diesen Tag eingetragen."
        if _rotation_off(ordinal, anchors[eid]):
            return "Der Tag liegt im eingestellten freien Wochenende."
        if d in cast(List[str], e["unavailableDates"]):
            return "Die Person ist an diesem Tag als nicht verfügbar eingetragen."
        if day.isoweekday() not in allowed_days_by_emp[eid]:
            return "Der Wochentag ist durch eine Personen- oder Rollenregel nicht freigegeben."
        return None

    def shift_allowed(eid: str, shift: JsonMap) -> bool:
        return bool(shift["allRoles"] or role_ids_by_emp[eid].intersection(cast(List[str], shift["roleIds"])))

    candidates: List[Candidate] = []
    for e in employees:
        eid = cast(str, e["id"])
        if not e["active"]: continue
        limits = effective_limits[eid]
        before, after = edge_runs.get(eid, (0, 0))
        for d in days:
            day = _date(d)
            ordinal = day.toordinal()
            if day_rejection(eid, d, day): continue
            iso = day.isocalendar()
            year, week = iso.year, iso.week
            carried_days, carried_minutes = carried_weeks.get(eid, {}).get((year, week), (0, 0))
            edge_count = before if d == days[0] else after if d == days[-1] else 0
            for s in shifts:
                if from_date is not None and d < from_date and (eid, d, s["id"]) not in fixed_keys:
                    continue
                if not shift_allowed(eid, s): continue
                mins, st, en = _candidate_minutes(s)
                if _overlapping_absence(typed_by_emp[eid], ordinal, en, anchors[eid]): continue
                conflict = _edge_rest(ordinal*1440+st, ordinal*1440+en, prior.get(eid), later.get(eid), rest)
                if conflict is not None:
                    blocked[eid, d, cast(str, s["id"])] = _edge_issue(eid, d, conflict)
                    continue
                block = None
                for field, label, outside, increment in (
                    ("maxDaysPerWeek", "Arbeitstage pro Woche", carried_days, 1),
                    ("maxMinutesPerWeek", "Arbeitsminuten pro Woche", carried_minutes, mins),
                ):
                    cap = limits[field]
                    if outside and cap is not None and outside + increment > cap:
                        block = _cap_issue(eid, d, label, f"ISO-Woche {year}-W{week:02}", outside + increment, cap, outside)
                        break
                cap = cast(int, limits["maxConsecutiveDays"])
                if block is None and edge_count >= cap:
                    block = _cap_issue(eid, d, "Arbeitstage in Folge", d, edge_count + 1, cap, edge_count)
                if block is not None:
                    blocked[eid, d, cast(str, s["id"])] = block
                    continue
                candidates.append(Candidate(eid, cast(str, s["id"]), d, mins, st, en))
    if len(candidates) > 500000: raise MatrixInputError("matrix exceeds solver capacity")
    n = len(candidates); rule_periods: List[Tuple[JsonMap, str, List[str]]] = []
    for r in rules:
        if r["enabled"]:
            for label, pdates in _periods(r, days): rule_periods.append((r, label, pdates))
    if len(employees) > 100 or len(shifts) > 50 or len(rules) > 250:
        raise MatrixInputError("matrix exceeds capacity (100 employees, 50 shifts, 250 rules)")
    if len(candidates) > 20000:
        raise MatrixInputError("expanded matrix exceeds 20000 assignment variables")
    candidate_index = {(item.employee, item.date, item.shift): i for i, item in enumerate(candidates)}
    fixed_indices: Set[int] = set()
    lock_issues: List[Dict[str, object]] = []
    for assignment in fixed:
        eid, date, sid = (cast(str, assignment[k]) for k in ("employeeId", "date", "shiftId"))
        idx = candidate_index.get((eid, date, sid))
        if idx is None:
            boundary = blocked.get((eid, date, sid))
            if boundary is not None:
                lock_issues.append(boundary)
                continue
            code = shift_map[sid]["code"]
            day = _date(date)
            reason = day_rejection(eid, date, day)
            if reason is None and not shift_allowed(eid, shift_map[sid]):
                reason = "Keine Rolle der Person ist für diese Schicht freigegeben."
            if reason is None:
                _, _, end = _candidate_minutes(shift_map[sid])
                conflict = _overlapping_absence(typed_by_emp[eid], day.toordinal(), end, anchors[eid])
                reason = f"Überschneidung mit {conflict[0]} am {conflict[1]}." if conflict else "Schichtvorprüfung fehlgeschlagen."
            kind = "Gesperrter Einsatz" if assignment["locked"] else "Einsatz vor dem Stichtag"
            lock_issues.append(_issue(f"{date}: {kind} {code} ist nicht zulässig. {reason}",
                                      employeeId=eid, date=date))
        else:
            fixed_indices.add(idx)
    fixed_work: Dict[str, Dict[str, int]] = {}
    for idx in sorted(fixed_indices):
        item = candidates[idx]
        totals = fixed_work.setdefault(item.employee, {})
        totals[item.date] = totals.get(item.date, 0) + item.minutes
    for eid, work in fixed_work.items():
        lock_issues.extend(_work_limit_issues(eid, work, outside_work.get(eid, {}), effective_limits[eid]))
    if lock_issues:
        return _infeasible("Mindestens ein feststehender Einsatz ist nicht zulässig.", lock_issues)
    by_date: Dict[str, List[int]] = {}
    can_count: Set[int] = set()
    max_daily = cast(int, settings["maxMinutesPerDay"])
    for i, item in enumerate(candidates):
        by_date.setdefault(item.date, []).append(i)
        # Necessary tests only: this is an upper bound, not an achievable schedule.
        companions = cast(List[str], shift_map[item.shift]["companionShiftIds"])
        if item.minutes <= max_daily and all((item.employee, item.date, sid) in candidate_index for sid in companions):
            can_count.add(i)
    rule_matches: List[List[int]] = []
    grouped: Dict[Tuple[str, str], List[Tuple[int, int, Set[str]]]] = {}
    coverage_issues: List[Dict[str, object]] = []
    edge_hints: Dict[Tuple[str, str], Dict[str, object]] = {}
    protected_gap = False

    def gap_context(date: str) -> str:
        nonlocal protected_gap
        if from_date is not None and date < from_date:
            protected_gap = True
            return " Der Tag liegt vor dem Stichtag; der vorhandene Plan bleibt dort unverändert."
        return ""
    def note_edge_hints(rule_index: int) -> None:
        if len(edge_hints) >= 3: return
        rule, _, period_dates = rule_periods[rule_index]
        wanted_dates = set(period_dates)
        wanted_roles = set(cast(List[str], rule["roleIds"]))
        wanted_shifts = set(cast(List[str], rule["shiftIds"]))
        for (eid, day, sid), issue in blocked.items():
            if day not in wanted_dates or (wanted_shifts and sid not in wanted_shifts): continue
            if wanted_roles and not wanted_roles & role_ids_by_emp[eid]: continue
            edge_hints.setdefault((eid, day), issue)
            if len(edge_hints) >= 3: break

    for ri, (r, label, pdates) in enumerate(rule_periods):
        if time.monotonic() - started >= timeout_seconds:
            raise MatrixInputError("Zeitlimit bei der Prüfung der Besetzungsregeln erreicht")
        rroles, rshifts = set(cast(List[str], r["roleIds"])), set(cast(List[str], r["shiftIds"]))
        matching = [i for date in pdates for i in by_date.get(date, ())
                    if (not rroles or role_ids_by_emp[candidates[i].employee] & rroles)
                    and (not rshifts or candidates[i].shift in rshifts)]
        rule_matches.append(matching)
        floor, ceiling = cast(Optional[int], r.get("min")), cast(Optional[int], r.get("max"))
        count_people = r["metric"] == "employees"
        def quantity(number: int) -> str:
            if count_people:
                return f"{number} " + ("Person" if number == 1 else "Personen")
            return f"{number} " + ("Einsatz" if number == 1 else "Einsätze")
        def count(indices: Iterable[int]) -> int:
            return len({candidates[i].employee if count_people else i for i in indices})
        meta = {"ruleId": cast(str, r["id"])}
        if r["scope"] == "day":
            meta["date"] = pdates[0]
        if floor is not None and floor > 0:
            eligible = [i for i in matching if i in can_count]
            limit = count(eligible)
            if r.get("staffingGroup") is not None:
                key = (pdates[0], cast(str, r["staffingGroup"]))
                grouped.setdefault(key, []).append((ri, floor, {candidates[i].employee for i in eligible}))
            if limit < floor:
                note_edge_hints(ri)
                coverage_issues.append(_issue(f'{label} · {r["name"]}: mindestens {quantity(floor)} benötigt, '
                                              f'höchstens {quantity(limit)} möglich. Fehlzahl: mindestens {floor - limit}.'
                                              + (gap_context(pdates[0]) if r["scope"] == "day" else ""),
                                              **meta))
        if ceiling is not None:
            forced = count(i for i in matching if i in fixed_indices)
            if forced > ceiling:
                coverage_issues.append(_issue(f'{label} · {r["name"]}: höchstens {quantity(ceiling)} erlaubt. '
                                              f'{"Durch Sperren festgelegt" if from_date is None else "Fest eingeplant"}: {quantity(forced)}.',
                                              **meta))
        if len(coverage_issues) >= 20:
            break
    if coverage_issues:
        return _infeasible("Mindestens eine Besetzungsregel kann nicht erfüllt werden." + (protected_gap_hint if protected_gap else ""), coverage_issues + list(edge_hints.values()))
    for (date, group), members in grouped.items():
        if time.monotonic() - started >= timeout_seconds:
            raise MatrixInputError("Zeitlimit bei der Prüfung der Besetzungsgruppen erreicht")
        needs = [(floor, eligible) for _, floor, eligible in members]
        required = sum(floor for floor, _ in needs)
        possible = _maximum_coverage(needs)
        if possible < required:
            for rule_index, _, _ in members:
                note_edge_hints(rule_index)
            issue = _group_issue(date, group, required, possible)
            issue["message"] = cast(str, issue["message"]) + gap_context(date)
            coverage_issues.append(issue)
            if len(coverage_issues) >= 20:
                break
    if coverage_issues:
        return _infeasible("Mindestens eine Besetzungsgruppe kann nicht erfüllt werden." + (protected_gap_hint if protected_gap else ""), coverage_issues + list(edge_hints.values()))
    if not candidates:
        return {"status": "optimal", "message": "Leere Planung: keine Einsätze erforderlich.", "assignments": [], "issues": [], "workingMinutes": 0}
    # assignment variables, then rule employee indicator variables, then target deviation variables
    var_count = n
    employee_matches: List[Dict[str, List[int]]] = []
    rule_y: Dict[Tuple[int, str], int] = {}
    group_y: Dict[Tuple[int, str], int] = {}
    for ri, (r, _, _) in enumerate(rule_periods):
        matches: Dict[str, List[int]] = {}
        if r["metric"] == "employees":
            for i in rule_matches[ri]:
                matches.setdefault(candidates[i].employee, []).append(i)
            if r.get("staffingGroup") is None or r["max"] is not None:
                for eid in matches:
                    rule_y[(ri, eid)] = var_count
                    var_count += 1
        employee_matches.append(matches)
    for members in grouped.values():
        for ri, _, eligible in members:
            for eid in sorted(eligible):
                group_y[(ri, eid)] = var_count
                var_count += 1
    dev: Dict[str, Tuple[int, int]] = {}
    if settings["objective"] == "targets":
        for e in employees:
            if e.get("weeklyTargetMinutes") is not None: dev[cast(str, e["id"])] = (var_count, var_count + 1); var_count += 2
    by_emp_day: Dict[Tuple[str, str], List[int]] = {}; by_emp_week: Dict[Tuple[str, int, int], List[int]] = {}; by_emp: Dict[str, List[int]] = {}
    for i, cnd in enumerate(candidates):
        by_emp_day.setdefault((cnd.employee, cnd.date), []).append(i); x = _date(cnd.date).isocalendar(); by_emp_week.setdefault((cnd.employee, x.year, x.week), []).append(i); by_emp.setdefault(cnd.employee, []).append(i)
    # Binary worked-day indicators permit multiple non-overlapping shifts per day.
    day_vars: Dict[Tuple[str, str], int] = {}
    for cnd in candidates:
        key = (cnd.employee, cnd.date)
        if key not in day_vars:
            day_vars[key] = var_count; var_count += 1
    day_goals: Dict[Tuple[str,int,int], Tuple[int,int,float,List[str]]] = {}
    if settings["preferredDaysPerWeek"] is not None:
        weeks: Dict[Tuple[int,int],List[str]] = {}
        for date in days:
            week = _date(date).isocalendar(); weeks.setdefault((week.year, week.week), []).append(date)
        for employee in employees:
            if not employee["active"]: continue
            for (year, week), week_dates in weeks.items():
                day_goals[(cast(str,employee["id"]),year,week)] = (var_count, var_count+1, cast(int,settings["preferredDaysPerWeek"])*len(week_dates)/7, week_dates)
                var_count += 2
    # A wish contributes at most one unit. Constant outcomes need no variable.
    # A night shift spanning midnight counts against a free wish on both dates.
    wish_terms: Dict[int, int] = {}
    wish_occupied: Dict[int, List[int]] = {}
    day_index = {day: index for index, day in enumerate(days)}
    for wish in wishes:
        eid, date = cast(str, wish["employeeId"]), cast(str, wish["date"])
        key = (eid, date)
        sid = cast(Optional[str], wish["shiftId"])
        if wish["kind"] == "work":
            index = day_vars.get(key) if sid is None else candidate_index.get((eid, date, sid))
            if index is not None: wish_terms[index] = -1
        else:
            idx = day_index[date]
            if idx == 0 and eid in prior and prior[eid][0] > _date(date).toordinal()*1440:
                continue  # The prior-month assignment is not editable.
            overnight = [] if idx == 0 else [
                i for i in by_emp_day.get((eid, days[idx - 1]), ()) if candidates[i].end > 1440
            ]
            if not overnight:
                if key in day_vars: wish_terms[day_vars[key]] = 1
            else:
                wish_terms[var_count] = 1
                wish_occupied[var_count] = [*by_emp_day.get(key, ()), *overnight]
                var_count += 1
    if var_count > 50000: raise MatrixInputError("expanded matrix exceeds 50000 variables")
    A = lil_matrix((0, var_count), dtype=float); lower: List[float] = []; upper: List[float] = []
    def row(coeff: Mapping[int, float], lo: float = -math.inf, hi: float = math.inf) -> None:
        nonlocal A
        old = A.shape[0]
        if old >= 100000: raise MatrixInputError("expanded matrix exceeds 100000 constraints")
        if old % 256 == 0 and time.monotonic()-started >= timeout_seconds: raise MatrixInputError("Zeitlimit beim Erstellen des Modells erreicht")
        A.resize((old + 1, var_count))
        for j, v in coeff.items(): A[old, j] = v
        lower.append(lo); upper.append(hi)
    for occupied, members in wish_occupied.items():
        row({occupied: -len(members)} | {i: 1 for i in members}, hi=0)
        row({occupied: -1} | {i: 1 for i in members}, lo=0)
    for i, item in enumerate(candidates):
        for companion_id in cast(List[str], shift_map[item.shift]["companionShiftIds"]):
            other = candidate_index.get((item.employee, item.date, companion_id))
            if other is None: row({i: 1}, hi=0)
            else: row({i: 1, other: -1}, hi=0)
    # daily limits, weekly caps and pairwise non-overlap/rest
    for key, inds in by_emp_day.items():
        day = day_vars[key]
        coeff = {i: 1 for i in inds}; coeff[day] = -len(inds); row(coeff, hi=0)
        row({i: 1 for i in inds} | {day: -1}, lo=0)
        for i in inds: row({i: 1, day: -1}, hi=0)
        row({i: candidates[i].minutes for i in inds}, hi=cast(int, settings["maxMinutesPerDay"]))
    for key, inds in by_emp_week.items():
        eid, year, week = key
        carried_days, carried_minutes = carried_weeks.get(eid, {}).get((year, week), (0, 0))
        lim = effective_limits[eid]["maxMinutesPerWeek"]
        if lim is not None: row({i: candidates[i].minutes for i in inds}, hi=max(0, lim - carried_minutes))
        dl = effective_limits[eid]["maxDaysPerWeek"]
        if dl is not None:
            row({day_vars[(eid, d)]: 1 for d in {candidates[i].date for i in inds}}, hi=max(0, dl - carried_days))
    # pairwise overlap/rest across the visible dates (including overnight end)
    for emp_candidates in by_emp.values():
        for pos, i in enumerate(emp_candidates):
          for j in emp_candidates[pos + 1:]:
            b = candidates[j]
            a = candidates[i]
            da, db = _date(a.date), _date(b.date); sa, sb = da.toordinal() * 1440 + a.start, db.toordinal() * 1440 + b.start
            ea, eb = da.toordinal() * 1440 + a.end, db.toordinal() * 1440 + b.end
            if a.date == b.date:
                if not (ea <= sb or eb <= sa): row({i: 1, j: 1}, hi=1)
            elif not (ea + rest <= sb or eb + rest <= sa): row({i: 1, j: 1}, hi=1)
    # Fully worked runs cannot exceed cap; recorded days outside the month are constants.
    for eid in by_emp:
        cap = cast(int, effective_limits[eid]["maxConsecutiveDays"])
        before, after = edge_runs.get(eid, (0, 0))
        windows = {(first, first + cap + 1) for first in range(len(days) - cap)}
        if before and before < cap:
            length = cap - before + 1
            if length <= len(days): windows.add((0, length))
        if after and after < cap:
            length = cap - after + 1
            if length <= len(days): windows.add((len(days) - length, len(days)))
        if before + len(days) + after > cap:
            windows.add((0, len(days)))
        for first, last in sorted(windows):
            keys = [(eid, d) for d in days[first:last]]
            if all(key in day_vars for key in keys):
                row({day_vars[key]: 1 for key in keys}, hi=len(keys) - 1)
    # coverage rules
    for ri, (r, label, pdates) in enumerate(rule_periods):
        matching = rule_matches[ri]
        lo = cast(Optional[int], r.get("min")); hi = cast(Optional[int], r.get("max"))
        if r["metric"] == "assignments": row({i: 1 for i in matching}, lo=lo if lo is not None else -math.inf, hi=hi if hi is not None else math.inf)
        elif r.get("staffingGroup") is None or hi is not None:
            ys: Dict[int, float] = {}
            for eid, em in employee_matches[ri].items():
                y = rule_y[(ri, eid)]
                ys[y] = 1
                row({i: 1 for i in em} | {y: -len(em)}, hi=0)
                row({i: 1 for i in em} | {y: -1}, lo=0)
            row(ys, lo=lo if r.get("staffingGroup") is None and lo is not None else -math.inf,
                hi=hi if hi is not None else math.inf)
    # A grouped minimum uses credits, not headcounts. A credit requires an
    # actual qualifying assignment; each person has at most one per group/day.
    for members in grouped.values():
        credits_by_person: Dict[str, Dict[int, float]] = {}
        for ri, floor, eligible in members:
            credits: Dict[int, float] = {}
            for eid in sorted(eligible):
                y = group_y[(ri, eid)]
                credits[y] = 1
                credits_by_person.setdefault(eid, {})[y] = 1
                row({y: 1} | {i: -1 for i in employee_matches[ri][eid] if i in can_count}, hi=0)
            row(credits, lo=floor, hi=floor)
        for credits in credits_by_person.values():
            if len(credits) > 1:
                row(credits, hi=1)
    # Protected assignments are fixed without changing their persisted lock flags.
    for i in sorted(fixed_indices):
        row({i: 1}, lo=1, hi=1)
    # objective and target absolute deviation
    for eid, (p, q) in dev.items():
        target = monthly_target_minutes(
            cast(int, emp_map[eid]["weeklyTargetMinutes"]), month,
            cast(str, settings["targetCalendar"]), cast(List[str], settings["targetExcludedDates"]),
        )
        target -= sum(cast(int, item["creditMinutes"]) for item in cast(List[JsonMap], emp_map[eid].get("absences", []))
                      if item["kind"] == "vacation" and item["creditMinutes"] is not None and cast(str, item["date"])[:7] == month)
        row({i: candidates[i].minutes for i in by_emp.get(eid, [])} | {p: -1, q: 1}, lo=target, hi=target)
    for (eid, _, _), (plus, minus, target, week_dates) in day_goals.items():
        coefficients = {day_vars[(eid,date)]: 1 for date in week_dates if (eid,date) in day_vars}
        coefficients[plus] = -1; coefficients[minus] = 1
        row(coefficients, lo=target, hi=target)
    c = np.zeros(var_count)
    secondary_scale = 1.0 / (sum(x.minutes for x in candidates) + 1)
    for i, x in enumerate(candidates): c[i] = x.minutes if settings["objective"] == "demand" else x.minutes * secondary_scale
    for eid, (p, q) in dev.items(): c[p] = 1.0; c[q] = 1.0
    if time.monotonic() - started > timeout_seconds: raise TimeoutError("solver timeout")
    upper_bounds = np.full(var_count, np.inf); upper_bounds[:n] = 1
    for y in rule_y.values(): upper_bounds[y] = 1
    for y in group_y.values(): upper_bounds[y] = 1
    for y in day_vars.values(): upper_bounds[y] = 1
    for y in wish_occupied: upper_bounds[y] = 1
    integrality = np.ones(var_count)
    for plus, minus in dev.values(): integrality[plus] = 0; integrality[minus] = 0
    for plus, minus, _, _ in day_goals.values(): integrality[plus] = 0; integrality[minus] = 0
    result = milp(c, integrality=integrality, bounds=Bounds(np.zeros(var_count), upper_bounds), constraints=LinearConstraint(A.tocsr(), np.array(lower), np.array(upper)), options={"time_limit": max(0.1, timeout_seconds - (time.monotonic() - started))})
    if result.x is None:
        if result.status == 2:
            return _infeasible("Die konfigurierten Regeln und feststehenden Einsätze sind gemeinsam nicht erfüllbar.",
                               [_issue("Die Vorprüfung zeigt keinen eindeutigen Engpass. Prüfe, welche Sperren, "
                                       "Besetzungsregeln oder Arbeitszeitgrenzen zusammenwirken.")])
        raise MatrixInputError("Innerhalb des Zeitlimits wurde keine zulässige Lösung gefunden. Der Entwurf bleibt unverändert.")
    all_optimal = result.status == 0
    bounds = Bounds(np.zeros(var_count), upper_bounds)

    def remaining_time() -> float:
        return timeout_seconds - (time.monotonic() - started)

    def refine(objective: np.ndarray, previous: Sequence[np.ndarray]) -> bool:
        """Improve a lower-priority objective without losing the best known plan."""
        nonlocal result
        if remaining_time() <= 0.1:
            return False
        previous_scores = [float(np.dot(cost, result.x)) for cost in previous]
        tolerances = [min(1e-6, secondary_scale / 8) if wish_terms and cost is c and settings["objective"] == "targets"
                      else 1e-6 for cost in previous]
        for cost, score, tolerance in zip(previous, previous_scores, tolerances):
            row({i: float(value) for i, value in enumerate(cost) if value != 0}, hi=score + tolerance)
        refined = milp(objective, integrality=integrality, bounds=bounds,
                       constraints=LinearConstraint(A.tocsr(), np.array(lower), np.array(upper)),
                       options={"time_limit": remaining_time()})
        if refined.x is None:
            return False
        if any(float(np.dot(cost, refined.x)) > score + tolerance * 1.01
               for cost, score, tolerance in zip(previous, previous_scores, tolerances)):
            return False
        if float(np.dot(objective, refined.x)) > float(np.dot(objective, result.x)) + 1e-8:
            return False
        result = refined
        return bool(refined.status == 0)

    previous_costs = [c]
    if day_goals:
        goal_objective = np.zeros(var_count)
        for plus, minus, _, _ in day_goals.values(): goal_objective[plus] = 1; goal_objective[minus] = 1
        all_optimal = refine(goal_objective, previous_costs) and all_optimal
        previous_costs.append(goal_objective)

    if wish_terms:
        wish_objective = np.zeros(var_count)
        for index, weight in wish_terms.items(): wish_objective[index] = weight
        all_optimal = refine(wish_objective, previous_costs) and all_optimal
        previous_costs.append(wish_objective)

    existing_by_key = {
        (a["employeeId"], a["shiftId"], a["date"]): a
        for a in existing if cast(str, a["date"])[:7] == month
    }
    # Minimize additions plus removals as the final tie-break, not protected coverage.
    if any(not a["locked"] for a in existing_by_key.values()):
        edit_objective = np.zeros(var_count)
        for i, candidate in enumerate(candidates):
            edit_objective[i] = -1 if (candidate.employee, candidate.shift, candidate.date) in existing_by_key else 1
        # The weekly goal stage already fixed the primary optimum if it ran.
        all_optimal = refine(edit_objective, previous_costs) and all_optimal

    if not np.all(np.isfinite(result.x)) or np.any(np.abs(result.x[integrality == 1] - np.rint(result.x[integrality == 1])) > 1e-5):
        raise RuntimeError("Invalid non-integral solver candidate")
    chosen = [candidates[i] for i in range(n) if result.x[i] > 0.5]
    out = []
    for candidate in chosen:
        previous_assignment = existing_by_key.get((candidate.employee, candidate.shift, candidate.date))
        if previous_assignment is not None:
            out.append(dict(previous_assignment))
        else:
            out.append({"id": str(uuid.uuid4()), "employeeId": candidate.employee, "shiftId": candidate.shift, "date": candidate.date, "locked": False})
    issues = validate_result(cast(JsonMap, state), out, from_date=from_date)
    if issues: raise RuntimeError("Solver candidate failed independent hard-constraint validation")
    return {"status": "optimal" if all_optimal else "feasible", "message": "Zulässigen Plan berechnet." if all_optimal else "Zulässigen Plan innerhalb des Zeitlimits gefunden; Optimalität nicht nachgewiesen.", "assignments": out, "issues": [], "workingMinutes": sum(c.minutes for c in chosen)}


def validate_result(state: Mapping[str, object], assignments: Sequence[Mapping[str, object]], *, from_date: Optional[str] = None) -> List[Dict[str, object]]:
    """Independent full hard-constraint check; does not reuse MILP rows."""
    month, days, roles, employees, shifts, rules, existing, settings, _ = _prepare(state)
    employee_map = {cast(str, e["id"]): e for e in employees}
    shift_map = {cast(str, s["id"]): s for s in shifts}
    role_map = {cast(str, r["id"]): r for r in roles}
    seen: Set[Tuple[str, str, str]] = set()
    ids: Set[str] = set()
    issues: List[Dict[str, object]] = []
    intervals: Dict[str, List[Tuple[str, int, int, int]]] = {}
    typed_by_emp = {eid: _typed_absences(e) for eid, e in employee_map.items()}
    anchors = {eid: _weekend_anchor(e) for eid, e in employee_map.items()}
    prior, later = _edge_shifts(existing, shift_map, month)
    outside_work = _outside_work(existing, shift_map, month)
    edge_checked: Set[Tuple[str, str, str]] = set()
    for assignment in assignments:
        eid, sid, date = _str(assignment,"employeeId"), _str(assignment,"shiftId"), _str(assignment,"date")
        ident = _str(assignment,"id")
        key = (eid, sid, date)
        if key in seen or ident in ids: issues.append(_issue("Doppelter Einsatz", date=date))
        seen.add(key); ids.add(ident)
        if eid not in employee_map or sid not in shift_map or date not in days:
            issues.append(_issue("Ungültiger Einsatzbezug oder Zeitraum", date=date)); continue
        employee = employee_map[eid]; shift = shift_map[sid]
        constraints = [_constraints(_map(employee["constraints"],"constraints"))] + [_constraints(_map(role_map[rid]["constraints"],"constraints")) for rid in cast(List[str],employee["roleIds"])]
        if not employee["active"] or date in cast(List[str],employee["unavailableDates"]) or not all(_date(date).isoweekday() in cast(Set[int],c["allowedWeekdays"]) for c in constraints):
            issues.append(_issue("Verfügbarkeit verletzt",employeeId=eid,date=date))
        if not shift["allRoles"] and not set(cast(List[str],employee["roleIds"])) & set(cast(List[str],shift["roleIds"])):
            issues.append(_issue("Rollenfreigabe verletzt",employeeId=eid,date=date))
        minutes,start,end = _candidate_minutes(shift)
        ordinal = _date(date).toordinal()
        conflict = _overlapping_absence(typed_by_emp[eid], ordinal, end, anchors[eid])
        if conflict:
            issues.append(_issue(f"Einsatz überschneidet sich mit {conflict[0]} am {conflict[1]}.", employeeId=eid, date=date))
        absolute = ordinal*1440
        boundary = _edge_rest(absolute+start, absolute+end, prior.get(eid), later.get(eid), cast(int, settings["minRestMinutes"]))
        if boundary is not None and (eid, date, boundary) not in edge_checked:
            edge_checked.add((eid, date, boundary))
            issues.append(_edge_issue(eid, date, boundary))
        intervals.setdefault(eid,[]).append((date,absolute+start,absolute+end,minutes))
    for assignment in assignments:
        eid, sid, date = _str(assignment,"employeeId"), _str(assignment,"shiftId"), _str(assignment,"date")
        if sid not in shift_map: continue
        for companion_id in cast(List[str], shift_map[sid]["companionShiftIds"]):
            if (eid, companion_id, date) not in seen:
                issues.append(_issue(f"{shift_map[sid]['code']} muss mit {shift_map[companion_id]['code']} am selben Tag geplant werden", employeeId=eid, date=date))
    for employee_id, entries in intervals.items():
        employee=employee_map[employee_id]
        constraints=[_constraints(_map(employee["constraints"],"constraints"))]+[_constraints(_map(role_map[rid]["constraints"],"constraints")) for rid in cast(List[str],employee["roleIds"])]
        limits: Dict[str,Optional[int]]={}
        for field in ("maxConsecutiveDays","maxDaysPerWeek","maxMinutesPerWeek"):
            values=[cast(int,c[field]) for c in constraints if c[field] is not None]
            limits[field]=min(values) if values else None
        limits["maxConsecutiveDays"] = min(cast(int, settings["maxConsecutiveDays"]), limits["maxConsecutiveDays"]) if limits["maxConsecutiveDays"] is not None else cast(int, settings["maxConsecutiveDays"])
        by_day: Dict[str,List[Tuple[str,int,int,int]]]={}
        for item in entries: by_day.setdefault(item[0],[]).append(item)
        ordered=sorted(entries,key=lambda item:item[1])
        for position, first in enumerate(ordered):
            for second in ordered[position+1:]:
                if first[1]<second[2] and second[1]<first[2]: issues.append(_issue("Überschneidende Einsätze",employeeId=employee_id,date=second[0]))
        for date, items in by_day.items():
            if sum(item[3] for item in items)>cast(int,settings["maxMinutesPerDay"]): issues.append(_issue("Tageshöchstzeit überschritten",employeeId=employee_id,date=date))
        working_dates=sorted(by_day)
        for previous,current in zip(working_dates,working_dates[1:]):
            if min(item[1] for item in by_day[current])-max(item[2] for item in by_day[previous])<cast(int,settings["minRestMinutes"]): issues.append(_issue("Ruhezeit unterschritten",employeeId=employee_id,date=current))
        issues.extend(_work_limit_issues(employee_id,
            {day: sum(item[3] for item in items) for day, items in by_day.items()},
            outside_work.get(employee_id, {}), limits))
    distinct: Dict[Tuple[str, str], List[Tuple[int, Set[str]]]] = {}
    for rule in rules:
        if not rule["enabled"]: continue
        for label, period_dates in _periods(rule, days):
            matches=[item for item in assignments if item["employeeId"] in employee_map and item["shiftId"] in shift_map and item["date"] in period_dates and (not rule["roleIds"] or set(cast(List[str],rule["roleIds"])) & set(cast(List[str],employee_map[cast(str,item["employeeId"])]["roleIds"]))) and (not rule["shiftIds"] or item["shiftId"] in cast(List[str],rule["shiftIds"]))]
            people = {cast(str, item["employeeId"]) for item in matches}
            count = len(people) if rule["metric"] == "employees" else len(matches)
            group = rule.get("staffingGroup")
            if group is not None:
                distinct.setdefault((period_dates[0], cast(str, group)), []).append((cast(int, rule["min"]), people))
            if (group is None and rule["min"] is not None and count < cast(int, rule["min"])) or (rule["max"] is not None and count > cast(int, rule["max"])):
                issues.append(_issue(f"{rule['name']} ({label}): {count} erfüllt Mengenregel nicht",ruleId=cast(str,rule["id"])))
    for (date, group), needs in distinct.items():
        required = sum(limit for limit, _ in needs)
        covered = _maximum_coverage(needs)
        if covered < required:
            issues.append(_group_issue(date, group, required, covered))
    by_id = {a["id"]: a for a in assignments}
    protected = _fixed_assignments(existing, month, from_date)
    for original in protected:
        candidate = by_id.get(original["id"])
        if candidate is None or any(candidate.get(field) != original[field] for field in ("employeeId", "shiftId", "date", "locked")):
            label = "Gesperrter Einsatz" if original["locked"] else "Einsatz vor dem Stichtag"
            issues.append(_issue(f"{label} verändert", employeeId=cast(str, original["employeeId"]), date=cast(str, original["date"])))
    if from_date is not None:
        protected_ids = {a["id"] for a in protected}
        for a in assignments:
            if cast(str, a["date"]) < from_date and a["id"] not in protected_ids:
                issues.append(_issue("Neuer Einsatz vor dem Stichtag", employeeId=cast(str, a["employeeId"]), date=cast(str, a["date"])))
    return issues


def solve(payload: Mapping[str, object], seconds: float = 25.0) -> Dict[str, object]:
    if not isinstance(payload, Mapping):
        raise MatrixInputError("payload must be an object")
    if isinstance(seconds,bool) or not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or not 0<seconds<=60: raise MatrixInputError("Invalid solver deadline")
    if "plan" in payload:
        _exact(cast(JsonMap, payload), ("plan", "fromDate"), "optimization request")
        return optimize(_map(payload["plan"], "planner"), timeout_seconds=seconds,
                        from_date=_str(cast(JsonMap, payload), "fromDate"))
    return optimize(payload, timeout_seconds=seconds)


if __name__ == "__main__":
    import json, sys
    print(json.dumps(solve(cast(Mapping[str, object], json.load(sys.stdin)))))
