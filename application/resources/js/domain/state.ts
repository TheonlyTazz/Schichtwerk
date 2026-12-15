import type { PlannerState } from "./types";
import { validatePlanner } from "./validation";

const key = "schichtwerk.matrix.v2";
const obsolete = "schichtwerk.v1";
const berlinMonth = (): string =>
    new Intl.DateTimeFormat("en-CA", {
        timeZone: "Europe/Berlin",
        year: "numeric",
        month: "2-digit",
    }).format(new Date());
export function createEmptyPlanner(): PlannerState {
    return {
        schemaVersion: 11,
        month: berlinMonth(),
        roles: [
            "Betriebsleiter",
            "stellvertretende Betriebsleiter",
            "Koch-1",
            "Koch-2",
            "Beikoch",
        ].map((name, i) => ({
            id: `role-${i + 1}`,
            name,
            constraints: {
                maxConsecutiveDays: null,
                maxDaysPerWeek: null,
                maxMinutesPerWeek: null,
                allowedWeekdays: [1, 2, 3, 4, 5, 6, 7],
            },
        })),
        employees: [],
        shifts: [],
        rules: [],
        assignments: [],
        actualWork: [],
        settings: {
            preferredDaysPerWeek: null,
            targetCalendar: "calendarDays",
            targetExcludedDates: [],
            maxConsecutiveDays: 11,
            minRestMinutes: 660,
            maxMinutesPerDay: 600,
            objective: "demand",
        },
    };
}
export function savePlanner(state: PlannerState): void {
    const valid = validatePlanner(state);
    localStorage.setItem(key, JSON.stringify(valid));
}
export function readStoredPlanner(): string | null {
    return localStorage.getItem(key);
}
export function loadPlanner(): PlannerState {
    const raw = readStoredPlanner();
    if (raw === null) {
        const fresh = createEmptyPlanner();
        savePlanner(fresh);
        localStorage.removeItem(obsolete);
        return fresh;
    }
    let parsed: unknown;
    try {
        parsed = JSON.parse(raw) as unknown;
    } catch {
        throw new Error("Die gespeicherten Browserdaten sind kein gültiges JSON.");
    }
    const valid = validatePlanner(parsed);
    savePlanner(valid); // Persist the validated schema upgrade without changing user data.
    localStorage.removeItem(obsolete);
    return valid;
}
