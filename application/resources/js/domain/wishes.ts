import type { PlannerState, ShiftWish } from "./types";

export const wishKey = (wish: Pick<ShiftWish, "employeeId" | "date">): string =>
    JSON.stringify([wish.employeeId, wish.date]);

/** Report against the visible draft, not against an optimizer's claim of optimality. */
export function reviewWishes(state: PlannerState) {
    const starting = new Map<string, Set<string>>();
    const worked = new Set<string>();
    const shifts = new Map(state.shifts.map(shift => [shift.id, shift]));
    const people = new Map(state.employees.map(employee => [employee.id, employee.name]));
    for (const assignment of state.assignments) {
        const key = wishKey(assignment);
        const shift = shifts.get(assignment.shiftId);
        if (!shift) continue;
        worked.add(key);
        const scheduled = starting.get(key) ?? new Set<string>();
        scheduled.add(shift.id);
        starting.set(key, scheduled);
        if (shift.end < shift.start && shift.end !== "00:00") {
            const following = new Date(Date.parse(assignment.date + "T00:00:00Z") + 86_400_000);
            if (following.getUTCFullYear() <= 9999) {
                worked.add(wishKey({employeeId: assignment.employeeId, date: following.toISOString().slice(0, 10)}));
            }
        }
    }
    return state.wishes.filter(wish => wish.date.startsWith(state.month + "-")).map(wish => {
        const key = wishKey(wish);
        const planned = starting.get(key);
        return {
            ...wish,
            name: people.get(wish.employeeId) ?? "",
            description: wish.kind === "free" ? "Wunschfrei" : wish.shiftId === null
                ? "Wunschdienst · beliebige Schicht"
                : "Wunschdienst · " + (shifts.get(wish.shiftId)?.code ?? ""),
            fulfilled: wish.kind === "free" ? !worked.has(key)
                : wish.shiftId === null ? Boolean(planned?.size) : Boolean(planned?.has(wish.shiftId)),
        };
    }).sort((a,b) => a.date.localeCompare(b.date) || a.name.localeCompare(b.name) || a.employeeId.localeCompare(b.employeeId));
}
