import { effectiveUnavailableDates } from "./leave";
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
import { monthlyTargetMinutes } from "./targets";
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
            ...dates.map((date) =>
                header(
                    `${date.slice(8)}\n${new Date(`${date}T12:00:00Z`).toLocaleDateString("de-DE", { weekday: "short", timeZone: "UTC" })}`,
                ),
            ),
            header("Soll\nh"),
            header("Plan\nh"),
            header("Δ\nh"),
        ],
    ];
    for (const employee of state.employees) {
        const assignments = visible.filter(
            (item) => item.employeeId === employee.id,
        );
        const unavailable = new Set(effectiveUnavailableDates(employee, state.leaveRequests));
        const labels = planningRows(employee, state.shifts, assignments);
        if (!labels.length) labels.push("Keine Schichtfreigabe");
        const planned = assignments.reduce((total, item) => {
            const shift = shifts.get(item.shiftId);
            if (!shift) throw new Error("PDF contains an unknown shift");
            return total + shiftMinutes(shift);
        }, 0);
        const target = monthlyTargetMinutes(
            employee.weeklyTargetMinutes,
            state.month,
        );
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
                cells.push({
                    text: codes.length
                        ? codes.join("\n")
                        : unavailable.has(date)
                          ? "Abw."
                          : "–",
                    alignment: "center",
                    fillColor: weekend ? "#edf0ed" : "#ffffff",
                });
            }
            cells.push(
                index === 0 && target !== null ? hours(target) : "",
                index === 0 ? hours(planned) : "",
                index === 0 && target !== null ? hours(planned - target) : "",
            );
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
                widths: [88, ...dates.map(() => "*"), 26, 26, 26],
                body,
            },
            layout: {
                hLineWidth: () => 0.3,
                vLineWidth: () => 0.3,
                hLineColor: () => "#ccd4cc",
                vLineColor: () => "#ccd4cc",
                paddingLeft: () => 2,
                paddingRight: () => 2,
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
        text: "– = kein Einsatz · • = gesperrt · Abw. = Abwesenheitstag · Soll, Plan und Δ zählen pro Person über alle Bereiche und stehen einmal in der ersten Zeile. Angaben in Dezimalstunden.",
        fontSize: 7,
        margin: [0, 8, 0, 5],
    });
    content.push({
        text: "Monatssoll = Wochenstunden × Kalendertage ÷ 7. Prüfung der Arbeitszeitregeln derzeit nur innerhalb des sichtbaren Monats.",
        fontSize: 7,
        margin: [0, 0, 0, 12],
    });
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
    if (issues.length) {
        content.push({
            text: "Konflikte und Prüfhinweise",
            pageBreak: "before",
            fontSize: 14,
            bold: true,
            margin: [0, 0, 0, 10],
        });
        content.push({
            ul: issues.map((issue) => {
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
        pageMargins: [24, 24, 24, 30],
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
