import type { Assignment, Employee, Shift, TargetCalendarSettings } from "./types";
import { monthlyTargetMinutes } from "./targets";
import { absenceOn, isRotationOff } from "./absences";
import { daysInMonth, shiftMinutes } from "./constraints";

export function openVacationCredits(employees: Employee[], month: string) {
    return employees.flatMap((employee) => {
        const dates = employee.absences
            .filter((entry) => entry.kind === "vacation" && entry.creditMinutes === null &&
                entry.date.startsWith(`${month}-`))
            .map((entry) => entry.date).sort();
        return dates.length ? [{employeeId: employee.id, name: employee.name, dates}] : [];
    });
}

export interface HourTotals {
    target: number | null;
    planned: number;
    credited: number;
    daysOff: number;
    unconfirmedVacationDays: number;
    accounted: number;
    difference: number | null;
}
/** Accounting day follows the plan's start date, including overnight services. */
export function plannedContributions(
    employeeId: string, month: string, shifts: readonly Shift[], assignments: readonly Assignment[],
) {
    const byId = new Map(shifts.map(shift => [shift.id, shift]));
    return assignments.flatMap(assignment => {
        if (assignment.employeeId !== employeeId || !assignment.date.startsWith(month + "-")) return [];
        const shift = byId.get(assignment.shiftId);
        if (!shift) throw new Error("Unknown shift in hour totals");
        return [{ assignment, shift, minutes: shiftMinutes(shift) }];
    });
}

export function employeeHourTotals(
    employee: Employee,
    month: string,
    shifts: Shift[],
    assignments: Assignment[],
    settings?: TargetCalendarSettings,
): HourTotals {
    const target = monthlyTargetMinutes(employee.weeklyTargetMinutes, month, settings);
    const planned = plannedContributions(employee.id, month, shifts, assignments)
        .reduce((total, entry) => total + entry.minutes, 0);
    const vacation = employee.absences.filter((entry) =>
        entry.kind === "vacation" && entry.date.startsWith(`${month}-`),
    );
    const credited = vacation.reduce((sum, entry) => sum + (entry.creditMinutes ?? 0), 0);
    const accounted = planned + credited;
    const daysOff = daysInMonth(month).filter((date) => {
        const absence = absenceOn(employee, date);
        return absence ? absence.kind === "dayOff" : isRotationOff(date, employee.offWeekendAnchor);
    }).length;
    return {
        daysOff,
        credited,
        accounted,
        unconfirmedVacationDays: vacation.filter((entry) => entry.creditMinutes === null).length,
        target,
        planned,
        difference: target === null ? null : accounted - target,
    };
}
