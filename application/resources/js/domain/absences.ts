import type { AbsenceKind, Employee, Shift } from "./types";

export const absenceLabel: Record<AbsenceKind, string> = {
    dayOff: "Dienstfrei",
    vacation: "Urlaub",
};

export function absenceOn(employee: Employee, date: string) {
    return employee.absences.find((entry) => entry.date === date);
}

export function assignmentAbsence(employee: Employee, date: string, shift: Shift): string | undefined {
    const current = absenceOn(employee, date);
    if (current) return `${absenceLabel[current.kind]} am ${date}`;
    if (employee.unavailableDates.includes(date)) return `Abwesenheit am ${date}`;
    if (shift.end < shift.start && shift.end !== "00:00") {
        const following = new Date(Date.parse(`${date}T00:00:00Z`) + 86_400_000);
        if (following.getUTCFullYear() > 9999) return;
        const next = following.toISOString().slice(0, 10);
        const overnight = absenceOn(employee, next);
        if (overnight) return `${absenceLabel[overnight.kind]} am ${next}`;
    }
}
