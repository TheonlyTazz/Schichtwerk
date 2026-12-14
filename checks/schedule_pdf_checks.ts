import { createEmptyPlanner } from "../application/resources/js/domain/state";
import { buildSchedulePdf } from "../application/resources/js/domain/schedulePdf";
import type { PlannerState } from "../application/resources/js/domain/types";

const state: PlannerState = createEmptyPlanner();
state.month = "2026-12";
state.employees = [{id: "synthetic", name: "Prüfperson ÄÖÜ", roleIds: [state.roles[0].id], active: true, weeklyTargetMinutes: 2310, constraints: {maxConsecutiveDays: null, maxDaysPerWeek: null, maxMinutesPerWeek: null, allowedWeekdays: [1,2,3,4,5,6,7]}, unavailableDates: ["2026-12-24"], offWeekendAnchor: "2026-12-05", absences: [{date:"2026-12-21",kind:"vacation",creditMinutes:375},{date:"2026-12-22",kind:"dayOff",creditMinutes:null},{date:"2026-12-23",kind:"vacation",creditMinutes:null}]}];
state.shifts = [
    {id: "am", code: "AM", name: "Operativer Dienst", start: "08:00", end: "10:00", breakMinutes: 0, allRoles: true, roleIds: [], planRow: "Operativ", companionShiftIds: ["admin"]},
    {id: "admin", code: "AD", name: "Verwaltung", start: "10:00", end: "10:30", breakMinutes: 0, allRoles: true, roleIds: [], planRow: "Verwaltung", companionShiftIds: ["am"]},
    {id: "extra", code: "EX", name: "Zusatzdienst", start: "12:00", end: "12:30", breakMinutes: 0, allRoles: true, roleIds: [], planRow: "Operativ", companionShiftIds: []},
];
state.assignments = ["am", "admin", "extra"].map(shiftId => ({id: shiftId, employeeId: "synthetic", shiftId, date: "2026-12-31", locked: shiftId === "am"}));
const before = JSON.stringify(state);
export const sampleDocument = buildSchedulePdf(state, new Date("2026-12-14T12:00:00Z"));
if (JSON.stringify(state) !== before) throw new Error("PDF export changed the planner");
const content = JSON.stringify(sampleDocument.content);
for (const expected of ["Operativ", "Verwaltung", "170,5", "AM•", "EX", "Abw.", "DF", "WF", "U?", "6,25*", "-161,25*", "31", "Prüfperson ÄÖÜ"]) {
    if (!content.includes(expected)) throw new Error(`Missing PDF content: ${expected}`);
}
state.settings.targetCalendar = "weekdays";
state.settings.targetExcludedDates = ["2026-12-31"];
const weekdayPdf = JSON.stringify(buildSchedulePdf(state, new Date("2026-12-14T12:00:00Z")).content);
if (!weekdayPdf.includes('"169,4"') || !weekdayPdf.includes("AM•"))
    throw new Error("PDF must use weekday Soll and keep shifts on excluded dates");
state.employees = Array.from({length: 80}, (_, index) => ({...state.employees[0], id: `synthetic-${index}`, name: `Synthetische Person ${String(index).padStart(3,"0")}`}));
state.assignments = [];
export const largeDocument = buildSchedulePdf(state, new Date("2026-12-14T12:00:00Z"));
state.employees = [];
state.shifts = [];
export const emptyDocument = buildSchedulePdf(state, new Date("2026-12-14T12:00:00Z"));
console.log("Synthetic PDF checks passed: all rows/codes, locks, absences, targets, Unicode and unchanged state.");
const tableContent = (sampleDocument.content as Array<{table?: {widths: unknown[]; body: {text?: string}[][]}}>).find(entry => entry.table)!;
const widths = tableContent.table!.widths;
if (widths.length !== 37 || widths.some(width => typeof width !== "number") ||
    (widths as number[]).reduce((sum, width) => sum + width + 4.3, 0) + 0.3 > 841.89 - 48)
    throw new Error("The 31-day roster and all totals must fit the printable width");

const headings = tableContent.table!.body[0].map(cell => cell.text);
if (headings.slice(0,7).map(value => value?.split("\n")[0]).join("|") !==
    "Mitarbeitende / Bereich|Soll|Plan|Dienstfrei|Urlaub|Δ|01")
    throw new Error("Soll, Plan, and Dienstfrei must directly follow the employee, before any calendar day");
if (!content.includes("Offene Urlaubsgutschriften") || !content.includes("Prüfperson ÄÖÜ: 23.12.2026") ||
    content.includes("23.12.2026, 21.12.2026") || content.includes("Employee weekly/consecutive constraints") ||
    !content.includes("keine erfasste Ist-Arbeitszeit") || !content.includes("vorhandene Dienste aus Nachbarmonaten")
    || content.includes("nur innerhalb des sichtbaren Monats geprüft"))
    throw new Error("Print the exact open dates and a single localized review note");
