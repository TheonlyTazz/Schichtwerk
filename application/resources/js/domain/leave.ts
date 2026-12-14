import type { Employee, LeaveRequest } from "./types";

export function requestDates(startDate: string, endDate: string): string[] {
    for (const date of [startDate, endDate]) {
        const parsed = new Date(`${date}T00:00:00Z`);
        if (
            !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
            Number.isNaN(parsed.getTime()) ||
            parsed.toISOString().slice(0, 10) !== date ||
            parsed.getUTCFullYear() < 1
        )
            throw new Error("Ungültiger Abwesenheitstag");
    }
    const first = Date.parse(`${startDate}T00:00:00Z`),
        last = Date.parse(`${endDate}T00:00:00Z`);
    const count = (last - first) / 86400000 + 1;
    if (count < 1)
        throw new Error("Das Ende muss am oder nach dem Beginn liegen");
    if (count > 3660)
        throw new Error(
            "Eine Anfrage darf höchstens 3660 Kalendertage umfassen",
        );
    return Array.from({ length: count }, (_, i) =>
        new Date(first + i * 86400000).toISOString().slice(0, 10),
    );
}

export function effectiveUnavailableDates(
    employee: Employee,
    requests: LeaveRequest[],
): string[] {
    return [
        ...new Set([
            ...employee.unavailableDates,
            ...requests
                .filter(
                    (item) =>
                        item.employeeId === employee.id &&
                        item.status === "approved",
                )
                .flatMap((item) => requestDates(item.startDate, item.endDate)),
        ]),
    ].sort();
}
