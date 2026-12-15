import { assignmentAbsence } from "./absences";
import type {
    Assignment,
    Employee,
    EmployeeConstraints,
    Issue,
    PlannerState,
    Role,
    RulePeriod,
    Shift,
    CoverageRule,
} from "./types";

const dateValue = (date: string): number => Date.parse(`${date}T00:00:00Z`);
const daysInMonth = (month: string): string[] => {
    const [y, m] = month.split("-").map(Number),
        count = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return Array.from(
        { length: count },
        (_, i) => `${month}-${String(i + 1).padStart(2, "0")}`,
    );
};
const weekday = (date: string): number => {
    const d = new Date(`${date}T00:00:00Z`).getUTCDay();
    return d === 0 ? 7 : d;
};
const isoWeek = (date: string): string => {
    const d = new Date(`${date}T00:00:00Z`);
    const th = new Date(
        Date.UTC(
            d.getUTCFullYear(),
            d.getUTCMonth(),
            d.getUTCDate() + (4 - (d.getUTCDay() || 7)),
        ),
    );
    const year = th.getUTCFullYear();
    const first = new Date(Date.UTC(year, 0, 1));
    const week = Math.ceil(
        ((th.getTime() - first.getTime()) / 86400000 + 1) / 7,
    );
    return `${year}-W${String(week).padStart(2, "0")}`;
};
export { daysInMonth, isoWeek };

export function shiftMinutes(shift: Shift): number {
    const parse = (s: string): number => {
        if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(s))
            throw new Error(`Invalid shift time: ${s}`);
        const [h, m] = s.split(":").map(Number);
        return h * 60 + m;
    };
    const start = parse(shift.start),
        end = parse(shift.end);
    let elapsed = end - start;
    if (elapsed < 0) elapsed += 1440;
    if (elapsed === 0) throw new Error("Shift start and end cannot be equal");
    const result = elapsed - shift.breakMinutes;
    if (
        !Number.isInteger(shift.breakMinutes) ||
        shift.breakMinutes < 0 ||
        result <= 0
    )
        throw new Error("Shift net duration must be positive");
    return result;
}
export function effectiveConstraints(
    employee: Employee,
    roles: Role[],
    globalMaxConsecutiveDays: number,
): EmployeeConstraints {
    const relevant = roles.filter((r) => employee.roleIds.includes(r.id));
    if (relevant.length !== employee.roleIds.length)
        throw new Error(`Unknown role for employee ${employee.id}`);
    const all = [employee.constraints, ...relevant.map((r) => r.constraints)];
    const minimum = (
        field: "maxConsecutiveDays" | "maxDaysPerWeek" | "maxMinutesPerWeek",
    ): number | null => {
        const values = all
            .map((c) => c[field])
            .filter((v): v is number => v !== null);
        return values.length ? Math.min(...values) : null;
    };
    const allowed = [1, 2, 3, 4, 5, 6, 7].filter((day) =>
        all.every((c) => c.allowedWeekdays.includes(day)),
    );
    return {
        maxConsecutiveDays: Math.min(
            globalMaxConsecutiveDays,
            minimum("maxConsecutiveDays") ?? globalMaxConsecutiveDays,
        ),
        maxDaysPerWeek: minimum("maxDaysPerWeek"),
        maxMinutesPerWeek: minimum("maxMinutesPerWeek"),
        allowedWeekdays: allowed,
    };
}
export function allowedForEmployee(shift: Shift, employee: Employee): boolean {
    return (
        employee.active &&
        (shift.allRoles ||
            shift.roleIds.some((role) => employee.roleIds.includes(role)))
    );
}
export function rulePeriods(rule: CoverageRule, month: string): RulePeriod[] {
    const selected = daysInMonth(month).filter(
        (d) =>
            rule.weekdays.includes(weekday(d)) &&
            (rule.dates.length === 0 || rule.dates.includes(d)),
    );
    if (rule.scope === "day")
        return selected.map((d) => ({ label: d, dates: [d] }));
    if (rule.scope === "month")
        return selected.length ? [{ label: month, dates: selected }] : [];
    const groups = new Map<string, string[]>();
    selected.forEach((d) => {
        const label = isoWeek(d);
        const dates = groups.get(label) ?? [];
        dates.push(d);
        groups.set(label, dates);
    });
    return [...groups].map(([label, dates]) => ({ label, dates }));
}

type Interval = {
    assignment: Assignment;
    start: number;
    end: number;
    minutes: number;
    date: string;
};
interface StaffingNeed {
    minimum: number;
    people: Set<string>;
}

// Capacitated bipartite matching: move a person to a different qualifying
// rule if that frees a place for someone with fewer options.
export function maximumStaffingCoverage(needs: StaffingNeed[]): number {
    const options = new Map<string, number[]>();
    const seats = needs.map((): string[] => []);
    needs.forEach((need, index) => {
        for (const id of [...need.people].sort()) {
            const choices = options.get(id) ?? [];
            choices.push(index);
            options.set(id, choices);
        }
    });
    function assign(id: string, seen: Set<number>): boolean {
        for (const index of options.get(id) ?? []) {
            if (seen.has(index)) continue;
            seen.add(index);
            if (seats[index].length < needs[index].minimum) {
                seats[index].push(id);
                return true;
            }
            for (let seat = 0; seat < seats[index].length; seat += 1) {
                if (assign(seats[index][seat], seen)) {
                    seats[index][seat] = id;
                    return true;
                }
            }
        }
        return false;
    }
    let covered = 0;
    for (const id of options.keys()) if (assign(id, new Set())) covered++;
    return covered;
}

function shiftTimes(date: string, shift: Shift) {
    const day = dateValue(date);
    const clock = (value: string) => Number(value.slice(0, 2)) * 60 + Number(value.slice(3));
    const start = clock(shift.start), end = clock(shift.end);
    return { start: day + start * 60000, end: day + (end <= start ? end + 1440 : end) * 60000 };
}

function workLimitIssues(
    employeeId: string,
    visible: ReadonlyMap<string, number>,
    outside: ReadonlyMap<string, number>,
    limits: EmployeeConstraints,
): Issue[] {
    const issues: Issue[] = [];
    const excess = (date: string, label: string, scope: string, total: number, cap: number, carried: number) => {
        if (total <= cap) return;
        const earlierOrLater = carried ? `, davon ${carried} aus anderen Monaten` : "";
        issues.push({
            severity: "error", employeeId, date,
            message: `${scope}: ${label} überschritten (${total} / ${cap}${earlierOrLater}).`,
        });
    };
    type Week = { first: string; days: number; minutes: number; carriedDays: number; carriedMinutes: number };
    const weeks = new Map<string, Week>();
    for (const [date, minutes] of [...visible].sort(([a], [b]) => a.localeCompare(b))) {
        const key = isoWeek(date);
        const week = weeks.get(key) ?? { first: date, days: 0, minutes: 0, carriedDays: 0, carriedMinutes: 0 };
        week.days++;
        week.minutes += minutes;
        weeks.set(key, week);
    }
    for (const [date, minutes] of outside) {
        const week = weeks.get(isoWeek(date));
        if (week) {
            week.carriedDays++;
            week.carriedMinutes += minutes;
        }
    }
    for (const [key, week] of weeks) {
        if (limits.maxDaysPerWeek !== null)
            excess(week.first, "Arbeitstage pro Woche", `ISO-Woche ${key}`,
                week.days + week.carriedDays, limits.maxDaysPerWeek, week.carriedDays);
        if (limits.maxMinutesPerWeek !== null)
            excess(week.first, "Arbeitsminuten pro Woche", `ISO-Woche ${key}`,
                week.minutes + week.carriedMinutes, limits.maxMinutesPerWeek, week.carriedMinutes);
    }
    const cap = limits.maxConsecutiveDays;
    if (cap !== null) {
        let start = "", end = "", previous = Number.NEGATIVE_INFINITY, count = 0, carried = 0, lastVisible = "";
        const checkRun = () => {
            if (lastVisible) excess(lastVisible, "Arbeitstage in Folge", `${start} bis ${end}`, count, cap, carried);
        };
        for (const date of [...outside.keys(), ...visible.keys()].sort()) {
            const stamp = dateValue(date);
            if (stamp - previous !== 86_400_000) {
                checkRun();
                start = date; count = 0; carried = 0; lastVisible = "";
            }
            previous = stamp; end = date; count++;
            if (visible.has(date)) lastVisible = date;
            else carried++;
        }
        checkRun();
    }
    return issues;
}

export interface DailyCoverage {
    date: string;
    key: string;
    label: string;
    ruleNames: string[];
    unit: "group" | CoverageRule["metric"];
    required: number;
    covered: number;
}
export function checkAssignments(state: PlannerState, assignments: Assignment[] = state.assignments): Issue[] {
    return reviewAssignments(state, assignments).issues;
}

/** One calculation supplies both rule violations and the overview of configured daily minima. */
export function reviewAssignments(
    state: PlannerState,
    assignments: Assignment[] = state.assignments,
): { issues: Issue[]; dailyCoverage: DailyCoverage[] } {
    const issues: Issue[] = [];
    const dailyCoverage: DailyCoverage[] = [];
    const employeeById = new Map(state.employees.map((e) => [e.id, e])),
        shiftById = new Map(state.shifts.map((s) => [s.id, s]));
    const monthDays = new Set(daysInMonth(state.month));
    const visible = assignments.filter((a) => monthDays.has(a.date));
    const priorEnd = new Map<string, { time: number; date: string }>();
    const laterStart = new Map<string, { time: number; date: string }>();
    const outsideWork = new Map<string, Map<string, number>>();
    for (const assignment of assignments) {
        if (monthDays.has(assignment.date)) continue;
        const shift = shiftById.get(assignment.shiftId);
        if (!shift || !employeeById.has(assignment.employeeId)) continue;
        let net: number;
        try { net = shiftMinutes(shift); } catch { continue; }
        const work = outsideWork.get(assignment.employeeId) ?? new Map<string, number>();
        work.set(assignment.date, (work.get(assignment.date) ?? 0) + net);
        outsideWork.set(assignment.employeeId, work);
        const { start, end } = shiftTimes(assignment.date, shift);
        if (assignment.date.slice(0, 7) < state.month) {
            const previous = priorEnd.get(assignment.employeeId);
            if (!previous || end > previous.time || (end === previous.time && assignment.date > previous.date))
                priorEnd.set(assignment.employeeId, { time: end, date: assignment.date });
        } else {
            const next = laterStart.get(assignment.employeeId);
            if (!next || start < next.time)
                laterStart.set(assignment.employeeId, { time: start, date: assignment.date });
        }
    }
    const seen = new Set<string>();
    const absentAssignments = new Set<Assignment>();
    const intervals = new Map<string, Interval[]>();
    for (const a of visible) {
        const employee = employeeById.get(a.employeeId),
            shift = shiftById.get(a.shiftId);
        if (!employee || !shift) {
            issues.push({
                severity: "error",
                message: "Assignment references an unknown employee or shift",
                employeeId: a.employeeId,
                date: a.date,
            });
            continue;
        }
        for (const companionId of shift.companionShiftIds) {
            if (
                !visible.some(
                    (item) =>
                        item.employeeId === a.employeeId &&
                        item.date === a.date &&
                        item.shiftId === companionId,
                )
            ) {
                issues.push({
                    severity: "error",
                    employeeId: a.employeeId,
                    date: a.date,
                    message: `${shift.code} muss am selben Tag mit ${shiftById.get(companionId)?.code} geplant werden`,
                });
            }
        }
        const duplicate = JSON.stringify([a.employeeId, a.shiftId, a.date]);
        if (seen.has(duplicate))
            issues.push({
                severity: "error",
                message: "Duplicate employee/shift/date assignment",
                employeeId: a.employeeId,
                date: a.date,
            });
        seen.add(duplicate);
        if (!allowedForEmployee(shift, employee))
            issues.push({
                severity: "error",
                message: "Employee is not eligible for this shift",
                employeeId: a.employeeId,
                date: a.date,
            });
        const absence = assignmentAbsence(employee, a.date, shift);
        if (absence) {
            absentAssignments.add(a);
            issues.push({
                severity: "error",
                message: `${shift.code} kann nicht geplant werden: ${absence}.`,
                employeeId: a.employeeId,
                date: a.date,
            });
        }
        const constraints = effectiveConstraints(
            employee,
            state.roles,
            state.settings.maxConsecutiveDays,
        );
        if (!constraints.allowedWeekdays.includes(weekday(a.date)))
            issues.push({
                severity: "error",
                message: "Employee is unavailable on this weekday",
                employeeId: a.employeeId,
                date: a.date,
            });
        let minutes = 0;
        try {
            minutes = shiftMinutes(shift);
        } catch (error) {
            issues.push({
                severity: "error",
                message:
                    error instanceof Error ? error.message : "Invalid shift",
                date: a.date,
            });
            continue;
        }
        const { start, end } = shiftTimes(a.date, shift);
        const list = intervals.get(a.employeeId) ?? [];
        list.push({ assignment: a, start, end, minutes, date: a.date });
        intervals.set(a.employeeId, list);
    }
    for (const [employeeId, list] of intervals) {
        const employee = employeeById.get(employeeId);
        if (!employee) continue;
        const c = effectiveConstraints(
            employee,
            state.roles,
            state.settings.maxConsecutiveDays,
        );
        const byDate = new Map<string, Interval[]>();
        list.forEach((i) => {
            const d = byDate.get(i.date) ?? [];
            d.push(i);
            byDate.set(i.date, d);
        });
        for (const [date, items] of byDate) {
            items.sort((a, b) => a.start - b.start);
            let total = 0;
            items.forEach((item, index) => {
                total += item.minutes;
                if (index > 0 && item.start < items[index - 1].end)
                    issues.push({
                        severity: "error",
                        message: "Overlapping shifts",
                        employeeId,
                        date,
                    });
            });
            if (total > state.settings.maxMinutesPerDay)
                issues.push({
                    severity: "error",
                    message: "Daily working-time maximum exceeded",
                    employeeId,
                    date,
                });
        }
        const ordered = [...list].sort((a, b) => a.start - b.start);
        for (let i = 1; i < ordered.length; i++)
            if (ordered[i].start < ordered[i - 1].end)
                issues.push({
                    severity: "error",
                    message: "Overlapping shifts",
                    employeeId,
                    date: ordered[i].date,
                });
        const byStartDate = [...byDate].sort(([a], [b]) => a.localeCompare(b));
        for (let i = 1; i < byStartDate.length; i++) {
            const prior = byStartDate[i - 1][1].reduce(
                    (x, y) => Math.max(x, y.end),
                    0,
                ),
                next = byStartDate[i][1].reduce(
                    (x, y) => Math.min(x, y.start),
                    Number.POSITIVE_INFINITY,
                );
            if (next - prior < state.settings.minRestMinutes * 60000)
                issues.push({
                    severity: "error",
                    message: "Minimum rest time exceeded",
                    employeeId,
                    date: byStartDate[i][0],
                });
        }
        const seenEdges = new Set<string>();
        for (const interval of list) {
            const rest = state.settings.minRestMinutes * 60000;
            const prior = priorEnd.get(employeeId), later = laterStart.get(employeeId);
            const conflict = prior && interval.start - prior.time < rest ? prior
                : later && later.time - interval.end < rest ? later : null;
            if (!conflict) continue;
            const edge = `${interval.date}/${conflict.date}`;
            if (seenEdges.has(edge)) continue;
            seenEdges.add(edge);
            issues.push({
                severity: "error", employeeId, date: interval.date,
                message: `${interval.date}: Ruhezeit zum bestehenden Dienst am ${conflict.date} unterschritten.`,
            });
        }
        const work = new Map([...byDate].map(([day, shifts]) =>
            [day, shifts.reduce((sum, shift) => sum + shift.minutes, 0)]));
        issues.push(...workLimitIssues(employeeId, work, outsideWork.get(employeeId) ?? new Map(), c));
    }
    const staffing = new Map<string, {date: string; group: string; needs: StaffingNeed[]; ruleNames: string[]}>();
    for (const rule of state.rules.filter((r) => r.enabled)) {
        for (const period of rulePeriods(rule, state.month)) {
            const matches = visible
                .filter((a) => period.dates.includes(a.date))
                .filter((a) => {
                    const e = employeeById.get(a.employeeId),
                        s = shiftById.get(a.shiftId);
                    return (
                        !!e &&
                        !!s &&
                        (rule.roleIds.length === 0 ||
                            rule.roleIds.some((id) =>
                                e.roleIds.includes(id),
                            )) &&
                        (rule.shiftIds.length === 0 ||
                            rule.shiftIds.includes(s.id))
                    );
                });
            const staffed = matches.filter((a) => !absentAssignments.has(a));
            const people = new Set(staffed.map((a) => a.employeeId));
            const below = (rule.metric === "employees" ? people.size : staffed.length);
            const above = rule.metric === "employees" ? new Set(matches.map((a) => a.employeeId)).size : matches.length;
            if (rule.staffingGroup !== null && rule.min !== null) {
                const key = `${period.label}:${rule.staffingGroup}`;
                const entry = staffing.get(key) ?? { date: period.label, group: rule.staffingGroup, needs: [], ruleNames: [] };
                entry.needs.push({ minimum: rule.min, people });
                entry.ruleNames.push(rule.name);
                staffing.set(key, entry);
            } else if (rule.scope === "day" && rule.min !== null && rule.min > 0) {
                dailyCoverage.push({ date: period.label, key: `rule:${rule.id}`, label: rule.name,
                    ruleNames: [], unit: rule.metric, required: rule.min, covered: below });
            }
            if (
                (rule.staffingGroup === null && rule.min !== null && below < rule.min) ||
                (rule.max !== null && above > rule.max)
            )
                issues.push({
                    severity: "error",
                    message: `Coverage rule ${rule.name} violated for ${period.label}: ${rule.max !== null && above > rule.max ? above : below}`,
                    ruleId: rule.id,
                    ...(rule.scope === "day" ? { date: period.label } : {}),
                });
            if (
                rule.scope === "week" &&
                daysInMonth(state.month).filter(
                    (d) => isoWeek(d) === period.label,
                ).length < 7
            )
                issues.push({
                    severity: "warning",
                    message: `Besetzungsregel ${rule.name} zählt in ${period.label} nur die Tage dieses Monats.`,
                    ruleId: rule.id,
                });
        }
    }
    for (const {date, group, needs, ruleNames} of staffing.values()) {
        const required = needs.reduce((sum, need) => sum + need.minimum, 0);
        const covered = maximumStaffingCoverage(needs);
        dailyCoverage.push({ date, key: `group:${group}`, label: group, ruleNames,
            unit: "group", required, covered });
        const vacancies = required - covered;
        if (vacancies > 0) issues.push({
            severity: "error", date,
            message: `${date} · Besetzungsgruppe ${group}: ${covered} von ${required} Plätzen besetzt. `
                + (vacancies === 1 ? "1 Platz fehlt." : `${vacancies} Plätze fehlen.`),
        });
    }
    dailyCoverage.sort((a, b) => a.date.localeCompare(b.date) ||
        a.label.localeCompare(b.label, "de-DE") || a.key.localeCompare(b.key));
    return { issues, dailyCoverage };
}

export function companionGroup(shiftId: string, shifts: Shift[]): Shift[] {
    const found = new Map<string, Shift>();
    const pending = [shiftId];
    while (pending.length) {
        const id = pending.pop();
        if (!id || found.has(id)) continue;
        const shift = shifts.find((item) => item.id === id);
        if (!shift) throw new Error("Unbekannte Schichtkombination");
        found.set(id, shift);
        pending.push(...shift.companionShiftIds);
    }
    return [...found.values()];
}
export function planningRows(
    employee: Employee,
    shifts: Shift[],
    assignments: Assignment[],
): string[] {
    return [
        ...new Set(
            shifts
                .filter(
                    (shift) =>
                        allowedForEmployee(shift, employee) ||
                        assignments.some(
                            (item) =>
                                item.employeeId === employee.id &&
                                item.shiftId === shift.id,
                        ),
                )
                .map((shift) => shift.planRow),
        ),
    ];
}
