import { buildActualWorkPdf } from "../application/resources/js/domain/actualWorkPdf";
import type { ActualWork } from "../application/resources/js/domain/types";

const person = { id: "demo", name: "Beispielperson ÄÖÜ" };
const time = new Date("2026-12-15T00:00:00Z");
const actuals: ActualWork[] = [
    { employeeId: "demo", date: "2026-12-31", minutes: 451 },
    { employeeId: "demo", date: "2026-12-02", minutes: 0 },
    { employeeId: "demo", date: "2027-01-01", minutes: 777 },
    { employeeId: "other", date: "2026-12-03", minutes: 888 },
    { employeeId: "demo", date: "2026-12-01", minutes: 9 },
];
const before = JSON.stringify(actuals);
const result = buildActualWorkPdf("2026-12", person, actuals, time);
if (JSON.stringify(actuals) !== before) throw new Error("Export must not mutate minutes");
if (result.pageOrientation !== "portrait") throw new Error("Expected portrait print layout");
const rows = (result.content as Array<{ table?: { body: Array<{ text: string }[]> } }>).find(x => x.table)!.table!.body;
if (rows.length !== 32 || rows[1][2].text !== "0:09" || rows[2][2].text !== "0:00" ||
    rows[3][2].text !== "Nicht erfasst" || rows[31][2].text !== "7:31")
    throw new Error("Export must show all dates and separate explicit zero, unknown, and other staff");
const body = JSON.stringify(result.content);
for (const entry of ["Beispielperson ÄÖÜ", "3 von 31 Tagen erfasst", "28 offen", "7:40 Std."]) {
    if (!body.includes(entry)) throw new Error(`Missing render text: ${entry}`);
}
for (const emptyMonth of ["2026-02", "2028-02"]) {
    const count = emptyMonth === "2028-02" ? 29 : 28;
    const empty = JSON.stringify(buildActualWorkPdf(emptyMonth, person, actuals, time).content);
    if (!empty.includes(`0 von ${count} Tagen`) || !empty.includes("Noch keine Einträge") ||
        (empty.match(/"Nicht erfasst"/g) ?? []).length !== count)
        throw new Error("Empty export must preserve calendar and unknown totals");
}
const complete = Array.from({ length: 28 }, (_, i) => ({
    employeeId: "demo", date: `2026-02-${String(i + 1).padStart(2, "0")}`, minutes: 0,
}));
const zero = JSON.stringify(buildActualWorkPdf("2026-02", person, complete, time).content);
if (!zero.includes("Vollständig erfasst") || !zero.includes("0:00 Std.") || zero.includes('"Nicht erfasst"'))
    throw new Error("A fully recorded zero month is not an empty or partial month");
for (const [month, entries] of [
    ["2026-13", actuals], ["2026-12", [actuals[0], actuals[0]]],
    ["2026-02", [{ employeeId: "demo", date: "2026-02-29", minutes: 0 }]],
    ["2026-12", [{ employeeId: "demo", date: "2026-12-01", minutes: 1441 }]],
] as const) {
    let rejected = false;
    try { buildActualWorkPdf(month, person, entries, time); } catch { rejected = true; }
    if (!rejected) throw new Error("Malformed date, duplicate or unbounded duration accepted");
}
console.log("Ist-PDF: full calendar, leap year, zero vs missing, representative total, filtering, and invalid input checks passed.");
