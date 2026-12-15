import type { TableCell, TDocumentDefinitions } from "pdfmake/interfaces";
import { actualDuration, monthActualWork, validActualMinutes } from "./actualWork";
import type { ActualWork, Employee } from "./types";

/** A separate, single-person export. Do not mix planned shifts or absence credit into the ledger. */
export function buildActualWorkPdf(
    month: string,
    person: Pick<Employee, "id" | "name">,
    records: readonly ActualWork[],
    createdAt: Date,
): TDocumentDefinitions {
    const first = new Date(`${month}-01T12:00:00Z`);
    if (!/^\d{4}-\d{2}$/.test(month) || !Number.isFinite(first.getTime()) ||
        first.getUTCFullYear() < 1 || first.toISOString().slice(0, 7) !== month)
        throw new Error("Ungültiger Monat für den Ist-Stundenzettel.");
    if (!Number.isFinite(createdAt.getTime()) || !person.id || !person.name)
        throw new Error("Person oder Exportdatum fehlt.");
    const last = new Date(first);
    last.setUTCMonth(first.getUTCMonth() + 1, 0);
    const count = last.getUTCDate();
    const entries = monthActualWork(records, person.id, month);
    const byDate = new Map<string, number>();
    for (const entry of entries) {
        const day = Number(entry.date.slice(8));
        if (!/^\d{4}-\d{2}-\d{2}$/.test(entry.date) || day < 1 || day > count ||
            byDate.has(entry.date) || !validActualMinutes(entry.minutes))
            throw new Error("Ungültiger oder doppelter Ist-Eintrag im ausgewählten Monat.");
        byDate.set(entry.date, entry.minutes);
    }

    const utc = { timeZone: "UTC" } as const;
    const label = new Intl.DateTimeFormat("de-DE", { ...utc, month: "long", year: "numeric" }).format(first);
    const weekday = new Intl.DateTimeFormat("de-DE", { ...utc, weekday: "long" });
    const dateLabel = new Intl.DateTimeFormat("de-DE", { ...utc, day: "2-digit", month: "2-digit", year: "numeric" });
    const stamp = new Intl.DateTimeFormat("de-DE", {
        timeZone: "Europe/Berlin", dateStyle: "short", timeStyle: "short",
    }).format(createdAt);
    const missing = count - byDate.size;
    const total = entries.reduce((sum, entry) => sum + entry.minutes, 0);
    const header = (text: string): TableCell => ({ text, bold: true, color: "#ffffff", fillColor: "#215440" });
    const rows: TableCell[][] = [[header("Datum"), header("Wochentag"), header("Ist-Zeit (Std:Min)")]];
    for (let day = 1; day <= count; day++) {
        const current = new Date(first);
        current.setUTCDate(day);
        const minutes = byDate.get(current.toISOString().slice(0, 10));
        const fill = current.getUTCDay() % 6 === 0 ? "#eef3ef" : "#ffffff";
        rows.push([
            { text: dateLabel.format(current), fillColor: fill },
            { text: weekday.format(current), fillColor: fill },
            {
                text: minutes === undefined ? "Nicht erfasst" : actualDuration(minutes),
                color: minutes === undefined ? "#555f58" : "#202823",
                bold: minutes !== undefined,
                alignment: "right",
                fillColor: fill,
            },
        ]);
    }

    return {
        pageSize: "A4",
        pageOrientation: "portrait",
        pageMargins: [38, 35, 38, 42],
        info: { title: "Schichtwerk - Ist-Stundenzettel" },
        defaultStyle: { fontSize: 10, color: "#202823" },
        content: [
            { text: "Ist-Stundenzettel", bold: true, fontSize: 23, color: "#215440" },
            { text: label, fontSize: 13, margin: [0, 2, 0, 8] },
            { text: [{ text: "Person: ", bold: true }, person.name], margin: [0, 0, 0, 8] },
            {
                text: missing === 0 ? `Vollständig erfasst: ${count} von ${count} Tagen`
                    : `Teilstand: ${byDate.size} von ${count} Tagen erfasst · ${missing} offen`,
                bold: true, margin: [0, 0, 0, 3],
            },
            {
                text: `Summe erfasster Ist-Zeiten: ${byDate.size === 0 ? "Noch keine Einträge" : `${actualDuration(total)} Std.`}`,
                bold: true, margin: [0, 0, 0, 5],
            },
            {
                text: "Netto-Arbeitszeit ohne Pausen. 0:00 wurde ausdrücklich erfasst. Nicht erfasst heißt: kein Eintrag.",
                color: "#555f58", fontSize: 9, margin: [0, 0, 0, 8],
            },
            {
                table: { headerRows: 1, widths: [105, "*", 130], body: rows, dontBreakRows: true },
                layout: {
                    vLineWidth: () => 0,
                    hLineWidth: (i) => i <= 1 ? 0 : 0.3,
                    hLineColor: () => "#c9d2cc",
                    paddingLeft: () => 8, paddingRight: () => 8,
                    paddingTop: () => 3, paddingBottom: () => 3,
                },
            },
        ],
        footer: (page, pages) => ({
            columns: [{ text: `Schichtwerk · Erstellt: ${stamp}` },
                { text: `Seite ${page} von ${pages}`, alignment: "right" }],
            fontSize: 8, color: "#555f58", margin: [38, 10, 38, 0],
        }),
    };
}
