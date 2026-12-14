/** Calendar-day prorating of a weekly contract target, rounded to whole minutes. */
export function monthlyTargetMinutes(
    weeklyMinutes: number | null,
    month: string,
): number | null {
    if (weeklyMinutes === null) return null;
    if (!Number.isSafeInteger(weeklyMinutes) || weeklyMinutes < 0)
        throw new Error("Invalid weekly target");
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month) || Number(month.slice(0, 4)) < 1)
        throw new Error("Invalid target month");
    const end = new Date(`${month}-01T00:00:00Z`);
    end.setUTCMonth(end.getUTCMonth() + 1, 0);
    const days = end.getUTCDate();
    const scaled = weeklyMinutes * days;
    if (!Number.isSafeInteger(scaled))
        throw new Error("Weekly target exceeds calculation capacity");
    return Math.round(scaled / 7);
}
