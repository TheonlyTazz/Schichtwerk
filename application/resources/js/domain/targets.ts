import type { TargetCalendarSettings } from "./types";

/** The exact day basis used by the target calculation; no inferred holidays. */
export function targetCalendarBasis(month: string, settings?: TargetCalendarSettings) {
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month) || Number(month.slice(0, 4)) < 1)
        throw new Error("Invalid target month");
    const end = new Date(`${month}-01T00:00:00Z`);
    end.setUTCMonth(end.getUTCMonth() + 1, 0);
    const days = end.getUTCDate();
    if (settings?.targetCalendar !== "weekdays")
        return { mode: "calendarDays" as const, counted: days, divisor: 7, effectiveExclusions: [] as string[] };

    const excluded = new Set(settings.targetExcludedDates);
    const firstWeekday = new Date(`${month}-01T00:00:00Z`).getUTCDay();
    const effectiveExclusions: string[] = [];
    let counted = 0;
    for (let day = 1; day <= days; day++) {
        const weekday = (firstWeekday + day - 1) % 7;
        if (weekday === 0 || weekday === 6) continue;
        const date = `${month}-${String(day).padStart(2, "0")}`;
        if (excluded.has(date)) effectiveExclusions.push(date);
        else counted++;
    }
    return { mode: "weekdays" as const, counted, divisor: 5, effectiveExclusions };
}

/** Prorate the weekly contract target, rounded to whole minutes. */
export function monthlyTargetMinutes(
    weeklyMinutes: number | null,
    month: string,
    settings?: TargetCalendarSettings,
): number | null {
    if (weeklyMinutes === null) return null;
    if (!Number.isSafeInteger(weeklyMinutes) || weeklyMinutes < 0)
        throw new Error("Invalid weekly target");
    const basis = targetCalendarBasis(month, settings);
    if (!Number.isSafeInteger(weeklyMinutes * 31))
        throw new Error("Weekly target exceeds calculation capacity");
    return Math.round(weeklyMinutes * basis.counted / basis.divisor);
}
