import { shiftMinutes } from "./constraints";
import type { Assignment, PlannerState } from "./types";

export interface AssignmentChange {
    employeeId: string;
    employee: string;
    shiftId: string;
    shift: string;
    minutes: number;
    kind: "added" | "removed";
}
export interface ChangeDay {
    date: string;
    entries: AssignmentChange[];
}

/** Compare actual assignment keys, not solver UUIDs or the returned order. */
export function summarizeOptimization(before: PlannerState, after: PlannerState) {
    const prefix = before.month + "-";
    const assignmentKey = (a: Assignment) => JSON.stringify([a.date, a.employeeId, a.shiftId]);
    const old = new Map(before.assignments.filter(a => a.date.startsWith(prefix)).map(a => [assignmentKey(a), a]));
    const next = new Map(after.assignments.filter(a => a.date.startsWith(prefix)).map(a => [assignmentKey(a), a]));
    const employees = new Map(before.employees.map(e => [e.id, e.name]));
    const shifts = new Map(before.shifts.map(s => [s.id, s]));
    const groups = new Map<string, ChangeDay>();
    let added = 0, removed = 0, minuteDelta = 0;
    const record = (a: Assignment, kind: AssignmentChange["kind"]) => {
        const shift = shifts.get(a.shiftId);
        if (!shift) throw new Error("Unbekannte Schicht in der Planungsvorschau.");
        const minutes = shiftMinutes(shift);
        const day = groups.get(a.date) ?? { date: a.date, entries: [] };
        day.entries.push({
            employeeId: a.employeeId, employee: employees.get(a.employeeId) ?? "",
            shiftId: a.shiftId, shift: shift.code, minutes, kind,
        });
        groups.set(a.date, day);
        if (kind === "added") { added++; minuteDelta += minutes; }
        else { removed++; minuteDelta -= minutes; }
    };
    for (const [key, a] of old) if (!next.has(key)) record(a, "removed");
    for (const [key, a] of next) if (!old.has(key)) record(a, "added");
    const dates = [...groups.values()].sort((a,b) => a.date.localeCompare(b.date));
    for (const day of dates) day.entries.sort((a,b) =>
        (a.kind === b.kind ? 0 : a.kind === "removed" ? -1 : 1)
        || a.employee.localeCompare(b.employee, "de") || a.employeeId.localeCompare(b.employeeId)
        || a.shift.localeCompare(b.shift, "de"));
    return { dates, added, removed, minuteDelta };
}
