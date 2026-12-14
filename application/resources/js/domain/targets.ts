import type { TargetCalendarSettings } from "./types";

/** Prorate the weekly contract target, rounded to whole minutes. */
export function monthlyTargetMinutes(
    weeklyMinutes: number | null,
    month: string,
    settings?: TargetCalendarSettings,
): number | null {
    if (weeklyMinutes === null) return null;
    if (!Number.isSafeInteger(weeklyMinutes) || weeklyMinutes < 0)
        throw new Error("Invalid weekly target");
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month) || Number(month.slice(0, 4)) < 1)
        throw new Error("Invalid target month");
    const end = new Date(`${month}-01T00:00:00Z`);
    end.setUTCMonth(end.getUTCMonth() + 1, 0);
    const days = end.getUTCDate();
    const useWeekdays = settings?.targetCalendar === "weekdays";
    let counted = days;
    if (useWeekdays) {
        const excluded = new Set(settings.targetExcludedDates);
        const firstWeekday = new Date(`${month}-01T00:00:00Z`).getUTCDay();
        counted = 0;
        for (let day = 1; day <= days; day++) {
            const weekday = (firstWeekday + day - 1) % 7;
            const date = `${month}-${String(day).padStart(2, "0")}`;
            if (weekday !== 0 && weekday !== 6 && !excluded.has(date)) counted++;
        }
    }
    const scaled = weeklyMinutes * counted;
    if (!Number.isSafeInteger(weeklyMinutes * 31))
        throw new Error("Weekly target exceeds calculation capacity");
    return Math.round(scaled / (useWeekdays ? 5 : 7));
}
