export interface EmployeeConstraints {
    maxConsecutiveDays: number | null;
    maxDaysPerWeek: number | null;
    maxMinutesPerWeek: number | null;
    allowedWeekdays: number[];
}

export interface Role {
    id: string;
    name: string;
    constraints: EmployeeConstraints;
}

export type AbsenceKind = "dayOff" | "vacation";
export interface Absence {
    date: string;
    kind: AbsenceKind;
    creditMinutes: number | null;
}

export interface Employee {
    id: string;
    name: string;
    roleIds: string[];
    active: boolean;
    weeklyTargetMinutes: number | null;
    constraints: EmployeeConstraints;
    unavailableDates: string[];
    absences: Absence[];
    offWeekendAnchor: string | null;
}

export interface Shift {
    planRow: string;
    companionShiftIds: string[];
    id: string;
    code: string;
    name: string;
    start: string;
    end: string;
    breakMinutes: number;
    allRoles: boolean;
    roleIds: string[];
}

export interface CoverageRule {
    id: string;
    name: string;
    enabled: boolean;
    scope: "day" | "week" | "month";
    metric: "employees" | "assignments";
    min: number | null;
    max: number | null;
    roleIds: string[];
    shiftIds: string[];
    staffingGroup: string | null;
    weekdays: number[];
    dates: string[];
}

export interface Assignment {
    id: string;
    employeeId: string;
    shiftId: string;
    date: string;
    locked: boolean;
}

export interface TargetCalendarSettings {
    targetCalendar: "calendarDays" | "weekdays";
    targetExcludedDates: string[];
}

export interface PlannerSettings extends TargetCalendarSettings {
    preferredDaysPerWeek: number | null;
    maxConsecutiveDays: number;
    minRestMinutes: number;
    maxMinutesPerDay: number;
    objective: "demand" | "targets";
}

export interface ActualWork {
    employeeId: string;
    date: string;
    minutes: number;
}

export interface ShiftWish {
    employeeId: string;
    date: string;
    kind: "free" | "work";
    shiftId: string | null;
}

export interface PlannerState {
    schemaVersion: 12;
    month: string;
    roles: Role[];
    employees: Employee[];
    shifts: Shift[];
    rules: CoverageRule[];
    assignments: Assignment[];
    actualWork: ActualWork[];
    wishes: ShiftWish[];
    settings: PlannerSettings;
}

export interface Issue {
    severity: "error" | "warning";
    message: string;
    ruleId?: string;
    employeeId?: string;
    date?: string;
}

export interface RulePeriod {
    label: string;
    dates: string[];
}

export interface OptimizeResult {
    status: "optimal" | "feasible" | "infeasible" | "empty";
    message: string;
    assignments: Assignment[];
    issues: Issue[];
    workingMinutes: number;
}
