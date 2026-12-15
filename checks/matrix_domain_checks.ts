import { summarizeOptimization } from "../application/resources/js/domain/optimizationPreview";
import { reviewWishes } from "../application/resources/js/domain/wishes";
import { actualDuration, actualInterval, losesActualWork, monthActualWork, parseActualDuration, plannedDaysWithoutActual, solverPlan } from "../application/resources/js/domain/actualWork";
import { checkOptimizationProtection } from "../application/resources/js/domain/optimizationScope";
import { optimizationDiagnostics } from "../application/resources/js/domain/optimizationDiagnostics";
import { assignmentAbsence, isRotationOff, withConfirmedVacationCredits } from "../application/resources/js/domain/absences";
import { employeeHourTotals, openVacationCredits } from "../application/resources/js/domain/hourTotals";
import { weeklyWorkdayGoals } from "../application/resources/js/domain/goals";
import { monthlyTargetMinutes, targetCalendarBasis } from "../application/resources/js/domain/targets";
import { createEmptyPlanner, loadPlanner } from '../application/resources/js/domain/state';
import { validatePlanner } from '../application/resources/js/domain/validation';
import { companionGroup, planningRows, allowedForEmployee, checkAssignments, effectiveConstraints, reviewAssignments, rulePeriods, shiftMinutes } from '../application/resources/js/domain/constraints';
import type { Assignment, CoverageRule, Employee, PlannerState, Shift } from '../application/resources/js/domain/types';

function assert(condition: boolean, message: string): void {
    if (!condition) throw new Error(message);
}
function rejects(action: () => void, message: string): void {
    let failed = false;
    try { action(); } catch { failed = true; }
    assert(failed, message);
}
class SyntheticStorage implements Storage {
    private entries = new Map<string, string>();
    get length(): number { return this.entries.size; }
    clear(): void { this.entries.clear(); }
    getItem(key: string): string | null { return this.entries.get(key) ?? null; }
    key(index: number): string | null { return [...this.entries.keys()][index] ?? null; }
    removeItem(key: string): void { this.entries.delete(key); }
    setItem(key: string, value: string): void { this.entries.set(key, value); }
}
const storage = new SyntheticStorage();
Object.defineProperty(globalThis, 'localStorage', { value: storage });
storage.setItem('schichtwerk.v1', '{"syntheticLegacyRoster":true}');
const empty = loadPlanner();
assert(empty.employees.length === 0 && empty.assignments.length === 0 && empty.rules.length === 0 && empty.shifts.length === 0, 'Fresh planner must be empty');
assert(storage.getItem('schichtwerk.v1') === null, 'Obsolete roster key must be removed');
storage.setItem('schichtwerk.matrix.v2', '{broken');
rejects(() => loadPlanner(), 'Malformed new data must fail explicitly');
assert(storage.getItem('schichtwerk.matrix.v2') === '{broken', 'Corrupt data must not be silently overwritten');

function fixture(): PlannerState {
    const state = createEmptyPlanner();
    state.month = '2027-02';
    state.employees = [{ id: 'employee-one', name: 'Synthetic employee', roleIds: [state.roles[0].id, state.roles[1].id], active: true,
        weeklyTargetMinutes: null, constraints: { maxConsecutiveDays: null, maxDaysPerWeek: null, maxMinutesPerWeek: null, allowedWeekdays: [1, 2, 3, 4, 5, 6, 7] }, unavailableDates: [], absences: [], offWeekendAnchor: null }];
    state.shifts = [{ id: 'morning', code: 'AM', name: 'Morning', start: '08:00', end: '10:00', planRow: 'Operativ', companionShiftIds: [], breakMinutes: 0, allRoles: false, roleIds: [state.roles[0].id] },
        { id: 'afternoon', code: 'PM', name: 'Afternoon', start: '10:00', end: '12:00', planRow: 'Operativ', companionShiftIds: [], breakMinutes: 0, allRoles: true, roleIds: [] }];
    return state;
}
function assignment(shiftId: string, date = '2027-02-01'): Assignment {
    return { id: `${shiftId}-${date}`, employeeId: 'employee-one', shiftId, date, locked: false };
}
function rule(metric: 'employees' | 'assignments', min: number, max: number): CoverageRule {
    return { id: metric, name: metric, enabled: true, scope: 'day', metric, staffingGroup: null, min, max, roleIds: [], shiftIds: [], weekdays: [1, 2, 3, 4, 5, 6, 7], dates: ['2027-02-01'] };
}
{
    const employee = fixture().employees[0];
    employee.absences = [
        { date: '2027-02-01', kind: 'vacation', creditMinutes: null },
        { date: '2027-02-02', kind: 'vacation', creditMinutes: 45 },
        { date: '2027-02-03', kind: 'vacation', creditMinutes: null },
        { date: '2027-02-04', kind: 'dayOff', creditMinutes: null },
        { date: '2027-03-01', kind: 'vacation', creditMinutes: null },
        { date: '2027-02-05', kind: 'vacation', creditMinutes: null },
    ];
    const initial = JSON.stringify(employee);
    const apply = (dates: string[], minutes: number) => withConfirmedVacationCredits(employee, '2027-02', dates, minutes);
    const zero = apply(['2027-02-01', '2027-02-03'], 0);
    assert(zero.map(x => x.creditMinutes).join(',') === '0,45,0,,,', 'Batch only updates explicitly selected open days');
    const before = employeeHourTotals(employee, '2027-02', [], []);
    const after = employeeHourTotals({ ...employee, absences: apply(['2027-02-01', '2027-02-03'], 210) }, '2027-02', [], []);
    assert(after.credited - before.credited === 420 && after.unconfirmedVacationDays === 1
        && after.planned === before.planned && after.daysOff === before.daysOff, 'Batch adds exact credits without altering shifts or days off');
    for (const dates of [[], ['2027-02-01', '2027-02-01'], ['2027-02-01', '2027-02-02'],
        ['2027-02-01', '2027-02-04'], ['2027-02-01', '2027-03-01'], ['2027-02-01', '2027-02-06']]) {
        rejects(() => apply(dates, 120), 'Invalid or no-longer-open selection must reject the entire batch');
    }
    for (const minutes of [-1, 1441, 1.5, NaN])
        rejects(() => apply(['2027-02-01'], minutes), 'Invalid minutes rejected');
    assert(JSON.stringify(employee) === initial, 'Preparing a credit edit must not mutate the source');
}
let state = fixture();
state.assignments = [assignment('morning'), assignment('afternoon')];
state.rules = [rule('employees', 1, 1), rule('assignments', 2, 2)];
assert(checkAssignments(validatePlanner(state)).every(issue => issue.severity !== 'error'), 'Two split shifts count as two assignments but one employee');
state.rules[0].roleIds = [...state.employees[0].roleIds];
assert(checkAssignments(state).every(issue => issue.severity !== 'error'), 'Multiple qualifying roles must not multiply headcount');
state.rules[0].min = 2;
state.rules[0].max = 2;
assert(checkAssignments(state).some(issue => issue.ruleId === 'employees' && issue.severity === 'error'), 'Distinct headcount minimum must be enforced');

const grouped = fixture();
const flexible = grouped.employees[0];
const kitchen = grouped.roles[0].id;
const early = grouped.shifts[0].id, late = grouped.shifts[1].id;
grouped.rules = [
    {...rule("employees", 1, 1), id: "early", max: null, staffingGroup: "kueche", roleIds: [kitchen], shiftIds: [early]},
    {...rule("employees", 1, 1), id: "late", max: null, staffingGroup: "kueche", roleIds: [kitchen], shiftIds: [late]},
];
grouped.assignments = [assignment(early), assignment(late)];
assert(checkAssignments(validatePlanner(grouped)).some(issue => issue.message.includes("1 von 2 Plätzen")), "One person cannot fill two grouped minima");
grouped.employees.push({...flexible, id: "another-person"});
grouped.assignments.push({...assignment(early), id: "distinct-early", employeeId: "another-person"});
assert(checkAssignments(validatePlanner(grouped)).every(issue => issue.severity !== "error"), "Matching can credit flexible worker to late instead");
const oldGroupShape = JSON.parse(JSON.stringify(grouped));
oldGroupShape.schemaVersion = 7; delete oldGroupShape.actualWork; delete (oldGroupShape as {wishes?: unknown}).wishes;
for (const item of oldGroupShape.employees) { delete item.absences; delete item.offWeekendAnchor; }
oldGroupShape.rules.forEach((value: Record<string, unknown>) => delete value.staffingGroup);
assert(validatePlanner(oldGroupShape).rules.every(rule => rule.staffingGroup === null), "Schema 7 rules remain independent");
grouped.rules[0].roleIds = [];
rejects(() => validatePlanner(grouped), "Grouped rules require explicit eligibility filters");
grouped.rules[0].roleIds = [kitchen];
grouped.rules[0].staffingGroup = "kueche\n";
rejects(() => validatePlanner(grouped), "Invalid group key rejected consistently");

const roster = fixture();
const sunday = "2027-02-07", monday = "2027-02-08";
const staff = roster.employees[0];
roster.employees.push(
    {...staff, id: "qualified", absences: [{ date: monday, kind: "vacation", creditMinutes: null }]},
    {...staff, id: "additional-person"},
    {...staff, id: "trainee", roleIds: [roster.roles[2].id]},
);
roster.shifts[0].allRoles = true;
roster.shifts[0].roleIds = [];
roster.rules = [
    {...rule("employees", 2, 2), id: "two", name: "Zwei Frühdienste", max: null, staffingGroup: "kitchen",
        weekdays: [7, 1], dates: [sunday, monday], roleIds: [roster.roles[0].id], shiftIds: ["morning"]},
    {...rule("employees", 1, 1), id: "one", name: "Ein Spätdienst", max: null, staffingGroup: "kitchen",
        weekdays: [7, 1], dates: [sunday, monday], roleIds: [roster.roles[0].id], shiftIds: ["afternoon"]},
    {...rule("assignments", 3, 5), id: "extra", name: "Dienstanzahl", dates: [monday]},
    {...rule("assignments", 5, 6), id: "monthly", scope: "month", dates: []},
    {...rule("employees", 20, 20), id: "disabled", enabled: false, dates: [sunday]},
    {...rule("employees", 0, 0), id: "maximum", dates: [sunday]},
];
function plan(id: string, shift: string, date: string): Assignment {
    return { ...assignment(shift, date), id: `${id}-${shift}-${date}`, employeeId: id };
}
for (const date of [sunday, monday]) roster.assignments.push(
    plan(staff.id, "morning", date), plan(staff.id, "afternoon", date),
    plan("qualified", "morning", date), plan("trainee", "morning", date),
);
roster.assignments.push(plan("additional-person", "morning", sunday));
const daily = reviewAssignments(validatePlanner(roster));
assert(JSON.stringify(daily.dailyCoverage.map(({date, unit, required, covered}) => [date, unit, required, covered])) ===
    JSON.stringify([[sunday, "group", 3, 3], [monday, "assignments", 3, 3], [monday, "group", 3, 1]]),
    "Coverage must share distinct-person group arithmetic, exclude blocked staff, and include only enabled daily minima");
assert(daily.issues.some(issue => issue.date === monday && issue.message.includes("1 von 3 Plätzen")) &&
    daily.issues.some(issue => issue.ruleId === "maximum"),
    "Overview and conflict rules must agree without losing maximum checks");

state = fixture();
state.roles[0].constraints.maxDaysPerWeek = 3;
state.roles[0].constraints.allowedWeekdays = [1, 2, 3, 4, 5];
state.roles[1].constraints.maxDaysPerWeek = 5;
state.roles[1].constraints.allowedWeekdays = [1, 2, 3, 4, 5, 6];
state.employees[0].constraints.maxDaysPerWeek = 4;
const effective = effectiveConstraints(state.employees[0], state.roles, state.settings.maxConsecutiveDays);
assert(effective.maxDaysPerWeek === 3 && effective.allowedWeekdays.length === 5, 'Roles and personal limits must intersect');
state.assignments = ['01', '02', '03', '04'].map(day => assignment('morning', `2027-02-${day}`));
assert(checkAssignments(state).some(issue => issue.severity === 'error'), 'Weekly workday cap must count distinct worked days');
state.roles[0].constraints.allowedWeekdays = [];
assert(effectiveConstraints(state.employees[0], state.roles, state.settings.maxConsecutiveDays).allowedWeekdays.length === 0, 'Empty weekdays means unavailable');

state = fixture();
state.shifts[0].breakMinutes = 120;
rejects(() => validatePlanner(state), 'Break equal to duration must fail');
state = fixture();
state.assignments = [assignment('morning'), { ...assignment('morning'), id: 'another-id' }];
rejects(() => validatePlanner(state), 'Duplicate employee/shift/date must fail');
state = fixture();
state.shifts[1].code = 'AM';
rejects(() => validatePlanner(state), 'Duplicate shift codes must fail');
state = fixture();
state.employees[0].roleIds = ['missing'];
rejects(() => validatePlanner(state), 'Unknown employee role must fail');

const night: Shift = { id: 'night', code: 'N', name: 'Night', start: '22:00', end: '06:00', planRow: 'Nacht', companionShiftIds: [], breakMinutes: 30, allRoles: true, roleIds: [] };
assert(shiftMinutes(night) === 450, 'Overnight duration must include midnight');
const employee: Employee = fixture().employees[0];
assert(allowedForEmployee(night, employee), 'Explicit all-roles shift must be eligible');
const weekly = { ...rule('assignments', 2, 2), scope: 'week' as const, dates: [] };
assert(rulePeriods(weekly, '2027-02').length === 4, 'ISO weeks must be grouped consistently');
console.log('Synthetic matrix domain checks passed: empty state, storage reset, counting, additive limits, references and intervals.');

const boundary = fixture();
boundary.shifts.push(night);
boundary.assignments = [assignment("night", "2027-01-31"), assignment("morning", "2027-02-01")];
const boundaryIssues = checkAssignments(validatePlanner(boundary));
assert(boundaryIssues.some(issue => issue.severity === "error" && issue.date === "2027-02-01"
    && issue.message.includes("2027-01-31")), "Previous month overnight duty limits rest on the first day");
boundary.assignments = [assignment("night", "2027-02-28"), assignment("morning", "2027-03-01")];
assert(checkAssignments(boundary).some(issue => issue.severity === "error" && issue.date === "2027-02-28"
    && issue.message.includes("2027-03-01")), "A following-month duty limits rest on the last day");
assert(employeeHourTotals(boundary.employees[0], boundary.month, boundary.shifts, boundary.assignments).planned === 450,
    "The next month remains outside monthly working totals");
boundary.settings.minRestMinutes = 120;
assert(!checkAssignments(boundary).some(issue => issue.severity === "error"), "An exact cross-month rest interval is accepted");
boundary.settings.minRestMinutes = 0;
boundary.shifts[0] = {...boundary.shifts[0], start: "05:59"};
assert(checkAssignments(boundary).some(issue => issue.severity === "error"), "Cross-month overlap is rejected even with zero rest");
boundary.assignments = [assignment("night", "2027-01-30"), assignment("morning", "2027-01-31")];
assert(!checkAssignments(boundary).some(issue => issue.severity === "error"), "Conflicts entirely outside the selected month do not block it");

const crossWeek = fixture();
crossWeek.month = "2026-12";
crossWeek.assignments = [
    assignment("morning", "2026-12-31"),
    assignment("morning", "2027-01-01"),
    assignment("afternoon", "2027-01-01"),
];
crossWeek.employees[0].constraints.maxDaysPerWeek = 2;
crossWeek.employees[0].constraints.maxMinutesPerWeek = 360;
assert(!checkAssignments(validatePlanner(crossWeek)).some(issue => issue.severity === "error"),
    "Two shifts on a neighboring date count for minutes, but only one worked day");
crossWeek.employees[0].constraints.maxMinutesPerWeek = 359;
crossWeek.employees[0].constraints.maxDaysPerWeek = 1;
const capped = checkAssignments(crossWeek);
assert(capped.some(issue => issue.date === "2026-12-31" && issue.message.includes("2026-W53")
        && issue.message.includes("360 / 359, davon 240"))
    && capped.some(issue => issue.date === "2026-12-31" && issue.message.includes("2 / 1, davon 1")),
    "The ISO week carries each day and net minutes across the year boundary");
assert(employeeHourTotals(crossWeek.employees[0], crossWeek.month, crossWeek.shifts, crossWeek.assignments).planned === 120,
    "Cross-month caps do not add hours to the selected month");
crossWeek.assignments.shift();
assert(!checkAssignments(crossWeek).some(issue => issue.severity === "error"),
    "A next-month-only violation does not block the current planner");

const crossRun = fixture();
crossRun.settings.maxConsecutiveDays = 3;
crossRun.assignments = ["2027-02-27", "2027-02-28", "2027-03-01", "2027-03-02"]
    .map(date => assignment("morning", date));
assert(checkAssignments(crossRun).some(issue => issue.date === "2027-02-28"
    && issue.message.includes("2027-02-27 bis 2027-03-02") && issue.message.includes("4 / 3, davon 2")),
    "A continuation next month is reported on the visible end of the run");
crossRun.assignments.splice(2, 1);
assert(!checkAssignments(crossRun).some(issue => issue.severity === "error"),
    "A gap in recorded work days breaks the run");

const globalState = fixture();
globalState.employees[0].constraints.maxConsecutiveDays = 20;
globalState.assignments = Array.from({length: 12}, (_, i) => assignment('morning', `2027-02-${String(i+1).padStart(2,'0')}`));
assert(checkAssignments(globalState).some(issue => issue.severity === 'error'), 'Global eleven-day cap cannot be relaxed');
globalState.assignments.pop();
assert(!checkAssignments(globalState).some(issue => issue.severity === 'error'), 'Eleven consecutive days allowed');
const previous = JSON.parse(JSON.stringify(globalState)) as {schemaVersion: number; actualWork?: unknown; settings: Record<string, unknown>; employees: Record<string, unknown>[]; shifts: Record<string, unknown>[]};
previous.schemaVersion = 2; delete previous.actualWork; delete (previous as {wishes?: unknown}).wishes;
for (const item of previous.employees) { delete item.absences; delete item.offWeekendAnchor; }
previous.employees.forEach(employee => {employee.targetMinutes = employee.weeklyTargetMinutes; delete employee.weeklyTargetMinutes;});
previous.shifts.forEach(shift => {delete shift.planRow; delete shift.companionShiftIds;});
delete previous.settings.maxConsecutiveDays;
delete previous.settings.preferredDaysPerWeek;
delete previous.settings.targetCalendar;
delete previous.settings.targetExcludedDates;
const upgraded = validatePlanner(previous);
assert(upgraded.schemaVersion === 12 && upgraded.settings.maxConsecutiveDays === 11 && upgraded.assignments.length === 11, 'Schema upgrade preserves data and adds global cap');

const combined = fixture();
combined.shifts[0].companionShiftIds = ['afternoon'];
combined.shifts[1].companionShiftIds = ['morning'];
combined.shifts[1].planRow = 'Verwaltung';
combined.assignments = [assignment('morning')];
assert(checkAssignments(combined).some(issue => issue.severity === 'error'), 'Missing companion must be reported');
combined.assignments.push(assignment('afternoon'));
assert(!checkAssignments(validatePlanner(combined)).some(issue => issue.severity === 'error'), 'Complete same-person group valid');
assert(companionGroup('morning', combined.shifts).length === 2, 'Group traversal handles reciprocal links');
assert(planningRows(combined.employees[0], combined.shifts, combined.assignments).length === 2, 'Person has two distinct planning rows');
combined.shifts.push({...combined.shifts[1], id: 'third', code: 'THIRD', planRow: 'Weiterer Bereich', companionShiftIds: []});
assert(planningRows(combined.employees[0], combined.shifts, combined.assignments).length === 3, 'Planning rows are not limited to two');
combined.shifts[1].companionShiftIds = [];
rejects(() => validatePlanner(combined), 'Asymmetric companions rejected');

assert(monthlyTargetMinutes(2310, '2027-02') === 9240, '28-day month');
assert(monthlyTargetMinutes(2310, '2028-02') === 9570, 'Leap February');
assert(monthlyTargetMinutes(2310, '2027-04') === 9900, '30-day month');
assert(monthlyTargetMinutes(2310, '2026-12') === 10230, '31-day month');
assert(monthlyTargetMinutes(null, '2026-12') === null, 'No target remains absent');
assert(monthlyTargetMinutes(0, '2026-12') === 0, 'Zero target remains zero');
rejects(() => monthlyTargetMinutes(10, '2026-13'), 'Bad month rejected');
const legacyWeekly = JSON.parse(JSON.stringify(fixture())) as {schemaVersion: number; actualWork?: unknown; settings: Record<string, unknown>; employees: Record<string, unknown>[]};
legacyWeekly.schemaVersion = 4; delete legacyWeekly.actualWork; delete (legacyWeekly as {wishes?: unknown}).wishes;
for (const item of legacyWeekly.employees) { delete item.absences; delete item.offWeekendAnchor; }
delete legacyWeekly.settings.preferredDaysPerWeek;
delete legacyWeekly.settings.targetCalendar;
delete legacyWeekly.settings.targetExcludedDates;
legacyWeekly.employees[0].targetMinutes = 2310;
delete legacyWeekly.employees[0].weeklyTargetMinutes;
assert(validatePlanner(legacyWeekly).employees[0].weeklyTargetMinutes === 2310, 'User confirmed numeric values must survive upgrade unchanged');

const permissions = fixture();
const managementOnly = {...permissions.shifts[0], allRoles: false, roleIds: [permissions.roles[2].id]};
assert(!allowedForEmployee(managementOnly, permissions.employees[0]), 'Unapproved role cannot work administration');
permissions.employees[0].roleIds.push(permissions.roles[2].id);
assert(allowedForEmployee(managementOnly, permissions.employees[0]), 'One matching role is sufficient for a multi-role employee');

const totalsState=fixture();totalsState.employees[0].weeklyTargetMinutes=600;
totalsState.assignments=[assignment('morning'),assignment('afternoon'),assignment('morning','2027-03-01')];
const totals=employeeHourTotals(totalsState.employees[0],totalsState.month,totalsState.shifts,totalsState.assignments);
assert(totals.planned===240 && totals.target===2400 && totals.difference===-2160,'Person totals combine rows and exclude other months');
totalsState.settings.preferredDaysPerWeek=5;
const workdays=weeklyWorkdayGoals(totalsState);
assert(workdays.length===4 && workdays[0].actual===1 && workdays[0].target===5,'Two shifts count as one workday');

const calendarFixture = fixture();
const schema6 = JSON.parse(JSON.stringify(calendarFixture));
schema6.schemaVersion = 6; delete schema6.actualWork; delete (schema6 as {wishes?: unknown}).wishes;
for (const item of schema6.employees) { delete item.absences; delete item.offWeekendAnchor; }
delete schema6.settings.targetCalendar;
delete schema6.settings.targetExcludedDates;
const migrated = validatePlanner(schema6);
assert(migrated.schemaVersion === 12 && migrated.settings.targetCalendar === "calendarDays" && migrated.settings.targetExcludedDates.length === 0, "Previous planner keeps its calendar-day policy");
calendarFixture.settings.targetCalendar = "weekdays";
calendarFixture.settings.targetExcludedDates = ["2027-03-01", "2027-02-01", "2027-02-06"];
assert(validatePlanner(calendarFixture).settings.targetExcludedDates.join(",") === "2027-02-01,2027-02-06,2027-03-01", "Exclusions sorted and retained across months");
assert(monthlyTargetMinutes(1500, "2027-02", calendarFixture.settings) === 5700, "One excluded weekday; weekends and other months ignored");
assert(monthlyTargetMinutes(7, "2027-02", calendarFixture.settings) === 27, "Rounded half up to whole minutes");
const febBasis = targetCalendarBasis("2027-02", calendarFixture.settings);
assert(febBasis.counted === 19 && febBasis.divisor === 5 && febBasis.effectiveExclusions.length === 1,
    "Explanation reports precisely the effective excluded weekday and denominator");
const leapCalendar = targetCalendarBasis("2028-02", { ...calendarFixture.settings, targetCalendar: "calendarDays" });
assert(leapCalendar.counted === 29 && leapCalendar.divisor === 7 && leapCalendar.effectiveExclusions.length === 0,
    "Calendar mode ignores configured weekday exclusions, including in a leap month");
assert(monthlyTargetMinutes(1500, "2028-02", calendarFixture.settings) === 6300, "Leap month accounts for all extra weekdays");
calendarFixture.settings.targetExcludedDates.push("2027-02-01");
rejects(() => validatePlanner(calendarFixture), "Duplicate exclusions rejected");
calendarFixture.settings.targetExcludedDates = ["2027-02-29"];
rejects(() => validatePlanner(calendarFixture), "Impossible excluded date rejected");

const diagnosticFixture = fixture();
const optimizerMessages = optimizationDiagnostics([
    {message: "  Eine Person fehlt  ", employeeId: diagnosticFixture.employees[0].id, ruleId: "unknown", date: "2027-02-01"},
    {message: "Wrong month", date: "2027-03-01"},
    {message: "Impossible date", date: "2027-02-29"},
    {message: "Month-wide conflict"},
    {message: 42}, null, {message: "  "},
], diagnosticFixture);
assert(optimizerMessages.length === 4, "Unusable solver diagnostics ignored");
assert(optimizerMessages[0].message === "Eine Person fehlt" && optimizerMessages[0].employeeId === diagnosticFixture.employees[0].id && optimizerMessages[0].ruleId === undefined, "Diagnostic metadata validated");
assert(optimizerMessages[0].date === "2027-02-01"
    && optimizerMessages.slice(1).every(issue => issue.date === undefined),
    "Only real calendar dates in the current month can be navigation targets");
assert(optimizationDiagnostics(Array(100).fill({message: "Repeated"}), diagnosticFixture).length === 20, "Solver diagnostics bounded");

const person = totalsState.employees[0];
person.absences = [
    {date: "2027-02-02", kind: "vacation", creditMinutes: 375},
    {date: "2027-02-03", kind: "vacation", creditMinutes: null},
    {date: "2027-02-04", kind: "vacation", creditMinutes: 0},
    {date: "2027-02-05", kind: "dayOff", creditMinutes: null},
    {date: "2027-03-01", kind: "vacation", creditMinutes: 720},
];
const t = employeeHourTotals(person, totalsState.month, totalsState.shifts, totalsState.assignments);
assert(t.planned === 240 && t.credited === 375 && t.accounted === 615 && t.difference === -1785 && t.unconfirmedVacationDays === 1,
    "Count only confirmed in-month vacation credit; distinguish unknown and confirmed zero");
const overnight = {...totalsState.shifts[0], start: "23:00", end: "00:01"};
assert(assignmentAbsence(person, "2027-02-28", overnight)?.includes("2027-03-01"), "Block an overnight shift into next month");
assert(!assignmentAbsence(person, "2027-02-28", {...overnight, end:"00:00"}), "Ending at midnight does not touch the next day");
const old = JSON.parse(JSON.stringify(totalsState));
old.schemaVersion = 8; delete old.actualWork; delete (old as {wishes?: unknown}).wishes; delete old.employees[0].absences; delete old.employees[0].offWeekendAnchor;
old.employees[0].unavailableDates = ["2027-02-07"];
const upgradedAbsences = validatePlanner(old).employees[0];
assert(upgradedAbsences.unavailableDates[0] === "2027-02-07" && upgradedAbsences.absences.length === 0,
    "Never guess whether existing absences are days off or vacation");
for (const bad of [
    [{date:"2027-02-01",kind:"dayOff",creditMinutes:0}],
    [{date:"2027-02-01",kind:"vacation",creditMinutes:1441}],
    [{date:"2027-02-29",kind:"vacation",creditMinutes:0}],
    [person.absences[0],person.absences[0]],
]) {
    let rejected = false;
    try { validatePlanner({...totalsState, employees: [{...person, absences: bad}]}); } catch { rejected = true; }
    assert(rejected, "Reject duplicate, invalid or misleading absence data");
}
console.log("Synthetic absence checks passed.");

const rotation = fixture();
const rotating = rotation.employees[0];
rotating.offWeekendAnchor = "2026-12-26";
assert(isRotationOff("2026-12-12", rotating.offWeekendAnchor), "A past date may share the same weekend rotation");
assert(isRotationOff("2027-01-09", rotating.offWeekendAnchor) && isRotationOff("2027-01-10", rotating.offWeekendAnchor),
    "Alternate weekends stay paired across years");
assert(!isRotationOff("2027-01-02", rotating.offWeekendAnchor), "The alternate weekend remains eligible");
assert(isRotationOff("2027-03-28","2027-03-27"), "Transition to summer time does not shift the civil-date phase");
assert(assignmentAbsence(rotating, "2027-01-08", {...overnight})?.includes("2027-01-09"), "Friday night spill into free Saturday is blocked");
rotating.absences = [{date:"2027-02-06",kind:"vacation",creditMinutes:0},{date:"2027-02-07",kind:"dayOff",creditMinutes:null},
    {date:"2027-02-08",kind:"dayOff",creditMinutes:null}];
assert(employeeHourTotals(rotating,"2027-02",rotation.shifts,[]).daysOff === 4,
    "Vacation overrides scheduled days off, explicit days off count once, unassigned days do not count");
const prevAbsences = JSON.parse(JSON.stringify(rotation));
prevAbsences.schemaVersion = 9; delete prevAbsences.actualWork; delete (prevAbsences as {wishes?: unknown}).wishes; delete prevAbsences.employees[0].offWeekendAnchor;
assert(validatePlanner(prevAbsences).employees[0].offWeekendAnchor === null && validatePlanner(prevAbsences).employees[0].absences.length === 3,
    "Absence drafts upgrade without inventing a weekend phase");
let weekdayRejected = false;
try { validatePlanner({...rotation, employees: [{...rotating, offWeekendAnchor:"2027-01-03"}]}); } catch { weekdayRejected = true; }
assert(weekdayRejected, "The anchor requires a Saturday");

const pending = openVacationCredits([{...person, active:false}], "2027-02");
assert(pending.length === 1 && pending[0].dates.join(",") === "2027-02-03",
    "Open review includes inactive staff, and excludes zero credits, explicit days off, and other months");
assert(openVacationCredits([person], "2027-04").length === 0, "Opening another month does not leak pending dates");

const protectedDay: Assignment = { id: "keep", employeeId: "a", shiftId: "x", date: "2027-02-01", locked: false };
const lockedDay: Assignment = { ...protectedDay, id: "lock", date: "2027-02-12", locked: true };
const otherMonth: Assignment = { ...lockedDay, id: "outside", date: "2027-03-01" };
const scopedPlan = { ...createEmptyPlanner(), month: "2027-02", assignments: [protectedDay, lockedDay, otherMonth] };
const scopeDate = "2027-02-10";
assert(checkOptimizationProtection(scopedPlan, [protectedDay, lockedDay], scopeDate) === null, "Fixed prefix and locks are preserved");
assert(checkOptimizationProtection(scopedPlan, [lockedDay], scopeDate)?.includes("vor dem Stichtag") === true, "Omitted protected assignment is rejected");
assert(checkOptimizationProtection(scopedPlan, [{ ...protectedDay, locked: true }, lockedDay], scopeDate) !== null, "Earlier unlocked assignment must remain unlocked");
assert(checkOptimizationProtection(scopedPlan, [protectedDay, { ...lockedDay, date: scopeDate }], scopeDate)?.includes("gesperrten") === true, "In-range locks are still protected");
assert(checkOptimizationProtection(scopedPlan, [protectedDay, lockedDay, { ...protectedDay, id: "added" }], scopeDate)?.includes("hinzu") === true, "New assignments in earlier empty cells are rejected");
assert(checkOptimizationProtection(scopedPlan, [lockedDay], null) === null, "Whole-month solve can replace ordinary assignments");

const actual = fixture();
actual.assignments = [{...assignment("morning"), locked: true}];
actual.employees[0].weeklyTargetMinutes = 600;
actual.employees[0].offWeekendAnchor = "2027-02-06";
actual.employees[0].absences = [{date: "2027-02-08", kind: "vacation", creditMinutes: 375}];
const beforeActuals = structuredClone(actual);
const {actualWork: _, wishes: _wishes, ...legacy} = actual;
void _;
const upgrade = validatePlanner({...legacy, schemaVersion: 10});
assert(upgrade.schemaVersion === 12 && upgrade.actualWork.length === 0 &&
    upgrade.assignments[0].locked && upgrade.employees[0].offWeekendAnchor === "2027-02-06",
    "Schema 10 upgrade never seeds actual time from locked plans or absences and preserves weekend pattern");
actual.actualWork = [
    {employeeId: "employee-one", date: "2027-02-02", minutes: 0},
    {employeeId: "employee-one", date: "2027-03-01", minutes: 120},
    {employeeId: "employee-one", date: "2027-02-01", minutes: 449},
];
const recorded = validatePlanner(JSON.parse(JSON.stringify(actual)));
const feb = monthActualWork(recorded.actualWork, "employee-one", "2027-02");
assert(feb.length === 2 && feb[0].minutes === 449 && feb[1].minutes === 0, "Record zero separately and scope actuals to the chosen month");
assert(JSON.stringify(solverPlan(actual)) === JSON.stringify(solverPlan(beforeActuals)),
    "Solver API remains schema 10 and never receives actuals or treats them as a planning input");
assert(JSON.stringify(checkAssignments(beforeActuals)) === JSON.stringify(checkAssignments(actual)),
    "Plan validator does not change when an actual entry is recorded");
assert(employeeHourTotals(actual.employees[0], actual.month, actual.shifts, actual.assignments).planned === 120,
    "Recorded hours must not change planned hours");
assert(!losesActualWork(recorded.actualWork, [...recorded.actualWork].reverse()) &&
    losesActualWork(recorded.actualWork, recorded.actualWork.slice(1)) &&
    losesActualWork(recorded.actualWork, recorded.actualWork.map((x, i) => i ? x : {...x, minutes: 2})),
    "Import guard warns of removed or replaced entries, including a stored zero");
storage.setItem("schichtwerk.matrix.v2", JSON.stringify(recorded));
assert(JSON.stringify(loadPlanner().actualWork) === JSON.stringify(recorded.actualWork), "Actuals survive browser storage and migration");
for (const replacement of [
    {...feb[0], date: "2027-02-29"}, {...feb[0], employeeId: "unregistered"},
    {...feb[0], minutes: 1441}, {...feb[0], minutes: -1}, {...feb[0], minutes: 1.5},
    {...feb[0], minutes: null}, {...feb[0], note: "Unexpected field"},
]) rejects(() => validatePlanner({...actual, actualWork: [replacement]}), "Invalid actual record must fail validation");
rejects(() => validatePlanner({...actual, actualWork: [feb[0], {...feb[0], minutes: 0}]}), "Reject duplicate person-date");
assert(parseActualDuration("07:29") === 449 && parseActualDuration("0:00") === 0 &&
    parseActualDuration("24:00") === 1440 && actualDuration(1561) === "26:01", "Duration round-trip, zero and total beyond one day");
for (const duration of ["", "8", "7.5", "07:5", "07:299", "7:60", "24:01", "-1:23", "99:59", "1:30 a"])
    assert(parseActualDuration(duration) === null, `Invalid duration: ${duration}`);
console.log("Synthetic actual work migration, isolation, validation, and export protection checks passed.");

const reviewAssignmentsFixture = [
    assignment("morning", "2027-02-28"), assignment("morning", "2027-02-02"),
    assignment("afternoon", "2027-02-02"), assignment("morning", "2027-02-03"),
    assignment("morning", "2027-01-31"),
    {...assignment("morning", "2027-02-04"), employeeId: "another-person"},
];
const reviewActuals = [
    {employeeId: "employee-one", date: "2027-02-28", minutes: 0},
    {employeeId: "another-person", date: "2027-02-02", minutes: 60},
    {employeeId: "employee-one", date: "2027-02-05", minutes: 180},
];
assert(plannedDaysWithoutActual(reviewAssignmentsFixture, reviewActuals, "employee-one", "2027-02")
    .join(",") === "2027-02-02,2027-02-03", "Review counts distinct planned days; zero and other months stay separate");
assert(plannedDaysWithoutActual(reviewAssignmentsFixture, [...reviewActuals,
    {employeeId: "employee-one", date: "2027-02-02", minutes: 0}],
    "employee-one", "2027-02").join(",") === "2027-02-03", "An explicit zero resolves a review candidate");

{
    const base = fixture();
    const day = "2027-02-01";
    const person = base.employees[0].id;
    base.shifts.push({ ...base.shifts[0], id: "overnight", code: "N", start: "23:00", end: "02:00" });
    base.assignments = [{ ...assignment("overnight", "2027-01-31"), locked: true }];
    base.actualWork = [{date: day, employeeId: person, minutes: 0}];
    const {wishes: _migration, ...v11} = base;
    const migratedWishes = validatePlanner({...v11, schemaVersion: 11});
    assert(migratedWishes.wishes.length === 0 && migratedWishes.actualWork.length === 1,
        "Schema 11 migration preserves explicit actuals");
    base.wishes = [
        {employeeId: person, date: day, kind: "free", shiftId: null},
        {employeeId: person, date: "2027-02-02", kind: "work", shiftId: "morning"},
        {employeeId: person, date: "2027-03-01", kind: "work", shiftId: null},
    ];
    const valid = validatePlanner(base);
    assert(reviewWishes(valid).every(wish => !wish.fulfilled) && reviewWishes(valid).length === 2,
        "Overnight work conflicts with free wishes; requested shift is not inferred");
    valid.assignments[0].shiftId = "morning";
    valid.assignments.push(assignment("morning", "2027-02-02"));
    assert(reviewWishes(valid).every(wish => wish.fulfilled),
        "Free day and exact match derived from dated assignments, not actuals");
    const payload = solverPlan(valid);
    assert(payload.schemaVersion === 12 && "wishes" in payload && payload.wishes?.length === 2 &&
        !("actualWork" in payload), "Send only visible wishes and never actuals");
    assert(solverPlan({...valid, month: "2027-04"}).schemaVersion === 10,
        "Months without wishes keep the legacy transport");
    for (const bad of [
        {...valid.wishes[0], shiftId: "morning"},
        {...valid.wishes[0], date: "2027-02-30"},
        {...valid.wishes[0], employeeId: "unknown"},
        {...valid.wishes[0], kind: "work", shiftId: "unknown"},
    ]) rejects(() => validatePlanner({...valid, wishes: [bad]}), "Reject invalid wish");
    rejects(() => validatePlanner({...valid, wishes: [valid.wishes[0], valid.wishes[0]]}), "Reject duplicate person-day");
    console.log("Wish migration, validation, overnight review and solver privacy passed.");
}

{
    const before = fixture();
    before.assignments = [assignment("morning"), assignment("afternoon", "2027-01-31"),
        assignment("morning", "2027-02-02")];
    before.assignments[2].locked = true;
    const after = structuredClone(before);
    after.assignments[0] = {...after.assignments[0], id: "replacement-id"};
    after.assignments[1] = {...after.assignments[1], shiftId: "morning"};
    assert(summarizeOptimization(before, after).dates.length === 0, "Diff ignores other months and returned assignment UUIDs");
    after.assignments[0].shiftId = "afternoon";
    after.shifts[1].breakMinutes = 15;
    before.shifts[1].breakMinutes = 15;
    const change = summarizeOptimization(before, after);
    assert(change.added === 1 && change.removed === 1 && change.minuteDelta === -15,
        "An exchanged assignment appears as one removed and one added with exact net duration");
    assert(change.dates[0].date === "2027-02-01" && change.dates[0].entries.map(x => x.kind).join() === "removed,added",
        "Fixed entries omitted and chronological grouped preview is stable");
}

{
    const good = actualInterval("05:45","14:15","60",false);
    assert(good.kind === "ok" && good.gross === 510 && good.pause === 60 && good.net === 450,
        "Clock calculation subtracts explicit whole minutes");
    const overnight = actualInterval("23:00","03:15","45",true);
    assert(overnight.kind === "ok" && overnight.net === 210, "Explicit following day gives exact overnight duration");
    assert(actualInterval("23:00","03:15","45",false).kind === "invalidSpan", "Never infer an overnight shift");
    assert(actualInterval("08:00","08:30","31",false).kind === "breakTooLong", "Reject break longer than interval");
    assert(actualInterval("08:00","09:00","",false).kind === "incomplete", "No implied break from a blank");
    assert(actualInterval("08:00","09:00","0",false).kind === "ok", "Accept explicit zero break");
    const fullBreak = actualInterval("08:00","08:30","30",false);
    assert(fullBreak.kind === "ok" && fullBreak.net === 0, "Zero result remains explicit and legal as a data value");
    const fullDay = actualInterval("08:00","08:00","0",true);
    assert(fullDay.kind === "ok" && fullDay.net === 1440, "24:00 only when next day was explicitly chosen");
    assert(actualInterval("08:00","08:00","0",false).kind === "invalidSpan", "Equal same-day endpoints not a shift");
    assert(actualInterval("08:00","08:01","0",true).kind === "invalidSpan", "Reject more than 24 hours");
    assert(actualInterval("08:00","24:00","0",false).kind === "invalidTime", "24:00 is duration only, not a time of day");
    for (const invalid of ["-1","+1","1.5","1e1","1441","Infinity"]) {
        assert(actualInterval("08:00","09:00",invalid,false).kind === "invalidBreak", "Reject invalid breaks");
    }
}
