import type { PlannerState } from "./types";
import { daysInMonth, isoWeek } from "./constraints";
export interface WeeklyGoalResult {
    employeeId: string;
    week: string;
    target: number;
    actual: number;
}
export function weeklyWorkdayGoals(state: PlannerState): WeeklyGoalResult[] {
    const preferred = state.settings.preferredDaysPerWeek;
    if (preferred === null) return [];
    const weeks = new Map<string, string[]>();
    for (const date of daysInMonth(state.month)) {
        const key = isoWeek(date);
        const dates = weeks.get(key) ?? [];
        dates.push(date);
        weeks.set(key, dates);
    }
    return state.employees
        .filter((person) => person.active)
        .flatMap((person) =>
            [...weeks].map(([week, dates]) => ({
                employeeId: person.id,
                week,
                target: (preferred * dates.length) / 7,
                actual: new Set(
                    state.assignments
                        .filter(
                            (item) =>
                                item.employeeId === person.id &&
                                dates.includes(item.date),
                        )
                        .map((item) => item.date),
                ).size,
            })),
        );
}
