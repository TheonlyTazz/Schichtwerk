import type { Issue, PlannerState } from "./types";

/** Keep optional solver explanations bounded and tied to the submitted draft. */
export function optimizationDiagnostics(
    input: unknown,
    state: PlannerState,
): Issue[] {
    if (!Array.isArray(input)) return [];
    return input.slice(0, 20).flatMap((value): Issue[] => {
        if (typeof value !== "object" || value === null || Array.isArray(value))
            return [];
        const { message, employeeId, ruleId, date } = value as Record<string, unknown>;
        if (typeof message !== "string" || message.trim().length === 0)
            return [];
        return [{
            severity: "error",
            message: message.trim().slice(0, 700),
            employeeId: typeof employeeId === "string" &&
                state.employees.some((employee) => employee.id === employeeId) ? employeeId : undefined,
            ruleId: typeof ruleId === "string" &&
                state.rules.some((rule) => rule.id === ruleId) ? ruleId : undefined,
            date: typeof date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(date) &&
                date.startsWith(`${state.month}-`) ? date : undefined,
        }];
    });
}
