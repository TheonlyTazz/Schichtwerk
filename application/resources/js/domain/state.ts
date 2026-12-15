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
        schemaVersion: 12,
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
        wishes: [],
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
export function requireCurrentPlanner(expected: string | null): void {
    if (readStoredPlanner() !== expected)
        throw new Error("Der Dienstplan wurde in einem anderen Tab geändert. Bitte lade diese Seite neu, bevor du weitermachst.");
}
export function savePlanner(state: PlannerState, expected: string | null): string {
    const encoded = JSON.stringify(validatePlanner(state));
    requireCurrentPlanner(expected);
    if (encoded !== expected) localStorage.setItem(key, encoded);
    return encoded;
}
export function readStoredPlanner(): string | null {
    return localStorage.getItem(key);
}
export function loadPlannerSnapshot(): { plan: PlannerState; raw: string } {
    const raw = readStoredPlanner();
    let plan: PlannerState;
    if (raw === null) {
        plan = createEmptyPlanner();
    } else {
        let parsed: unknown;
        try {
            parsed = JSON.parse(raw) as unknown;
        } catch {
            throw new Error("Die gespeicherten Browserdaten sind kein gültiges JSON.");
        }
        plan = validatePlanner(parsed);
    }
    const normalized = savePlanner(plan, raw); // Persist migrations, not unchanged snapshots.
    localStorage.removeItem(obsolete);
    return { plan, raw: normalized };
}
export function loadPlanner(): PlannerState {
    return loadPlannerSnapshot().plan;
}
