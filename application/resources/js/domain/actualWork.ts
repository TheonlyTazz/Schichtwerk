import type { ActualWork, Assignment, PlannerState } from "./types";

/** A manually recorded civil day, independent of planned shifts and credited absence. */
export function monthActualWork(records: readonly ActualWork[], employeeId: string, month: string): ActualWork[] {
    return records.filter((entry) => entry.employeeId === employeeId && entry.date.startsWith(month + "-"))
        .sort((a, b) => a.date.localeCompare(b.date));
}

/** Review candidates only, not a claim that a planned shift was worked. */
export function plannedDaysWithoutActual(
    assignments: readonly Assignment[], records: readonly ActualWork[], employeeId: string, month: string,
): string[] {
    const recorded = new Set(monthActualWork(records, employeeId, month).map(entry => entry.date));
    const dates = new Set<string>();
    for (const shift of assignments) {
        if (shift.employeeId === employeeId && shift.date.startsWith(month + "-") && !recorded.has(shift.date))
            dates.add(shift.date);
    }
    return [...dates].sort();
}

export function actualWorkKey(entry: Pick<ActualWork, "employeeId" | "date">): string {
    return JSON.stringify([entry.employeeId, entry.date]);
}

export function losesActualWork(current: readonly ActualWork[], incoming: readonly ActualWork[]): boolean {
    const next = new Map(incoming.map((entry) => [actualWorkKey(entry), entry.minutes]));
    return current.some((entry) => next.get(actualWorkKey(entry)) !== entry.minutes);
}

export function validActualMinutes(value: number): boolean {
    return Number.isInteger(value) && value >= 0 && value <= 1440;
}

/** The solver sees the planning contract only. Actual work never leaves the browser with a solver request. */
export function solverPlan(state: PlannerState) {
    const wishes = state.wishes.filter((wish) => wish.date.startsWith(state.month + "-"));
    return {
        ...(wishes.length ? { schemaVersion: 12, wishes } : { schemaVersion: 10 }),
        month: state.month,
        roles: state.roles,
        employees: state.employees,
        shifts: state.shifts,
        rules: state.rules,
        assignments: state.assignments,
        settings: state.settings,
    } as const;
}

export function parseActualDuration(input: string): number | null {
    const parts = /^(\d{1,2}):([0-5]\d)$/.exec(input.trim());
    if (!parts) return null;
    const value = Number(parts[1]) * 60 + Number(parts[2]);
    return validActualMinutes(value) ? value : null;
}

export function actualDuration(minutes: number): string {
    return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}
