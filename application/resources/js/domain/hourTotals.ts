import type { Assignment, Employee, Shift, TargetCalendarSettings } from "./types";
import { monthlyTargetMinutes } from "./targets";
import { shiftMinutes } from "./constraints";

export interface HourTotals {
    target: number | null;
    planned: number;
    credited: number;
    unconfirmedVacationDays: number;
    accounted: number;
    difference: number | null;
}
export function employeeHourTotals(
    employee: Employee,
    month: string,
    shifts: Shift[],
    assignments: Assignment[],
    settings?: TargetCalendarSettings,
): HourTotals {
    const target = monthlyTargetMinutes(employee.weeklyTargetMinutes, month, settings);
    const planned = assignments
        .filter(
            (item) =>
                item.employeeId === employee.id &&
                item.date.startsWith(`${month}-`),
        )
        .reduce((total, item) => {
            const shift = shifts.find((shift) => shift.id === item.shiftId);
            if (!shift) throw new Error("Unknown shift in hour totals");
            return total + shiftMinutes(shift);
        }, 0);
    const vacation = employee.absences.filter((entry) =>
        entry.kind === "vacation" && entry.date.startsWith(`${month}-`),
    );
    const credited = vacation.reduce((sum, entry) => sum + (entry.creditMinutes ?? 0), 0);
    const accounted = planned + credited;
    return {
        credited,
        accounted,
        unconfirmedVacationDays: vacation.filter((entry) => entry.creditMinutes === null).length,
        target,
        planned,
        difference: target === null ? null : accounted - target,
    };
}
