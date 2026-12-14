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

export interface Employee {
    id: string;
    name: string;
    roleIds: string[];
    active: boolean;
    weeklyTargetMinutes: number | null;
    constraints: EmployeeConstraints;
    unavailableDates: string[];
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

export interface PlannerSettings {
    preferredDaysPerWeek: number | null;
    maxConsecutiveDays: number;
    minRestMinutes: number;
    maxMinutesPerDay: number;
    objective: "demand" | "targets";
}

export interface PlannerState {
    schemaVersion: 7;
    month: string;
    roles: Role[];
    employees: Employee[];
    shifts: Shift[];
    rules: CoverageRule[];
    assignments: Assignment[];
    leaveRequests: LeaveRequest[];
    settings: PlannerSettings;
}

export interface LeaveRequest {
    id: string;
    employeeId: string;
    kind: "vacation" | "day_off";
    startDate: string;
    endDate: string;
    status: "pending" | "approved" | "rejected";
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
