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
