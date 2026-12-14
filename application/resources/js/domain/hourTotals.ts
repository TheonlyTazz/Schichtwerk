import type { Assignment, Employee, Shift, TargetCalendarSettings } from "./types";
import { monthlyTargetMinutes } from "./targets";
import { shiftMinutes } from "./constraints";

export interface HourTotals {
    target: number | null;
    planned: number;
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
    return {
        target,
        planned,
        difference: target === null ? null : planned - target,
    };
}
