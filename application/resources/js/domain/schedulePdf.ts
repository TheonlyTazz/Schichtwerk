import type {
    Content,
    TableCell,
    TDocumentDefinitions,
} from "pdfmake/interfaces";
import type { PlannerState } from "./types";
import {
    checkAssignments,
    daysInMonth,
    planningRows,
    shiftMinutes,
} from "./constraints";
import { employeeHourTotals, openVacationCredits } from "./hourTotals";
import { absenceOn, isRotationOff } from "./absences";
import { validatePlanner } from "./validation";

const hours = (minutes: number): string =>
    (minutes / 60).toLocaleString("de-DE", { maximumFractionDigits: 2 });

export function buildSchedulePdf(
    input: PlannerState,
    createdAt: Date,
): TDocumentDefinitions {
    const state = validatePlanner(input);
    if (Number.isNaN(createdAt.getTime()))
        throw new Error("Invalid PDF export date");
    const dates = daysInMonth(state.month);
    // Star-sized day columns all inherit the longest shift code as their
    // minimum width in pdfmake, which can push the summaries off the page.
    // Allocate the A4 landscape width explicitly so long codes wrap instead.
    const pageHorizontalMargin = 24;
    const nameWidth = 88;
    const summaryWidths = [26, 26, 30, 26, 26];
    const border = 0.3;
    const padding = 2;
    const columns = dates.length + 1 + summaryWidths.length;
    const dayWidth = Math.floor((841.89 - 2 * pageHorizontalMargin - nameWidth -
        summaryWidths.reduce((sum, width) => sum + width, 0) - columns * 2 * padding - (columns + 1) * border) / dates.length * 100) / 100;
    const visible = state.assignments.filter((item) =>
        item.date.startsWith(`${state.month}-`),
    );
    const shifts = new Map(state.shifts.map((shift) => [shift.id, shift]));
    const monthName = new Intl.DateTimeFormat("de-DE", {
        month: "long",
        year: "numeric",
        timeZone: "UTC",
    }).format(new Date(`${state.month}-01T12:00:00Z`));
    const stamp = new Intl.DateTimeFormat("de-DE", {
        dateStyle: "short",
        timeStyle: "short",
        timeZone: "Europe/Berlin",
    }).format(createdAt);
    const issues = checkAssignments(state);
    const errors = issues.filter((issue) => issue.severity === "error");
    // The global note covers this limitation for every person. Do not print
    // a duplicate line per person or use a separate page for that note.
    const detailedIssues = issues.filter((issue) => issue.reason !== "visibleMonthLimits");
    const pending = openVacationCredits(state.employees, state.month);
    const header = (text: string): TableCell => ({
        text,
        bold: true,
        color: "#ffffff",
        fillColor: "#215440",
        alignment: "center",
    });
    const body: TableCell[][] = [
        [
            header("Mitarbeitende / Bereich"),
            header("Soll\nh"),
            header("Plan\nh"),
            header("Dienstfrei\nTage"),
            header("Urlaub\nh"),
            header("Δ\nh"),
            ...dates.map((date) =>
                header(
                    `${date.slice(8)}\n${new Date(`${date}T12:00:00Z`).toLocaleDateString("de-DE", { weekday: "short", timeZone: "UTC" })}`,
                ),
            ),
        ],
    ];
    for (const employee of state.employees) {
        const assignments = visible.filter(
            (item) => item.employeeId === employee.id,
        );
        const labels = planningRows(employee, state.shifts, assignments);
        if (!labels.length) labels.push("Keine Schichtfreigabe");
        const totals = employeeHourTotals(employee, state.month, state.shifts, assignments, state.settings);
        labels.forEach((label, index) => {
            const cells: TableCell[] = [
                {
                    text: [
                        { text: employee.name, bold: true },
                        {
                            text: `\n${label}${employee.active ? "" : " · inaktiv"}`,
                            fontSize: 6,
                        },
                    ],
                    alignment: "left",
                },
            ];
            const provisional = totals.unconfirmedVacationDays > 0 ? "*" : "";
            cells.push(
                index === 0 && totals.target !== null ? hours(totals.target) : "",
                index === 0 ? hours(totals.planned) : "",
                index === 0 ? String(totals.daysOff) : "",
                index === 0 ? hours(totals.credited) + provisional : "",
                index === 0 && totals.difference !== null ? hours(totals.difference) + provisional : "",
            );
            for (const date of dates) {
                const codes = assignments
                    .filter(
                        (item) =>
                            item.date === date &&
                            shifts.get(item.shiftId)?.planRow === label,
                    )
                    .sort((a, b) => {
                        const first = shifts.get(a.shiftId),
                            second = shifts.get(b.shiftId);
                        if (!first || !second)
                            throw new Error("Unknown PDF shift");
                        return (
                            first.start.localeCompare(second.start) ||
                            first.code.localeCompare(second.code)
                        );
                    })
                    .map((item) => {
                        const shift = shifts.get(item.shiftId);
                        if (!shift) throw new Error("Unknown PDF shift");
                        return `${shift.code}${item.locked ? "•" : ""}`;
                    });
                const weekend = [0, 6].includes(
                    new Date(`${date}T12:00:00Z`).getUTCDay(),
                );
                const absence = absenceOn(employee, date);
                const marker = absence?.kind === "dayOff" ? "DF"
                    : absence?.kind === "vacation" ? (absence.creditMinutes === null ? "U?" : "U")
                    : isRotationOff(date, employee.offWeekendAnchor) ? "WF"
                    : employee.unavailableDates.includes(date) ? "Abw." : null;
                cells.push({
                    text: [...codes, ...(marker ? [marker] : [])].join("\n") || "–",
                    alignment: "center",
                    fillColor: weekend ? "#edf0ed" : "#ffffff",
                });
            }
            body.push(cells);
        });
    }
    const content: Content[] = [
        {
            text: `Dienstplan · ${monthName}`,
            fontSize: 17,
            bold: true,
            color: "#215440",
            margin: [0, 0, 0, 5],
        },
        {
            text: `Entwurf · Stand ${stamp} (Berlin) · ${state.employees.length} Personen · ${errors.length} Regelverstöße`,
            fontSize: 8,
            margin: [0, 0, 0, 10],
        },
    ];
    if (state.employees.length)
        content.push({
            table: {
                headerRows: 1,
                keepWithHeaderRows: 1,
                dontBreakRows: true,
                widths: [nameWidth, ...summaryWidths, ...dates.map(() => dayWidth)],
                body,
            },
            layout: {
                hLineWidth: () => border,
                vLineWidth: () => border,
                hLineColor: () => "#ccd4cc",
                vLineColor: () => "#ccd4cc",
                paddingLeft: () => padding,
                paddingRight: () => padding,
                paddingTop: () => 5,
                paddingBottom: () => 5,
            },
            fontSize: 6.5,
        });
    else
        content.push({
            text: "Noch keine Mitarbeitenden angelegt.",
            margin: [0, 5, 0, 12],
        });
    content.push({
        text: "– = kein Einsatz · • = gesperrt · DF = Dienstfrei · WF = Wochenende frei · U = Urlaub · U? = Urlaub mit offener Gutschrift · Abw. = Abwesenheit ohne Art. Summen stehen nur in der ersten Zeile je Person. Dienstfrei zählt erfasste freie Tage und freie Wochenenden, aber keinen Urlaub. Δ = Plan + Urlaubsgutschrift − Soll. * = vorläufig; offene Gutschriften fehlen. Angaben in Dezimalstunden.",
        fontSize: 7,
        margin: [0, 8, 0, 5],
    });
    content.push({
        text: (state.settings.targetCalendar === "weekdays"
            ? "Monatssoll = Wochenstunden × anrechenbare Mo.–Fr.-Tage ÷ 5."
            : "Monatssoll = Wochenstunden × Kalendertage ÷ 7.") + " Planstunden sind keine erfasste Ist-Arbeitszeit. Arbeitszeitregeln werden nur innerhalb des sichtbaren Monats geprüft.",
        fontSize: 7,
        margin: [0, 0, 0, 12],
    });
    if (pending.length) content.push(
        {text: "Offene Urlaubsgutschriften", bold: true, fontSize: 9, margin: [0, 0, 0, 4]},
        {ul: pending.map((group) => `${group.name}: ${group.dates.map((date) => date.split("-").reverse().join(".")).join(", ")}`),
         fontSize: 7, margin: [0, 0, 0, 8]},
    );
    if (state.shifts.length) {
        content.push({
            text: "Schichtlegende",
            fontSize: 11,
            bold: true,
            margin: [0, 8, 0, 6],
        });
        content.push({
            table: {
                headerRows: 1,
                dontBreakRows: true,
                widths: [30, "*", 85, 40, 40, "*"],
                body: [
                    [
                        "Kürzel",
                        "Schicht / Bereich",
                        "Zeit",
                        "Pause",
                        "Netto",
                        "Gemeinsam mit",
                    ].map(header),
                    ...state.shifts.map((shift) => [
                        shift.code,
                        `${shift.name} · ${shift.planRow}`,
                        `${shift.start}–${shift.end}`,
                        `${shift.breakMinutes} Min.`,
                        `${hours(shiftMinutes(shift))} h`,
                        shift.companionShiftIds
                            .map((id) => {
                                const companion = shifts.get(id);
                                if (!companion)
                                    throw new Error(
                                        "Unknown companion shift in PDF",
                                    );
                                return companion.code;
                            })
                            .join(", "),
                    ]),
                ],
            },
            layout: "lightHorizontalLines",
            fontSize: 8,
        });
    }
    if (detailedIssues.length) {
        content.push({
            text: "Konflikte und Prüfhinweise",
            ...(errors.length ? {pageBreak: "before" as const} : {}),
            fontSize: 14,
            bold: true,
            margin: [0, 0, 0, 10],
        });
        content.push({
            ul: detailedIssues.map((issue) => {
                const person = issue.employeeId
                    ? state.employees.find(
                          (employee) => employee.id === issue.employeeId,
                      )
                    : undefined;
                return {
                    text: `${issue.severity === "error" ? "Regelverstoß" : "Hinweis"}: ${person ? person.name + " · " : ""}${issue.date ? issue.date + " · " : ""}${issue.message}`,
                    fontSize: 8,
                    margin: [0, 0, 0, 5],
                };
            }),
        });
    }
    return {
        pageSize: "A4",
        pageOrientation: "landscape",
        pageMargins: [pageHorizontalMargin, 24, pageHorizontalMargin, 30],
        info: {
            title: `Dienstplan ${state.month}`,
            author: "Schichtwerk",
            subject: "Monatlicher Dienstplan (Entwurf)",
        },
        defaultStyle: { font: "Roboto", fontSize: 8, color: "#24372b" },
        content,
        footer: (page, count) => ({
            text: `${state.month} · Entwurf · Seite ${page} / ${count}`,
            alignment: "right",
            fontSize: 7,
            margin: [24, 8, 24, 0],
            color: "#607168",
        }),
    };
}
