import { monthActualWork } from "./actualWork";
import { daysInMonth } from "./constraints";
import { plannedContributions } from "./hourTotals";
import type { ActualWork, Assignment, Employee, Shift } from "./types";

/** Read-only view. A missing actual or unconfirmed credit is never treated as recorded zero. */
export function hourReview(
    employee: Employee, month: string, shifts: readonly Shift[], assignments: readonly Assignment[],
    actualWork: readonly ActualWork[],
) {
    const plan = new Map<string, ReturnType<typeof plannedContributions>>();
    for (const contribution of plannedContributions(employee.id, month, shifts, assignments)) {
        const date = contribution.assignment.date;
        const day = plan.get(date);
        if (day) day.push(contribution);
        else plan.set(date, [contribution]);
    }
    const vacation = new Map(employee.absences.filter(entry => entry.kind === "vacation")
        .map(entry => [entry.date, entry]));
    const actual = new Map(monthActualWork(actualWork, employee.id, month).map(entry => [entry.date, entry.minutes]));
    return daysInMonth(month).flatMap(date => {
        const planned = plan.get(date);
        const leave = vacation.get(date);
        const recorded = actual.get(date);
        if (!planned && !leave && recorded === undefined) return [];
        return [{
            date,
            shifts: (planned ?? []).sort((a, b) => a.shift.start.localeCompare(b.shift.start) ||
                a.assignment.id.localeCompare(b.assignment.id)),
            credit: leave?.creditMinutes,
            actual: recorded,
        }];
    });
}
