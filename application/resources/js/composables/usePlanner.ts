import { computed, onMounted, ref, shallowRef, toRaw } from "vue";
import {
    allowedForEmployee,
    companionGroup,
    checkAssignments,
    reviewAssignments,
    daysInMonth,
} from "../domain/constraints";
import { losesActualWork, solverPlan, validActualMinutes } from "../domain/actualWork";
import { wishKey } from "../domain/wishes";
import { assignmentAbsence, withConfirmedVacationCredits } from "../domain/absences";
import { createEmptyPlanner, loadPlannerSnapshot, readStoredPlanner, requireCurrentPlanner, savePlanner } from "../domain/state";
import { validatePlanner } from "../domain/validation";
import { optimizationDiagnostics } from "../domain/optimizationDiagnostics";
import { summarizeOptimization } from "../domain/optimizationPreview";
import { checkOptimizationProtection } from "../domain/optimizationScope";
import type {
    CoverageRule,
    Employee,
    Assignment,
    EmployeeConstraints,
    Issue,
    PlannerState,
    Role,
    Shift,
    ShiftWish,
} from "../domain/types";

type Tab = "schedule" | "employees" | "roles" | "shifts" | "rules";
const clone = <T>(value: T): T => structuredClone(toRaw(value));
const makeId = (): string => crypto.randomUUID();
const blankConstraints = (): EmployeeConstraints => ({
    maxConsecutiveDays: null,
    maxDaysPerWeek: null,
    maxMinutesPerWeek: null,
    allowedWeekdays: [1, 2, 3, 4, 5, 6, 7],
});

export function usePlanner() {
    const state = ref<PlannerState>(createEmptyPlanner());
    let savedSnapshot: string | null = null;
    const tab = ref<Tab>("schedule");
    const notice = ref("");
    const error = ref("");
    const loadError = ref("");
    const importing = ref(false);
    const optimizing = ref(false);
    const fileInput = ref<HTMLInputElement | null>(null);
    const roleEdit = ref<Role | null>(null);
    const employeeEdit = ref<Employee | null>(null);
    const shiftEdit = ref<Shift | null>(null);
    const ruleEdit = ref<CoverageRule | null>(null);
    const managementTemplate = ref(false);
    const dateList = computed(() => daysInMonth(state.value.month));
    const review = computed(() => reviewAssignments(state.value));
    const issues = computed(() => review.value.issues);
    const dailyCoverage = computed(() => review.value.dailyCoverage);
    const diagnostic = shallowRef<{ draft: PlannerState; issues: Issue[] } | null>(null);
    const optimizerIssues = computed(() =>
        diagnostic.value?.draft === state.value ? diagnostic.value.issues : [],
    );
    const preview = shallowRef<{
        draft: PlannerState;
        fingerprint: string;
        candidate: PlannerState;
        fromDate: string | null;
        message: string;
        summary: ReturnType<typeof summarizeOptimization>;
    } | null>(null);
    const previewStale = computed(() => preview.value !== null && preview.value.draft !== state.value);
    const optimizationPreview = computed(() => {
        const pending = preview.value;
        return pending === null ? null : { fromDate: pending.fromDate, message: pending.message, ...pending.summary };
    });
    const roleById = (id: string): Role | undefined =>
        state.value.roles.find((role) => role.id === id);

    function commit(change: (draft: PlannerState) => void): boolean {
        if (loadError.value) {
            error.value =
                "Die gespeicherten Daten müssen zuerst wiederhergestellt werden.";
            return false;
        }
        notice.value = "";
        try {
            const draft = clone(state.value);
            change(draft);
            const valid = validatePlanner(draft);
            savedSnapshot = savePlanner(valid, savedSnapshot);
            state.value = valid;
            notice.value = "Entwurf gespeichert";
            error.value = "";
            return true;
        } catch (reason: unknown) {
            error.value =
                reason instanceof Error
                    ? reason.message
                    : "Speichern fehlgeschlagen";
            return false;
        }
    }
    function nullableInput(event: Event): number | null {
        if (!(event.target instanceof HTMLInputElement))
            throw new Error("Ungültiges Eingabefeld");
        return event.target.value === "" ? null : event.target.valueAsNumber;
    }
    function setPreferredDays(event: Event): void {
        if (!(event.target instanceof HTMLInputElement))
            throw new Error("Invalid goal field");
        if (
            !commit((draft) => {
                draft.settings.preferredDaysPerWeek = nullableInput(event);
            })
        )
            event.target.value =
                state.value.settings.preferredDaysPerWeek === null
                    ? ""
                    : String(state.value.settings.preferredDaysPerWeek);
    }
    function setTargetCalendar(event: Event): void {
        if (!(event.target instanceof HTMLSelectElement)) return;
        const mode = event.target.value;
        if (mode !== "calendarDays" && mode !== "weekdays") return;
        if (!commit((draft) => { draft.settings.targetCalendar = mode; }))
            event.target.value = state.value.settings.targetCalendar;
    }
    function setTargetDateExcluded(date: string, excluded: boolean): boolean {
        return commit((draft) => {
            const dates = new Set(draft.settings.targetExcludedDates);
            if (excluded) dates.add(date);
            else dates.delete(date);
            draft.settings.targetExcludedDates = [...dates];
        });
    }
    function setConsecutiveDays(event: Event): void {
        if (!(event.target instanceof HTMLInputElement))
            throw new Error("Ungültiges Eingabefeld");
        if (
            !commit((draft) => {
                draft.settings.maxConsecutiveDays =
                    nullableInput(event) ?? Number.NaN;
            })
        ) {
            event.target.value = String(
                state.value.settings.maxConsecutiveDays,
            );
        }
    }
    function setSetting(
        field: "minRestMinutes" | "maxMinutesPerDay",
        event: Event,
    ): void {
        if (
            !commit((draft) => {
                const value = nullableInput(event);
                draft.settings[field] =
                    value === null ? Number.NaN : Math.round(value * 60);
            }) &&
            event.target instanceof HTMLInputElement
        )
            event.target.value = String(state.value.settings[field] / 60);
    }
    function setObjective(event: Event): void {
        if (!(event.target instanceof HTMLSelectElement)) return;
        const value = event.target.value;
        if (value !== "demand" && value !== "targets") {
            error.value = "Ungültiges Planungsziel";
            return;
        }
        commit((draft) => {
            draft.settings.objective = value;
        });
    }
    function addAssignment(
        employeeId: string,
        date: string,
        shiftId: string,
    ): void {
        const employee = state.value.employees.find(
            (item) => item.id === employeeId,
        );
        const group = companionGroup(shiftId, state.value.shifts);
        if (
            !employee ||
            group.some((shift) => !allowedForEmployee(shift, employee))
        ) {
            error.value =
                "Person ist nicht fuer alle Schichten der Kombination freigegeben.";
            return;
        }
        const conflict = group.map((shift) => assignmentAbsence(employee, date, shift)).find(Boolean);
        if (conflict) {
            error.value = `Einsatz nicht hinzugefügt: ${conflict}.`;
            return;
        }
        commit((draft) => {
            for (const shift of group) {
                if (
                    !draft.assignments.some(
                        (item) =>
                            item.employeeId === employeeId &&
                            item.date === date &&
                            item.shiftId === shift.id,
                    )
                ) {
                    draft.assignments.push({
                        id: makeId(),
                        employeeId,
                        date,
                        shiftId: shift.id,
                        locked: false,
                    });
                }
            }
        });
    }
    function removeAssignment(id: string): void {
        const original = state.value.assignments.find((item) => item.id === id);
        if (!original) throw new Error("Einsatz nicht gefunden");
        const groupIds = new Set(
            companionGroup(original.shiftId, state.value.shifts).map(
                (shift) => shift.id,
            ),
        );
        const matching = (item: Assignment): boolean =>
            item.employeeId === original.employeeId &&
            item.date === original.date &&
            groupIds.has(item.shiftId);
        if (
            state.value.assignments.some(
                (item) => matching(item) && item.locked,
            )
        ) {
            error.value =
                "Gesperrte Einsaetze der Kombination zuerst entsperren.";
            return;
        }
        commit((draft) => {
            draft.assignments = draft.assignments.filter(
                (item) => !matching(item),
            );
        });
    }
    function toggleLock(id: string): void {
        commit((draft) => {
            const item = draft.assignments.find((item) => item.id === id);
            if (!item) throw new Error("Einsatz nicht gefunden");
            item.locked = !item.locked;
        });
    }
    function updateMonth(event: Event): void {
        const input = event.target;
        if (!(input instanceof HTMLInputElement)) return;
        if (!commit((draft) => { draft.month = input.value; }))
            input.value = state.value.month;
    }
    function upsertRole(item: Role): void {
        if (
            commit((draft) => {
                const value = clone(item);
                const i = draft.roles.findIndex((row) => row.id === value.id);
                if (i < 0) draft.roles.push(value);
                else draft.roles[i] = value;
            })
        )
            roleEdit.value = null;
    }
    function confirmVacationCredits(employeeId: string, dates: readonly string[], minutes: number): boolean {
        if (optimizing.value) return false;
        const saved = commit((draft) => {
            const employee = draft.employees.find((person) => person.id === employeeId);
            if (!employee) throw new Error("Person nicht gefunden.");
            employee.absences = withConfirmedVacationCredits(employee, draft.month, dates, minutes);
        });
        if (saved) notice.value = dates.length === 1
            ? "Urlaubsgutschrift bestätigt. Die geplanten Einsätze wurden nicht verändert."
            : `${dates.length} Urlaubsgutschriften bestätigt. Die geplanten Einsätze wurden nicht verändert.`;
        return saved;
    }
    function saveWish(wish: ShiftWish, update: boolean): boolean {
        if (optimizing.value) return false;
        return commit((draft) => {
            if (!dateList.value.includes(wish.date)) throw new Error("Bitte ein Datum im sichtbaren Monat wählen.");
            const index = draft.wishes.findIndex((entry) => wishKey(entry) === wishKey(wish));
            if (update && index < 0) throw new Error("Dieser Schichtwunsch ist nicht mehr vorhanden.");
            if (!update && index >= 0) throw new Error("Für diese Person und diesen Tag gibt es bereits einen Wunsch. Bitte über „Bearbeiten“ ändern.");
            if (index < 0) draft.wishes.push(clone(wish));
            else draft.wishes[index] = clone(wish);
        });
    }
    function removeWish(wish: Pick<ShiftWish, "employeeId" | "date">): void {
        if (optimizing.value || !dateList.value.includes(wish.date)) return;
        commit((draft) => { draft.wishes = draft.wishes.filter(entry => wishKey(entry) !== wishKey(wish)); });
    }
    function setActualWork(employeeId: string, date: string, minutes: number | null): void {
        if (optimizing.value) return;
        if (commit((draft) => {
            if (!dateList.value.includes(date) || !draft.employees.some((person) => person.id === employeeId))
                throw new Error("Bitte eine Person und ein Datum im sichtbaren Monat wählen.");
            if (minutes !== null && !validActualMinutes(minutes))
                throw new Error("Bitte 0 bis 1.440 ganze Minuten Arbeitszeit angeben.");
            const index = draft.actualWork.findIndex((entry) => entry.employeeId === employeeId && entry.date === date);
            if (minutes === null) {
                if (index >= 0) draft.actualWork.splice(index, 1);
            } else {
                const entry = { employeeId, date, minutes };
                if (index < 0) draft.actualWork.push(entry);
                else draft.actualWork[index] = entry;
            }
        })) notice.value = minutes === null
            ? "Ist-Zeit entfernt. Der Tag gilt wieder als nicht erfasst."
            : "Ist-Zeit gespeichert. Der Dienstplan bleibt unverändert.";
    }
    function upsertEmployee(item: Employee): void {
        if (
            commit((draft) => {
                const value = clone(item);
                const i = draft.employees.findIndex(
                    (row) => row.id === value.id,
                );
                if (i < 0) draft.employees.push(value);
                else draft.employees[i] = value;
            })
        )
            employeeEdit.value = null;
    }
    function upsertShift(item: Shift): void {
        if (
            commit((draft) => {
                const value = clone(item);
                for (const other of draft.shifts) {
                    if (other.id === value.id) continue;
                    other.companionShiftIds = other.companionShiftIds.filter(
                        (id) => id !== value.id,
                    );
                    if (value.companionShiftIds.includes(other.id))
                        other.companionShiftIds.push(value.id);
                }
                const i = draft.shifts.findIndex((row) => row.id === value.id);
                if (i < 0) draft.shifts.push(value);
                else draft.shifts[i] = value;
            })
        )
            shiftEdit.value = null;
    }
    function upsertRule(item: CoverageRule): void {
        if (
            managementTemplate.value &&
            (!item.roleIds.length || !item.shiftIds.length)
        ) {
            error.value =
                "Bitte für die Verwaltungsvorlage Rolle und Schicht auswählen.";
            return;
        }
        if (
            commit((draft) => {
                const value = clone(item);
                const i = draft.rules.findIndex((row) => row.id === value.id);
                if (i < 0) draft.rules.push(value);
                else draft.rules[i] = value;
            })
        ) {
            ruleEdit.value = null;
            managementTemplate.value = false;
        }
    }
    function deleteRole(item: Role): void {
        if (
            state.value.employees.some((row) =>
                row.roleIds.includes(item.id),
            ) ||
            state.value.shifts.some((row) => row.roleIds.includes(item.id)) ||
            state.value.rules.some((row) => row.roleIds.includes(item.id))
        ) {
            error.value =
                "Die Rolle wird noch von Personen, Schichten oder Regeln verwendet.";
            return;
        }
        commit((draft) => {
            draft.roles = draft.roles.filter((row) => row.id !== item.id);
        });
    }
    function deleteEmployee(item: Employee): void {
        if (state.value.wishes.some((row) => row.employeeId === item.id)) {
            error.value = "Für diese Person sind noch Schichtwünsche gespeichert. Entferne sie zuerst oder setze die Person auf inaktiv.";
            return;
        }
        if (state.value.actualWork.some((row) => row.employeeId === item.id)) {
            error.value = "Für diese Person sind Ist-Zeiten gespeichert. Setze sie auf inaktiv, um die Historie zu behalten.";
            return;
        }
        if (state.value.assignments.some((row) => row.employeeId === item.id)) {
            error.value = "Person hat noch Einsätze. Zuerst diese entfernen.";
            return;
        }
        commit((draft) => {
            draft.employees = draft.employees.filter(
                (row) => row.id !== item.id,
            );
        });
    }
    function deleteShift(item: Shift): void {
        if (state.value.wishes.some((row) => row.shiftId === item.id)) {
            error.value = "Diese Schicht ist noch in einem Wunsch gespeichert. Ändere oder entferne zuerst den Wunsch.";
            return;
        }
        if (
            state.value.assignments.some((row) => row.shiftId === item.id) ||
            state.value.rules.some((row) => row.shiftIds.includes(item.id))
        ) {
            error.value =
                "Schicht wird noch von Einsätzen oder Regeln verwendet.";
            return;
        }
        commit((draft) => {
            draft.shifts = draft.shifts.filter((row) => row.id !== item.id);
            for (const shift of draft.shifts)
                shift.companionShiftIds = shift.companionShiftIds.filter(
                    (id) => id !== item.id,
                );
        });
    }
    function deleteRule(item: CoverageRule): void {
        commit((draft) => {
            draft.rules = draft.rules.filter((row) => row.id !== item.id);
        });
    }
    function newRole(): void {
        roleEdit.value = {
            id: makeId(),
            name: "",
            constraints: blankConstraints(),
        };
    }
    function newEmployee(): void {
        employeeEdit.value = {
            id: makeId(),
            name: "",
            roleIds: [],
            active: true,
            weeklyTargetMinutes: null,
            constraints: blankConstraints(),
            unavailableDates: [],
            absences: [],
            offWeekendAnchor: null,
        };
    }
    function newShift(): void {
        shiftEdit.value = {
            id: makeId(),
            code: "",
            planRow: "Operativ",
            companionShiftIds: [],
            name: "",
            start: "06:00",
            end: "14:00",
            breakMinutes: 30,
            allRoles: true,
            roleIds: [],
        };
    }
    function newRule(): void {
        managementTemplate.value = false;
        ruleEdit.value = {
            id: makeId(),
            name: "",
            enabled: true,
            scope: "day",
            metric: "employees",
            staffingGroup: null,
            min: 1,
            max: null,
            roleIds: [],
            shiftIds: [],
            weekdays: [1, 2, 3, 4, 5, 6, 7],
            dates: [],
        };
    }
    function editRule(item: CoverageRule): void {
        managementTemplate.value = false;
        ruleEdit.value = clone(item);
    }
    function template(kind: "exact" | "role" | "management"): void {
        newRule();
        const draft = ruleEdit.value;
        if (!draft) return;
        draft.name =
            kind === "exact"
                ? "Täglich exakt 3 Personen"
                : kind === "role"
                  ? "Täglich mindestens 1 Rolle"
                  : "Wöchentlich mindestens 2 Verwaltungsschichten";
        draft.scope = kind === "management" ? "week" : "day";
        draft.metric = kind === "management" ? "assignments" : "employees";
        draft.min = kind === "exact" ? 3 : kind === "management" ? 2 : 1;
        draft.max = kind === "exact" ? 3 : null;
        if (kind === "role" && state.value.roles[0])
            draft.roleIds = [state.value.roles[0].id];
        managementTemplate.value = kind === "management";
        tab.value = "rules";
    }
    async function optimize(fromDate: string | null = null, reviewFirst = false): Promise<void> {
        if (optimizing.value || loadError.value) return;
        if (fromDate !== null && !dateList.value.includes(fromDate)) {
            error.value = "Der Stichtag muss im sichtbaren Monat liegen.";
            return;
        }
        const draft = state.value;
        const snapshot = clone(draft);
        const fingerprint = JSON.stringify(snapshot);
        const plan = solverPlan(snapshot);
        diagnostic.value = null;
        preview.value = null;
        notice.value = "";
        optimizing.value = true;
        error.value = "";
        try {
            requireCurrentPlanner(savedSnapshot);
            const response = await fetch("/api/matrix/optimize", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(fromDate === null ? plan : { plan, fromDate }),
            });
            const payload: unknown = await response.json();
            if (typeof payload !== "object" || payload === null)
                throw new Error("Ungültige Serverantwort");
            const result = payload as Record<string, unknown>;
            if (!response.ok)
                throw new Error(
                    typeof result.error === "string"
                        ? result.error
                        : "Optimierung fehlgeschlagen",
                );
            if (state.value !== draft || JSON.stringify(state.value) !== fingerprint)
                throw new Error(
                    "Der Entwurf wurde inzwischen geändert. Ergebnis bitte neu berechnen.",
                );
            if (result.status === "infeasible") {
                diagnostic.value = { draft, issues: optimizationDiagnostics(result.issues, snapshot) };
                throw new Error(
                    typeof result.message === "string"
                        ? result.message
                        : "Die Regeln sind gemeinsam nicht erfüllbar.",
                );
            }
            if (
                !["optimal", "feasible", "empty"].includes(
                    String(result.status),
                ) ||
                !Array.isArray(result.assignments)
            )
                throw new Error("Ungültige Solverantwort");
            const proposed: unknown[] = result.assignments;
            const validated = validatePlanner({
                ...snapshot,
                assignments: proposed,
            });
            if (
                validated.assignments.some(
                    (item) => !item.date.startsWith(`${snapshot.month}-`),
                )
            )
                throw new Error(
                    "Solverantwort liegt außerhalb des sichtbaren Monats",
                );
            const protectionIssue = checkOptimizationProtection(snapshot, validated.assignments, fromDate);
            if (protectionIssue) throw new Error(protectionIssue);
            const candidate = validatePlanner({
                ...snapshot,
                assignments: [
                    ...snapshot.assignments.filter(
                        (item) => !item.date.startsWith(`${snapshot.month}-`),
                    ),
                    ...validated.assignments,
                ],
            });
            const issue = checkAssignments(candidate).find(
                (item) => item.severity === "error",
            );
            if (issue) throw new Error(`Ergebnis abgelehnt: ${issue.message}`);
            const message = typeof result.message === "string"
                ? result.message
                : "Optimierter Plan übernommen.";
            if (reviewFirst) {
                requireCurrentPlanner(savedSnapshot);
                preview.value = { draft, fingerprint, candidate, fromDate, message, summary: summarizeOptimization(snapshot, candidate) };
                return;
            }
            savedSnapshot = savePlanner(candidate, savedSnapshot);
            state.value = candidate;
            notice.value = fromDate === null ? message
                : `${message} Tage vor dem ${fromDate.slice(8)}.${fromDate.slice(5, 7)}. blieben unverändert.`;
        } catch (reason: unknown) {
            error.value =
                reason instanceof Error
                    ? reason.message
                    : "Netzwerkfehler bei der Optimierung";
        } finally {
            optimizing.value = false;
        }
    }
    function discardOptimizationPreview(): void {
        preview.value = null;
    }
    function applyOptimizationPreview(fromDate: string | null): boolean {
        const pending = preview.value;
        if (!pending || optimizing.value || loadError.value || !pending.summary.dates.length) return false;
        if (previewStale.value || pending.fromDate !== fromDate || JSON.stringify(state.value) !== pending.fingerprint) {
            error.value = "Entwurf oder Stichtag wurde geändert. Bitte berechne eine neue Vorschau.";
            return false;
        }
        try {
            savedSnapshot = savePlanner(pending.candidate, savedSnapshot);
            state.value = pending.candidate;
            preview.value = null;
            error.value = "";
            notice.value = "Vorschlag übernommen.";
            return true;
        } catch (reason: unknown) {
            error.value = reason instanceof Error ? reason.message : "Vorschlag konnte nicht gespeichert werden.";
            discardOptimizationPreview();
            return false;
        }
    }
    function downloadJson(body: string, filename: string): void {
        const blob = new Blob([body], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
    function exportJson(): void {
        downloadJson(JSON.stringify(state.value, null, 2), `schichtwerk-${state.value.month}.json`);
    }
    function exportRecoveryJson(): void {
        try {
            const raw = readStoredPlanner();
            if (raw === null) throw new Error("Keine gespeicherten Browserdaten zum Sichern gefunden.");
            downloadJson(raw, "schichtwerk-browserdaten-unveraendert.json");
            error.value = "";
        } catch {
            error.value = "Die gespeicherten Browserdaten konnten nicht gesichert werden.";
        }
    }
    async function importJson(event: Event): Promise<void> {
        if (!(event.target instanceof HTMLInputElement)) return;
        const input = event.target;
        const file = input.files?.[0];
        if (!file || importing.value || optimizing.value) return;
        importing.value = true;
        notice.value = "";
        error.value = "";
        try {
            const recovering = Boolean(loadError.value);
            const storedBefore = recovering ? readStoredPlanner() : null;
            let parsed: unknown;
            try {
                parsed = JSON.parse(await file.text());
            } catch {
                throw new Error("Die ausgewählte Datei ist kein lesbares JSON.");
            }
            const candidate = validatePlanner(parsed);
            if (recovering) {
                if (!window.confirm("Die geprüfte Sicherung ersetzt die Browserdaten dieses Geräts. Jetzt wiederherstellen?")) return;
                if (readStoredPlanner() !== storedBefore)
                    throw new Error("Die Browserdaten wurden inzwischen geändert. Bitte Seite neu laden und erneut prüfen.");
            }
            if (losesActualWork(state.value.actualWork, candidate.actualWork) &&
                !window.confirm("Dieser Import ersetzt oder entfernt vorhandene Ist-Zeiten. Trotzdem importieren? Wähle Abbrechen, um zuerst eine JSON-Sicherung zu exportieren.")) return;
            savedSnapshot = savePlanner(candidate, recovering ? storedBefore : savedSnapshot);
            state.value = candidate;
            loadError.value = "";
            notice.value = recovering ? "Dienstplan aus Sicherung wiederhergestellt." : "Neuen Plan importiert";
            error.value = "";
        } catch (reason: unknown) {
            error.value =
                reason instanceof Error
                    ? reason.message
                    : "Ungültige JSON-Datei";
        } finally {
            importing.value = false;
            input.value = "";
        }
    }
    onMounted(() => {
        try {
            const loaded = loadPlannerSnapshot();
            savedSnapshot = loaded.raw;
            state.value = loaded.plan;
        } catch (reason: unknown) {
            loadError.value =
                reason instanceof Error
                    ? reason.message
                    : "Gespeicherte Daten konnten nicht geladen werden";
        }
    });
    return {
        state,
        tab,
        notice,
        error,
        loadError,
        importing,
        optimizing,
        fileInput,
        roleEdit,
        employeeEdit,
        shiftEdit,
        ruleEdit,
        dateList,
        issues,
        dailyCoverage,
        optimizerIssues,
        optimizationPreview,
        previewStale,
        roleById,
        clone,
        nullableInput,
        setSetting,
        setConsecutiveDays,
        setPreferredDays,
        setTargetCalendar,
        setTargetDateExcluded,
        setObjective,
        addAssignment,
        removeAssignment,
        toggleLock,
        updateMonth,
        upsertRole,
        upsertEmployee,
        confirmVacationCredits,
        saveWish,
        removeWish,
        setActualWork,
        upsertShift,
        upsertRule,
        deleteRole,
        deleteEmployee,
        deleteShift,
        deleteRule,
        newRole,
        newEmployee,
        newShift,
        newRule,
        editRule,
        template,
        optimize,
        applyOptimizationPreview,
        discardOptimizationPreview,
        exportJson,
        exportRecoveryJson,
        importJson,
    };
}
