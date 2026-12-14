import type { AbsenceKind, Employee, Shift } from "./types";

export const absenceLabel: Record<AbsenceKind, string> = {
    dayOff: "Dienstfrei",
    vacation: "Urlaub",
};

export function absenceOn(employee: Employee, date: string) {
    return employee.absences.find((entry) => entry.date === date);
}

const DAY_MS = 86_400_000;

export function isRotationOff(date: string, anchor: string | null): boolean {
    if (!anchor) return false;
    const days = (Date.parse(`${date}T00:00:00Z`) - Date.parse(`${anchor}T00:00:00Z`)) / DAY_MS;
    const phase = ((days % 14) + 14) % 14;
    return phase === 0 || phase === 1;
}

export function assignmentAbsence(employee: Employee, date: string, shift: Shift): string | undefined {
    const current = absenceOn(employee, date);
    if (current) return `${absenceLabel[current.kind]} am ${date}`;
    if (isRotationOff(date, employee.offWeekendAnchor)) return `freies Wochenende am ${date}`;
    if (employee.unavailableDates.includes(date)) return `Abwesenheit am ${date}`;
    if (shift.end < shift.start && shift.end !== "00:00") {
        const following = new Date(Date.parse(`${date}T00:00:00Z`) + DAY_MS);
        if (following.getUTCFullYear() > 9999) return;
        const next = following.toISOString().slice(0, 10);
        const overnight = absenceOn(employee, next);
        if (overnight) return `${absenceLabel[overnight.kind]} am ${next}`;
        if (isRotationOff(next, employee.offWeekendAnchor)) return `freies Wochenende am ${next}`;
    }
}
