import { monthlyTargetMinutes } from "./targets";
import { actualWorkKey, validActualMinutes } from "./actualWork";
import type {
    ActualWork,
    Absence,
    Assignment,
    CoverageRule,
    Employee,
    EmployeeConstraints,
    PlannerState,
    Role,
    Shift,
    ShiftWish,
} from "./types";

const keys = (value: object): string[] => Object.keys(value).sort();
const exact = (value: unknown, expected: string[], label: string): void => {
    if (
        typeof value !== "object" ||
        value === null ||
        keys(value).join("|") !== [...expected].sort().join("|")
    ) {
        throw new Error(`${label} has an invalid shape`);
    }
};
const record = (value: unknown, label: string): Record<string, unknown> => {
    if (typeof value !== "object" || value === null || Array.isArray(value))
        throw new Error(`${label} must be an object`);
    return value as Record<string, unknown>;
};
const string = (value: unknown, label: string): string => {
    if (typeof value !== "string" || value.length === 0)
        throw new Error(`${label} must be a non-empty string`);
    return value;
};
const bool = (value: unknown, label: string): boolean => {
    if (typeof value !== "boolean") throw new Error(`${label} must be boolean`);
    return value;
};
const integer = (value: unknown, label: string, nonnegative = true): number => {
    if (
        typeof value !== "number" ||
        !Number.isFinite(value) ||
        !Number.isSafeInteger(value) ||
        (nonnegative && value < 0)
    )
        throw new Error(`${label} must be a finite integer`);
    return value;
};
const nullableInteger = (value: unknown, label: string): number | null =>
    value === null ? null : integer(value, label);
const array = (value: unknown, label: string): unknown[] => {
    if (!Array.isArray(value)) throw new Error(`${label} must be an array`);
    return value;
};
const ids = (value: unknown, label: string, allowEmpty = true): string[] => {
    const result = array(value, label).map((v, i) =>
        string(v, `${label}[${i}]`),
    );
    if (!allowEmpty && result.length === 0)
        throw new Error(`${label} must not be empty`);
    if (new Set(result).size !== result.length)
        throw new Error(`${label} contains duplicates`);
    return result;
};
const weekdays = (
    value: unknown,
    label: string,
    allowEmpty = true,
): number[] => {
    const result = array(value, label).map((v, i) =>
        integer(v, `${label}[${i}]`),
    );
    if (!allowEmpty && result.length === 0)
        throw new Error(`${label} must not be empty`);
    if (
        result.some((v) => v < 1 || v > 7) ||
        new Set(result).size !== result.length
    )
        throw new Error(`${label} must contain unique ISO weekdays 1..7`);
    return result;
};
const isoDate = (value: unknown, label: string): string => {
    const s = string(value, label);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s))
        throw new Error(`${label} must be ISO date`);
    const d = new Date(`${s}T00:00:00Z`);
    if (
        Number.isNaN(d.getTime()) ||
        d.getUTCFullYear() < 1 ||
        d.toISOString().slice(0, 10) !== s
    )
        throw new Error(`${label} is invalid`);
    return s;
};
const month = (value: unknown): string => {
    const s = string(value, "month");
    if (!/^\d{4}-\d{2}$/.test(s)) throw new Error("month must be YYYY-MM");
    const d = new Date(`${s}-01T00:00:00Z`);
    if (
        Number.isNaN(d.getTime()) ||
        d.getUTCFullYear() < 1 ||
        d.toISOString().slice(0, 7) !== s
    )
        throw new Error("month is invalid");
    return s;
};
const constraints = (value: unknown, label: string): EmployeeConstraints => {
    const r = record(value, label);
    exact(
        r,
        [
            "maxConsecutiveDays",
            "maxDaysPerWeek",
            "maxMinutesPerWeek",
            "allowedWeekdays",
        ],
        label,
    );
    return {
        maxConsecutiveDays: nullableInteger(
            r.maxConsecutiveDays,
            `${label}.maxConsecutiveDays`,
        ),
        maxDaysPerWeek: nullableInteger(
            r.maxDaysPerWeek,
            `${label}.maxDaysPerWeek`,
        ),
        maxMinutesPerWeek: nullableInteger(
            r.maxMinutesPerWeek,
            `${label}.maxMinutesPerWeek`,
        ),
        allowedWeekdays: weekdays(
            r.allowedWeekdays,
            `${label}.allowedWeekdays`,
        ),
    };
};
const uniqueEntities = (items: unknown[], label: string): void => {
    const seen = new Set<string>();
    items.forEach((v, i) => {
        const id = record(v, `${label}[${i}]`).id;
        if (typeof id !== "string" || seen.has(id))
            throw new Error(`${label} IDs must be unique non-empty strings`);
        seen.add(id);
    });
};

export function validatePlanner(input: unknown): PlannerState {
    const root = record(input, "planner");
    exact(
        root,
        [
            "schemaVersion",
            "month",
            "roles",
            "employees",
            "shifts",
            "rules",
            "assignments",
            ...((root.schemaVersion === 11 || root.schemaVersion === 12) ? ["actualWork"] : []),
            ...(root.schemaVersion === 12 ? ["wishes"] : []),
            "settings",
        ],
        "planner",
    );
    if (
        root.schemaVersion !== 2 &&
        root.schemaVersion !== 3 &&
        root.schemaVersion !== 4 &&
        root.schemaVersion !== 5 &&
        root.schemaVersion !== 6 &&
        root.schemaVersion !== 7 &&
        root.schemaVersion !== 8 &&
        root.schemaVersion !== 9 &&
        root.schemaVersion !== 10 &&
        root.schemaVersion !== 11 &&
        root.schemaVersion !== 12
    )
        throw new Error("Unsupported schemaVersion");
    const roleValues = array(root.roles, "roles");
    const employeeValues = array(root.employees, "employees");
    const shiftValues = array(root.shifts, "shifts");
    const ruleValues = array(root.rules, "rules");
    const assignmentValues = array(root.assignments, "assignments");
    uniqueEntities(roleValues, "roles");
    uniqueEntities(employeeValues, "employees");
    uniqueEntities(shiftValues, "shifts");
    uniqueEntities(ruleValues, "rules");
    uniqueEntities(assignmentValues, "assignments");
    const roles: Role[] = roleValues.map((v, i) => {
        const r = record(v, `roles[${i}]`);
        exact(r, ["id", "name", "constraints"], `roles[${i}]`);
        return {
            id: string(r.id, `roles[${i}].id`),
            name: string(r.name, `roles[${i}].name`),
            constraints: constraints(r.constraints, `roles[${i}].constraints`),
        };
    });
    const roleSet = new Set(roles.map((r) => r.id));
    const employees: Employee[] = employeeValues.map((v, i) => {
        const r = record(v, `employees[${i}]`);
        exact(
            r,
            [
                "id",
                "name",
                "roleIds",
                "active",
                Number(root.schemaVersion) >= 5
                    ? "weeklyTargetMinutes"
                    : "targetMinutes",
                "constraints",
                "unavailableDates",
                ...(Number(root.schemaVersion) >= 9 ? ["absences"] : []),
                ...(Number(root.schemaVersion) >= 10 ? ["offWeekendAnchor"] : []),
            ],
            `employees[${i}]`,
        );
        const roleIds = ids(r.roleIds, `employees[${i}].roleIds`, false);
        if (roleIds.some((id) => !roleSet.has(id)))
            throw new Error(`employees[${i}] references unknown role`);
        const dates = array(
            r.unavailableDates,
            `employees[${i}].unavailableDates`,
        ).map((d, j) => isoDate(d, `employees[${i}].unavailableDates[${j}]`));
        if (new Set(dates).size !== dates.length)
            throw new Error("duplicate unavailable date");
        const absences: Absence[] = Number(root.schemaVersion) >= 9
            ? array(r.absences, `employees[${i}].absences`).map((value, j) => {
                const label = `employees[${i}].absences[${j}]`;
                const entry = record(value, label);
                exact(entry, ["date", "kind", "creditMinutes"], label);
                const date = isoDate(entry.date, label + ".date");
                const kind = entry.kind;
                const creditMinutes = nullableInteger(entry.creditMinutes, label + ".creditMinutes");
                if ((kind !== "dayOff" && kind !== "vacation") ||
                    (creditMinutes !== null && (kind === "dayOff" || creditMinutes > 1440)))
                    throw new Error(`${label} has an invalid absence type or credit`);
                return {date, kind, creditMinutes};
            })
            : [];
        if (new Set(absences.map((item) => item.date)).size !== absences.length)
            throw new Error("duplicate typed absence date");
        const offWeekendAnchor = Number(root.schemaVersion) >= 10 && r.offWeekendAnchor !== null
            ? isoDate(r.offWeekendAnchor, `employees[${i}].offWeekendAnchor`) : null;
        if (offWeekendAnchor && new Date(`${offWeekendAnchor}T00:00:00Z`).getUTCDay() !== 6)
            throw new Error("Für den Wochenendrhythmus bitte einen tatsächlich freien Samstag wählen.");
        const weeklyTargetMinutes = nullableInteger(
            Number(root.schemaVersion) >= 5
                ? r.weeklyTargetMinutes
                : r.targetMinutes,
            `employees[${i}].weeklyTargetMinutes`,
        );
        monthlyTargetMinutes(weeklyTargetMinutes, month(root.month));
        return {
            id: string(r.id, `employees[${i}].id`),
            name: string(r.name, `employees[${i}].name`),
            roleIds,
            active: bool(r.active, `employees[${i}].active`),
            weeklyTargetMinutes,
            constraints: constraints(
                r.constraints,
                `employees[${i}].constraints`,
            ),
            unavailableDates: dates,
            absences,
            offWeekendAnchor,
        };
    });
    const shifts: Shift[] = shiftValues.map((v, i) => {
        const r = record(v, `shifts[${i}]`);
        exact(
            r,
            [
                "id",
                "code",
                "name",
                "start",
                "end",
                "breakMinutes",
                "allRoles",
                "roleIds",
                ...(Number(root.schemaVersion) >= 4
                    ? ["planRow", "companionShiftIds"]
                    : []),
            ],
            `shifts[${i}]`,
        );
        const allRoles = bool(r.allRoles, `shifts[${i}].allRoles`);
        const roleIds = ids(r.roleIds, `shifts[${i}].roleIds`, allRoles);
        if (roleIds.some((id) => !roleSet.has(id)))
            throw new Error("shift references unknown role");
        const start = string(r.start, `shifts[${i}].start`),
            end = string(r.end, `shifts[${i}].end`);
        if (
            !/^([01]\d|2[0-3]):[0-5]\d$/.test(start) ||
            !/^([01]\d|2[0-3]):[0-5]\d$/.test(end) ||
            start === end
        )
            throw new Error(`shifts[${i}] has invalid time range`);
        const startMinutes =
                Number(start.slice(0, 2)) * 60 + Number(start.slice(3)),
            endMinutes = Number(end.slice(0, 2)) * 60 + Number(end.slice(3));
        const elapsed =
            endMinutes < startMinutes
                ? endMinutes + 1440 - startMinutes
                : endMinutes - startMinutes;
        const breakMinutes = integer(
            r.breakMinutes,
            `shifts[${i}].breakMinutes`,
        );
        if (breakMinutes >= elapsed)
            throw new Error(`shifts[${i}] net duration must be positive`);
        return {
            id: string(r.id, `shifts[${i}].id`),
            code: string(r.code, `shifts[${i}].code`),
            name: string(r.name, `shifts[${i}].name`),
            start,
            end,
            planRow:
                Number(root.schemaVersion) >= 4
                    ? string(r.planRow, `shifts[${i}].planRow`).trim()
                    : "Allgemein",
            companionShiftIds:
                Number(root.schemaVersion) >= 4
                    ? ids(r.companionShiftIds, `shifts[${i}].companionShiftIds`)
                    : [],
            breakMinutes,
            allRoles,
            roleIds,
        };
    });
    if (new Set(shifts.map((s) => s.code)).size !== shifts.length)
        throw new Error("shift codes must be unique");
    const employeeSet = new Set(employees.map((e) => e.id));
    const shiftSet = new Set(shifts.map((s) => s.id));
    for (const shift of shifts) {
        if (!shift.planRow) throw new Error("Planzeile darf nicht leer sein");
        for (const id of shift.companionShiftIds) {
            const other = shifts.find((item) => item.id === id);
            if (
                !other ||
                id === shift.id ||
                !other.companionShiftIds.includes(shift.id)
            )
                throw new Error(
                    "Schichtkombination muss bekannte, unterschiedliche Schichten gegenseitig verbinden",
                );
        }
    }
    const rules: CoverageRule[] = ruleValues.map((v, i) => {
        const r = record(v, `rules[${i}]`);
        exact(
            r,
            [
                "id",
                "name",
                "enabled",
                "scope",
                "metric",
                "min",
                "max",
                "roleIds",
                "shiftIds",
                "weekdays",
                "dates",
                ...(Number(root.schemaVersion) >= 8 ? ["staffingGroup"] : []),
            ],
            `rules[${i}]`,
        );
        const min = nullableInteger(r.min, `rules[${i}].min`),
            max = nullableInteger(r.max, `rules[${i}].max`);
        if (min === null && max === null)
            throw new Error("rule needs min or max");
        if (min !== null && max !== null && min > max)
            throw new Error("rule min exceeds max");
        const scope = string(r.scope, `rules[${i}].scope`);
        if (!["day", "week", "month"].includes(scope))
            throw new Error("invalid rule scope");
        const metric = string(r.metric, `rules[${i}].metric`);
        if (!["employees", "assignments"].includes(metric))
            throw new Error("invalid rule metric");
        const roleIds = ids(r.roleIds, `rules[${i}].roleIds`),
            shiftIds = ids(r.shiftIds, `rules[${i}].shiftIds`);
        if (
            roleIds.some((id) => !roleSet.has(id)) ||
            shiftIds.some((id) => !shiftSet.has(id))
        )
            throw new Error("rule references unknown ID");
        const staffingGroup = Number(root.schemaVersion) >= 8 && r.staffingGroup !== null
            ? string(r.staffingGroup, `rules[${i}].staffingGroup`) : null;
        if (staffingGroup !== null && (
            staffingGroup.trim() !== staffingGroup || !/^[a-z0-9][a-z0-9_-]{0,39}$/.test(staffingGroup) || scope !== "day"
            || metric !== "employees" || min === null || min < 1 || min > 100
            || roleIds.length === 0 || shiftIds.length === 0
        )) throw new Error(
            "Besetzungsgruppe: Kürzel mit 1–40 Zeichen (a–z, 0–9, - oder _), Tagesregel, "
            + "Mitarbeitende, Minimum 1–100 sowie Rollen- und Schichtfilter erforderlich."
        );
        return {
            staffingGroup,
            id: string(r.id, `rules[${i}].id`),
            name: string(r.name, `rules[${i}].name`),
            enabled: bool(r.enabled, `rules[${i}].enabled`),
            scope: scope as CoverageRule["scope"],
            metric: metric as CoverageRule["metric"],
            min,
            max,
            roleIds,
            shiftIds,
            weekdays: weekdays(r.weekdays, `rules[${i}].weekdays`, false),
            dates: array(r.dates, `rules[${i}].dates`).map((d, j) =>
                isoDate(d, `rules[${i}].dates[${j}]`),
            ),
        };
    });
    for (const rule of rules)
        if (new Set(rule.dates).size !== rule.dates.length)
            throw new Error("duplicate rule date");
    const assignments: Assignment[] = assignmentValues.map((v, i) => {
        const r = record(v, `assignments[${i}]`);
        exact(
            r,
            ["id", "employeeId", "shiftId", "date", "locked"],
            `assignments[${i}]`,
        );
        const employeeId = string(r.employeeId, "employeeId"),
            shiftId = string(r.shiftId, "shiftId");
        if (!employeeSet.has(employeeId) || !shiftSet.has(shiftId))
            throw new Error("assignment references unknown entity");
        return {
            id: string(r.id, `assignments[${i}].id`),
            employeeId,
            shiftId,
            date: isoDate(r.date, `assignments[${i}].date`),
            locked: bool(r.locked, `assignments[${i}].locked`),
        };
    });
    const assignmentKeys = assignments.map((a) =>
        JSON.stringify([a.employeeId, a.shiftId, a.date]),
    );
    if (new Set(assignmentKeys).size !== assignmentKeys.length)
        throw new Error("duplicate employee/shift/date assignment");
    const actualWork: ActualWork[] = (root.schemaVersion === 11 || root.schemaVersion === 12)
        ? array(root.actualWork, "actualWork").map((value, i) => {
            const label = `actualWork[${i}]`;
            const entry = record(value, label);
            exact(entry, ["employeeId", "date", "minutes"], label);
            const employeeId = string(entry.employeeId, label + ".employeeId");
            if (!employeeSet.has(employeeId)) throw new Error(`${label}: Unbekannte Person.`);
            const minutes = integer(entry.minutes, label + ".minutes");
            if (!validActualMinutes(minutes)) throw new Error(`${label}: Ungültige Ist-Arbeitszeit.`);
            return { employeeId, date: isoDate(entry.date, label + ".date"), minutes };
        })
        : [];
    if (new Set(actualWork.map(actualWorkKey)).size !== actualWork.length)
        throw new Error("Doppelte Ist-Arbeitszeit für dieselbe Person und dasselbe Datum.");
    const rawWishes = root.schemaVersion === 12 ? array(root.wishes, "wishes") : [];
    if (rawWishes.length > 5000) throw new Error("Höchstens 5.000 Schichtwünsche möglich.");
    const seenWishes = new Set<string>();
    const wishes: ShiftWish[] = rawWishes.map((value, i) => {
        const label = `wishes[${i}]`;
        const entry = record(value, label);
        exact(entry, ["employeeId", "date", "kind", "shiftId"], label);
        const employeeId = string(entry.employeeId, label + ".employeeId");
        const date = isoDate(entry.date, label + ".date");
        const kind = entry.kind;
        if (!employeeSet.has(employeeId) || (kind !== "free" && kind !== "work"))
            throw new Error(`${label}: Ungültige Person oder Wunschart.`);
        const shiftId = entry.shiftId === null ? null : string(entry.shiftId, label + ".shiftId");
        if (shiftId !== null && (kind === "free" || !shiftSet.has(shiftId)))
            throw new Error(`${label}: Ungültige Wunschschicht.`);
        const key = JSON.stringify([employeeId, date]);
        if (seenWishes.has(key)) throw new Error("Pro Person und Tag ist nur ein Schichtwunsch möglich.");
        seenWishes.add(key);
        return { employeeId, date, kind, shiftId };
    });
    const s = record(root.settings, "settings");
    exact(
        s,
        root.schemaVersion === 2
            ? ["minRestMinutes", "maxMinutesPerDay", "objective"]
            : [
                  "minRestMinutes",
                  "maxMinutesPerDay",
                  "objective",
                  "maxConsecutiveDays",
                  ...(Number(root.schemaVersion) >= 6 ? ["preferredDaysPerWeek"] : []),
                  ...(Number(root.schemaVersion) >= 7 ? ["targetCalendar", "targetExcludedDates"] : []),
              ],
        "settings",
    );
    // Explicit schema 2 to 3 upgrade: preserve all data and add the shared limit.
    const maxConsecutiveDays =
        root.schemaVersion === 2
            ? 11
            : integer(s.maxConsecutiveDays, "settings.maxConsecutiveDays");
    if (maxConsecutiveDays < 1)
        throw new Error("Maximale Folgetage müssen mindestens 1 sein");
    const preferredDaysPerWeek =
        Number(root.schemaVersion) >= 6
            ? nullableInteger(
                  s.preferredDaysPerWeek,
                  "settings.preferredDaysPerWeek",
              )
            : null;
    if (
        preferredDaysPerWeek !== null &&
        (preferredDaysPerWeek < 1 || preferredDaysPerWeek > 7)
    )
        throw new Error("Wochenziel muss zwischen 1 und 7 Tagen liegen");
    const targetCalendar = Number(root.schemaVersion) >= 7 ? s.targetCalendar : "calendarDays";
    if (targetCalendar !== "calendarDays" && targetCalendar !== "weekdays")
        throw new Error("Ungültige Monatssoll-Berechnung");
    const targetExcludedDates = Number(root.schemaVersion) >= 7
        ? ids(s.targetExcludedDates, "settings.targetExcludedDates")
            .map((date) => isoDate(date, "settings.targetExcludedDates"))
            .sort()
        : [];
    const objective = string(s.objective, "settings.objective");
    if (objective !== "demand" && objective !== "targets")
        throw new Error("invalid objective");
    const maxMinutesPerDay = integer(
        s.maxMinutesPerDay,
        "settings.maxMinutesPerDay",
    );
    if (maxMinutesPerDay <= 0)
        throw new Error("settings.maxMinutesPerDay must be positive");
    return {
        schemaVersion: 12,
        month: month(root.month),
        roles,
        employees,
        shifts,
        rules,
        assignments,
        actualWork,
        wishes,
        settings: {
            preferredDaysPerWeek,
            targetCalendar,
            targetExcludedDates,
            maxConsecutiveDays,
            minRestMinutes: integer(
                s.minRestMinutes,
                "settings.minRestMinutes",
            ),
            maxMinutesPerDay,
            objective: objective as "demand" | "targets",
        },
    };
}
