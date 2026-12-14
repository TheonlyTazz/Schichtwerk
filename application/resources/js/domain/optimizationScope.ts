import type { Assignment, PlannerState } from "./types";

/** Preserve the look and the original lock flag of every protected day. */
export function checkOptimizationProtection(
    plan: PlannerState,
    proposed: Assignment[],
    fromDate: string | null,
): string | null {
    const monthPrefix = `${plan.month}-`;
    const beforeStart = (a: Assignment) => fromDate !== null && a.date < fromDate;
    const fixed = plan.assignments.filter(
        (a) => a.date.startsWith(monthPrefix) && (a.locked || beforeStart(a)),
    );
    const proposedById = new Map(proposed.map((a) => [a.id, a]));
    for (const original of fixed) {
        const updated = proposedById.get(original.id);
        if (!updated || updated.date !== original.date || updated.locked !== original.locked
            || updated.shiftId !== original.shiftId || updated.employeeId !== original.employeeId) {
            return original.locked
                ? "Solverantwort verändert einen gesperrten Einsatz."
                : "Solverantwort verändert einen Einsatz vor dem Stichtag.";
        }
    }
    const fixedIds = new Set(fixed.map((a) => a.id));
    if (proposed.some((a) => beforeStart(a) && !fixedIds.has(a.id)))
        return "Solverantwort fügt vor dem Stichtag einen Einsatz hinzu.";
    return null;
}
