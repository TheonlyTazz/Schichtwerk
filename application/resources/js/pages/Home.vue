<script setup lang="ts">
import { ref, computed, nextTick, watch } from "vue";
import { absenceLabel, isRotationOff } from "../domain/absences";
import type { Absence, AbsenceKind } from "../domain/types";
import { openVacationCredits } from "../domain/hourTotals";
import { weeklyWorkdayGoals } from "../domain/goals";
import { validatePlanner } from "../domain/validation";
import { monthlyTargetMinutes } from "../domain/targets";
import { Head } from "@inertiajs/vue3";
import ActualWorkPanel from "../components/matrix/ActualWorkPanel.vue";
import OptimizationPreview from "../components/matrix/OptimizationPreview.vue";
import ShiftWishes from "../components/matrix/ShiftWishes.vue";
import VacationCreditBatch from "../components/matrix/VacationCreditBatch.vue";
import HoursReview from "../components/matrix/HoursReview.vue";
import CoverageReview from "../components/matrix/CoverageReview.vue";
import AssignmentGrid from "../components/matrix/AssignmentGrid.vue";
import ConstraintRuleList from "../components/matrix/ConstraintRuleList.vue";
import { usePlanner } from "../composables/usePlanner";
const {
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
} = usePlanner();
const assignmentGrid = ref<InstanceType<typeof AssignmentGrid> | null>(null);
const optimizeFrom = ref("");
const previewPanel = ref<InstanceType<typeof OptimizationPreview> | null>(null);
const previewButton = ref<HTMLButtonElement | null>(null);
const outdatedPreview = computed(() => previewStale.value ||
    (optimizationPreview.value !== null && optimizationPreview.value.fromDate !== (optimizeFrom.value || null)));
async function calculatePreview() {
    await optimize(optimizeFrom.value || null, true);
    if (!optimizationPreview.value) return;
    await nextTick();
    previewPanel.value?.focus();
}
async function closePreview(apply: boolean) {
    if (apply && !applyOptimizationPreview(optimizeFrom.value || null)) return;
    if (!apply) discardOptimizationPreview();
    await nextTick();
    previewButton.value?.focus({ preventScroll: true });
}

watch(() => state.value.month, () => { optimizeFrom.value = ""; }, { flush: "sync" });
const excludedDate = ref("");
const excludedThisMonth = computed(() => state.value.settings.targetExcludedDates
    .filter((date) => date.startsWith(`${state.value.month}-`)));
const canExcludeDate = computed(() => {
    const date = excludedDate.value;
    if (!dateList.value.includes(date) || excludedThisMonth.value.includes(date))
        return false;
    const weekday = new Date(`${date}T00:00:00Z`).getUTCDay();
    return weekday >= 1 && weekday <= 5;
});
function addExcludedDate(): void {
    if (!canExcludeDate.value) return;
    if (setTargetDateExcluded(excludedDate.value, true)) excludedDate.value = "";
}
const weeklyGoals = computed(() => weeklyWorkdayGoals(state.value));
const pendingCredits = computed(() => openVacationCredits(state.value.employees, state.value.month));
const pendingCreditCount = computed(() => pendingCredits.value.reduce((sum, group) => sum + group.dates.length, 0));
const displayDate = (date: string) => date.split("-").reverse().join(".");
const personNames = computed(() => new Map(state.value.employees.map(person => [person.id, person.name])));
const issuePerson = (id?: string) => id ? personNames.value.get(id) : undefined;
function jumpToIssue(date?: string, employeeId?: string): void {
    if (date && dateList.value.includes(date)) assignmentGrid.value?.focusDate(date, employeeId);
}
function saveVacationCredit(employeeId: string, date: string, event: Event): void {
    if (!(event.currentTarget instanceof HTMLFormElement)) return;
    const value = new FormData(event.currentTarget).get("creditMinutes");
    if (typeof value !== "string" || !value.trim()) return;
    confirmVacationCredits(employeeId, [date], Number(value));
}
async function saveVacationBatch(employeeId: string, dates: string[], minutes: number): Promise<void> {
    if (!confirmVacationCredits(employeeId, dates, minutes)) return;
    await nextTick();
    document.querySelector<HTMLElement>("#print-check-vacation > summary")?.focus({ preventScroll: true });
}
const coverageGapDays = computed(() => new Set(dailyCoverage.value
    .filter(row => row.covered < row.required).map(row => row.date)).size);
const conflictCount = computed(() => issues.value.filter(row => row.severity === "error").length);
const warningCount = computed(() => issues.value.filter(row => row.severity === "warning").length);
function openPrintCheck(target: "coverage" | "issues" | "vacation" | "hours"): void {
    const section = document.getElementById(`print-check-${target}`);
    if (section instanceof HTMLDetailsElement) section.open = true;
    const heading = section?.querySelector<HTMLElement>("summary, h2");
    if (heading) {
        heading.focus({preventScroll: true});
        heading.scrollIntoView({block: "start"});
    }
}
const pdfBusy = ref(false);
async function downloadPdf(): Promise<void> {
    if (pdfBusy.value) return;
    pdfBusy.value = true;
    error.value = "";
    try {
        const snapshot = validatePlanner(state.value);
        const { exportSchedulePdf } = await import(
            "../services/exportSchedulePdf"
        );
        await exportSchedulePdf(snapshot);
        notice.value =
            "PDF erstellt. Die Datei kann im Querformat gedruckt werden.";
    } catch (reason: unknown) {
        error.value =
            reason instanceof Error
                ? reason.message
                : "PDF-Export fehlgeschlagen";
    } finally {
        pdfBusy.value = false;
    }
}
const weekendsOff = computed(() => dateList.value.filter((day) =>
    isRotationOff(day, employeeEdit.value?.offWeekendAnchor ?? null),
));
const absenceDate = ref("");
const absenceUntil = ref("");
const absenceKind = ref<AbsenceKind>("dayOff");
const vacationCredit = ref<number | null>(null);
const replacingDate = ref<string | null>(null);
const absenceError = ref("");
function resetAbsence(): void {
    absenceDate.value = "";
    absenceUntil.value = "";
    absenceKind.value = "dayOff";
    vacationCredit.value = null;
    replacingDate.value = null;
    absenceError.value = "";
}
watch(employeeEdit, resetAbsence);
function editAbsence(entry: Absence): void {
    resetAbsence();
    absenceDate.value = entry.date;
    absenceKind.value = entry.kind;
    vacationCredit.value = entry.creditMinutes;
    replacingDate.value = entry.date;
}
function hours(minutes: number | null): number | null {
    return minutes === null ? null : Number((minutes / 60).toFixed(4));
}
function hoursInput(event: Event): number | null {
    const value = nullableInput(event);
    return value === null ? null : Math.round(value * 60);
}
function removeAbsence(date: string): void {
    const list = employeeEdit.value?.absences;
    const index = list?.findIndex((entry) => entry.date === date) ?? -1;
    if (index >= 0) list?.splice(index, 1);
    if (replacingDate.value === date) resetAbsence();
}
function addAbsence(): void {
    if (!employeeEdit.value || !absenceDate.value) return;
    absenceError.value = "";
    const from = Date.parse(`${absenceDate.value}T00:00:00Z`);
    const through = Date.parse(`${absenceUntil.value || absenceDate.value}T00:00:00Z`);
    const days = (through - from) / 86_400_000 + 1;
    if (!Number.isInteger(days) || days < 1 || days > 366) {
        absenceError.value = "Bitte einen Zeitraum von 1 bis 366 Tagen wählen.";
        return;
    }
    const credit = absenceKind.value === "vacation" ? vacationCredit.value : null;
    if (credit !== null && (!Number.isInteger(credit) || credit < 0 || credit > 1440)) {
        absenceError.value = "Bitte 0 bis 1.440 ganze Minuten für die Gutschrift eingeben.";
        return;
    }
    const requested = Array.from({length: days}, (_, i) =>
        new Date(from + i * 86_400_000).toISOString().slice(0, 10));
    const retained = employeeEdit.value.absences
        .filter((entry) => entry.date !== replacingDate.value)
        .map((entry) => ({...entry}));
    const conflict = retained.find((entry) => requested.includes(entry.date));
    if (conflict) {
        absenceError.value = `Für ${conflict.date} gibt es bereits einen Eintrag. Bitte zuerst bearbeiten oder entfernen.`;
        return;
    }
    employeeEdit.value.absences = [...retained, ...requested.map((date) =>
        ({date, kind: absenceKind.value, creditMinutes: credit}))].sort((a,b) => a.date.localeCompare(b.date));
    employeeEdit.value.unavailableDates = employeeEdit.value.unavailableDates.filter((date) => !requested.includes(date));
    resetAbsence();
}
</script>
<template>
    <Head title="Dienstplan" />
    <main class="app-shell">
        <input ref="fileInput" hidden type="file" accept="application/json,.json" @change="importJson" />
        <section v-if="loadError" class="recovery-panel" aria-labelledby="recovery-title">
            <h2 id="recovery-title">Dienstplan wiederherstellen</h2>
            <p role="alert">{{ loadError }} Die Browserdaten wurden nicht überschrieben.</p>
            <p>Du kannst die vorhandenen Daten unverändert sichern oder eine gültige Schichtwerk-JSON-Datei wiederherstellen.</p>
            <div class="button-row">
                <button class="button secondary" type="button" :disabled="importing" @click="exportRecoveryJson">
                    Browserdaten sichern
                </button>
                <button class="button primary" type="button" :disabled="importing" @click="fileInput?.click()">
                    JSON-Sicherung auswählen
                </button>
            </div>
            <p v-if="error" role="alert">{{ error }}</p>
        </section>
        <fieldset
            class="workspace-controls"
            :disabled="Boolean(loadError) || optimizing || importing"
        >
            <header class="topbar">
                <div class="brand">
                    <span class="brand-mark">S</span><span>Schichtwerk</span>
                </div>
                <div class="top-actions">
                    <label
                        >Monat
                        <input
                            type="month"
                            :value="state.month"
                            @change="updateMonth" /></label
                    ><button
                        class="button secondary"
                        type="button"
                        @click="exportJson"
                    >
                        Export</button
                    ><button
                        class="button secondary"
                        type="button"
                        @click="fileInput?.click()"
                    >
                        Import</button
                    >
                </div>
            </header>
            <nav class="tabs">
                <button
                    v-for="item in [
                        ['schedule', 'Dienstplan'],
                        ['employees', 'Mitarbeitende'],
                        ['roles', 'Rollen'],
                        ['shifts', 'Schichten'],
                        ['rules', 'Regelmatrix'],
                    ] as const"
                    :key="item[0]"
                    :class="{ active: tab === item[0] }"
                    type="button"
                    @click="tab = item[0]"
                >
                    {{ item[1] }}
                </button>
            </nav>
            <div v-if="error && !loadError" class="alert error" role="alert">
                {{ error }} <button type="button" @click="error = ''">×</button>
            </div>
            <div v-if="notice" class="alert success">{{ notice }}</div>
            <section v-if="tab === 'schedule'" class="content">
                <div class="section-heading">
                    <div>
                        <p class="eyebrow">{{ state.month }}</p>
                        <h1>Dienstplan</h1>
                        <p class="muted">
                            Optimiere den ganzen Monat oder plane ab einem Stichtag neu.
                            Gesperrte Einsätze bleiben erhalten.
                        </p>
                    </div>
                    <div class="button-row">
                        <button
                            class="button secondary"
                            type="button"
                            :disabled="pdfBusy || optimizing"
                            @click="downloadPdf"
                        >
                            {{
                                pdfBusy
                                    ? "PDF wird erstellt …"
                                    : "PDF exportieren"
                            }}
                        </button>
                        <label class="optimize-scope">
                            Planungszeitraum
                            <select v-model="optimizeFrom" :disabled="optimizing" aria-describedby="optimize-range-help">
                                <option value="">Ganzer Monat</option>
                                <option v-for="date in dateList.slice(1)" :key="date" :value="date">
                                    Ab {{ date.slice(8) }}.{{ date.slice(5, 7) }}.
                                </option>
                            </select>
                        </label>
                        <button ref="previewButton" class="button secondary" type="button" :disabled="optimizing"
                            @click="calculatePreview">Vorschau berechnen</button>
                        <button
                            class="button primary"
                            type="button"
                            :disabled="optimizing"
                            @click="optimize(optimizeFrom || null)"
                        >
                            {{ optimizing ? "Optimiert …" : "Optimieren" }}
                        </button>
                    </div>
                </div>
                <p id="optimize-range-help" class="muted">
                    Tage vor dem Stichtag bleiben einschließlich leerer Felder unverändert.
                    Besetzung und Stunden zählen für den ganzen Monat. Für die Ruhezeit zählen auch vorhandene Dienste aus anderen Monaten.
                </p>
                <OptimizationPreview v-if="optimizationPreview" ref="previewPanel" :proposal="optimizationPreview"
                    :busy="optimizing" :stale="outdatedPreview" @apply="closePreview(true)" @discard="closePreview(false)" />
                <details class="settings-card review-credits print-checks">
                    <summary>Vor dem PDF-Export prüfen</summary>
                    <p class="muted">Die Hinweise beziehen sich auf den aktuellen Entwurf.
                        Der PDF-Export bleibt auch bei offenen Punkten möglich.</p>
                    <ul>
                        <li><button type="button" class="button secondary" @click="openPrintCheck('coverage')">
                            Tagesbesetzung prüfen</button>
                            <span>{{ !dailyCoverage.length ? "Keine täglichen Mindestregeln eingestellt"
                                : !coverageGapDays ? "Keine Lücken nach den eingestellten Mindestregeln"
                                : coverageGapDays === 1 ? "1 Tag mit Besetzungslücken"
                                : coverageGapDays + " Tage mit Besetzungslücken" }}</span></li>
                        <li><button type="button" class="button secondary" @click="openPrintCheck('issues')">
                            Konflikte und Hinweise prüfen</button>
                            <span>{{ conflictCount }} Regelverstöße · {{ warningCount }} Hinweise</span></li>
                        <li v-if="state.employees.length"><button type="button" class="button secondary" @click="openPrintCheck('vacation')">
                            Urlaubsgutschriften prüfen</button>
                            <span>{{ pendingCreditCount === 1 ? "1 offene Gutschrift"
                                : pendingCreditCount + " offene Gutschriften" }}</span></li>
                        <li v-if="state.employees.length"><button type="button" class="button secondary" @click="openPrintCheck('hours')">
                            Stunden aufschlüsseln</button>
                            <span>Planzeit, Urlaub und erfasste Ist-Zeit getrennt</span></li>
                    </ul>
                </details>
                <section v-if="optimizerIssues.length" class="settings-card" aria-live="polite">
                    <h2>Warum kein Plan gefunden wurde</h2>
                    <p class="muted">Der Entwurf und alle Sperren bleiben unverändert.</p>
                    <ul class="issue-list">
                        <li v-for="(issue, index) in optimizerIssues" :key="index" class="error">
                            <strong v-if="issue.employeeId">{{ state.employees.find((person) =>
                                person.id === issue.employeeId)?.name }}: </strong>{{ issue.message }}
                            <button v-if="issue.date" class="button secondary issue-date-jump" type="button"
                                :aria-label="`${displayDate(issue.date)} im Dienstplan anzeigen`"
                                @click="assignmentGrid?.focusDate(issue.date)">
                                Zum {{ displayDate(issue.date) }} im Plan <span aria-hidden="true">↓</span>
                            </button>
                        </li>
                    </ul>
                </section>
                <details v-if="state.employees.length" id="print-check-vacation" class="settings-card review-credits" :key="state.month">
                    <summary>
                        Monatsprüfung · {{ pendingCreditCount
                            ? pendingCreditCount + " offene Urlaubsgutschrift" + (pendingCreditCount === 1 ? "" : "en")
                            : "keine offenen Urlaubsgutschriften" }}
                    </summary>
                    <p class="muted">
                        „Plan“ zeigt geplante Dienste, keine erfasste Ist-Arbeitszeit.
                        Fehlende Gutschriften lassen die Differenz vorläufig. 0 Minuten bestätigt, dass nichts gutgeschrieben wird.
                    </p>
                    <div v-for="group in pendingCredits" :key="group.employeeId" class="review-person">
                        <h3>{{ group.name }}</h3>
                        <VacationCreditBatch v-if="group.dates.length > 1" :name="group.name"
                            :dates="group.dates" :busy="optimizing"
                            @confirm="(dates, minutes) => saveVacationBatch(group.employeeId, dates, minutes)" />
                        <form v-for="date in group.dates" :key="date" @submit.prevent="saveVacationCredit(group.employeeId, date, $event)">
                            <label>
                                {{ displayDate(date) }} · Minuten
                                <input name="creditMinutes" type="number" min="0" max="1440" step="1" required
                                    :aria-label="`Urlaubsgutschrift für ${group.name} am ${displayDate(date)} (Minuten)`" />
                            </label>
                            <button type="submit" class="button secondary" :disabled="optimizing">Bestätigen</button>
                        </form>
                    </div>
                </details>
                <ShiftWishes v-if="state.employees.length" :key="state.month" :state="state" :busy="optimizing"
                    :on-save-wish="saveWish" @remove="removeWish" @jump-to-date="assignmentGrid?.focusDate($event)" />
                <ActualWorkPanel v-if="state.employees.length"
                    :month="state.month" :dates="dateList" :employees="state.employees"
                    :records="state.actualWork" :assignments="state.assignments" @save="setActualWork" />
                <HoursReview v-if="state.employees.length" id="print-check-hours" :state="state" @jump-to-date="assignmentGrid?.focusDate($event)" />
                <CoverageReview id="print-check-coverage" :rows="dailyCoverage" @jump-to-date="assignmentGrid?.focusDate($event)" />
                <AssignmentGrid
                    ref="assignmentGrid"
                    :month="state.month"
                    :target-settings="state.settings"
                    :employees="state.employees"
                    :shifts="state.shifts"
                    :dates="dateList"
                    :assignments="state.assignments"
                    @add="addAssignment"
                    @remove="removeAssignment"
                    @toggle-lock="toggleLock"
                />
                <div id="print-check-issues" class="settings-card">
                    <h2 tabindex="-1">Konflikte und Prüfhinweise</h2>
                    <p v-if="!issues.length" class="muted">
                        Keine Regelverstöße im sichtbaren Monat.
                    </p>
                    <ul class="issue-list">
                        <li
                            v-for="(issue, index) in issues"
                            :key="index"
                            :class="issue.severity"
                        >
                            <strong>{{
                                issue.severity === "error" ? "Regel" : "Hinweis"
                            }}</strong>
                            ·
                            <template v-if="issuePerson(issue.employeeId)">{{ issuePerson(issue.employeeId) }}: </template>
                            {{ issue.message }}
                            <button v-if="issue.date && dateList.includes(issue.date)" type="button"
                                class="button secondary issue-date-jump"
                                :aria-label="issuePerson(issue.employeeId)
                                    ? `${issuePerson(issue.employeeId)} am ${displayDate(issue.date)} im Dienstplan anzeigen`
                                    : `${displayDate(issue.date)} im Dienstplan anzeigen`"
                                @click="jumpToIssue(issue.date, issue.employeeId)">
                                Zum {{ displayDate(issue.date) }} im Plan <span aria-hidden="true">↓</span>
                            </button>
                        </li>
                    </ul>
                </div>
                <div class="settings-card">
                    <h2>Globale Mitarbeiterregeln</h2>
                    <p class="muted">
                        Verbindlich für alle Mitarbeitenden. Rollen und
                        persönliche Regeln können diese Grenzen nur verschärfen.
                        Bei Folgetagen werden auch bereits eingetragene Dienste an den Monatsgrenzen berücksichtigt.
                    </p>
                    <div class="form-grid">
                        <label
                            >Max. Arbeitstage in Folge<input
                                type="number"
                                min="1"
                                step="1"
                                :value="state.settings.maxConsecutiveDays"
                                @change="setConsecutiveDays"
                        /></label>
                        <label
                            >Mindestruhezeit (Stunden)<input
                                :value="hours(state.settings.minRestMinutes)"
                                type="number"
                                step="0.01"
                                min="0"
                                @change="
                                    setSetting('minRestMinutes', $event)
                                " /></label
                        ><label
                            >Max. Arbeitszeit pro Tag (Stunden)<input
                                :value="hours(state.settings.maxMinutesPerDay)"
                                type="number"
                                step="0.01"
                                min="1"
                                @change="
                                    setSetting('maxMinutesPerDay', $event)
                                " /></label
                        ><label
                            >Optimierungsziel<select
                                :value="state.settings.objective"
                                @change="setObjective"
                            >
                                <option value="demand">
                                    Arbeitszeit minimieren
                                </option>
                                <option value="targets">
                                    Vertragsziele berücksichtigen
                                </option>
                            </select></label
                        >
                    </div>
                </div>
                <div class="settings-card">
                    <h2>Monatssoll</h2>
                    <label class="field-label">Berechnungsgrundlage
                        <select :value="state.settings.targetCalendar" @change="setTargetCalendar">
                            <option value="calendarDays">Kalendertage (Wochenstunden ÷ 7)</option>
                            <option value="weekdays">Montag bis Freitag (Wochenstunden ÷ 5)</option>
                        </select>
                    </label>
                    <p class="muted">
                        Nur das Stundenziel ändert sich. Schichten und Besetzungsregeln
                        gelten auch an ausgeschlossenen Tagen unverändert.
                    </p>
                    <div v-if="state.settings.targetCalendar === 'weekdays'">
                        <label class="field-label">Datum vom Monatssoll ausschließen
                            <input type="date" v-model="excludedDate"
                                :min="dateList[0]" :max="dateList[dateList.length - 1]" />
                        </label>
                        <button class="button secondary" type="button"
                            :disabled="!canExcludeDate"
                            @click="addExcludedDate">Ausschließen</button>
                        <p class="muted">Samstage und Sonntage zählen bereits nicht.</p>
                        <ul v-if="excludedThisMonth.length" class="issue-list">
                            <li v-for="date in excludedThisMonth" :key="date">
                                {{ date }}
                                <button class="button secondary" type="button"
                                    :aria-label="`Ausschluss für ${date} entfernen`"
                                    @click="setTargetDateExcluded(date, false)">Entfernen</button>
                            </li>
                        </ul>
                    </div>
                </div>
                <div class="settings-card">
                    <h2>Weiche Planungsziele</h2>
                    <p class="muted">
                        Wünsche statt verbindlicher Grenzen. Pflichtregeln,
                        Sperren und Rollenfreigaben bleiben vorrangig. Das
                        Wochenziel wird unter gleich guten Lösungen des
                        gewählten Planungsziels verbessert; es erzeugt keine
                        zusätzlichen Stunden bei „Arbeitszeit minimieren“.
                        Sind auch die Wochenziele gleich gut erfüllt, bleibt
                        möglichst viel vom bisherigen Entwurf erhalten.
                    </p>
                    <label class="field-label"
                        >Wunscharbeitstage pro Woche (optional)<input
                            type="number"
                            min="1"
                            max="7"
                            step="1"
                            placeholder="Kein Wochenziel"
                            :value="state.settings.preferredDaysPerWeek"
                            @change="setPreferredDays"
                    /></label>
                    <p class="muted">
                        Beispiel: 5 = möglichst eine 5-Tage-Woche. Teilwochen am
                        Monatsrand werden anteilig berücksichtigt. Mehrere
                        Schichten am selben Tag zählen als ein Arbeitstag.
                    </p>
                    <details v-if="weeklyGoals.length">
                        <summary>Wochenziel und Plan vergleichen</summary>
                        <table class="goal-summary">
                            <thead>
                                <tr>
                                    <th>Person</th>
                                    <th>ISO-Woche</th>
                                    <th>Ziel (Tage)</th>
                                    <th>Plan (Tage)</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr
                                    v-for="goal in weeklyGoals"
                                    :key="goal.employeeId + goal.week"
                                >
                                    <td>
                                        {{
                                            state.employees.find(
                                                (person) =>
                                                    person.id ===
                                                    goal.employeeId,
                                            )?.name
                                        }}
                                    </td>
                                    <td>{{ goal.week }}</td>
                                    <td>
                                        {{
                                            goal.target.toLocaleString(
                                                "de-DE",
                                                { maximumFractionDigits: 2 },
                                            )
                                        }}
                                    </td>
                                    <td>{{ goal.actual }}</td>
                                </tr>
                            </tbody>
                        </table>
                    </details>
                </div>
            </section>
            <section v-else-if="tab === 'employees'" class="content">
                <div class="section-heading">
                    <div>
                        <p class="eyebrow">Team</p>
                        <h1>Mitarbeitende</h1>
                    </div>
                    <button
                        class="button primary"
                        type="button"
                        @click="newEmployee"
                    >
                        + Person
                    </button>
                </div>
                <div class="card-grid">
                    <article
                        v-for="employee in state.employees"
                        :key="employee.id"
                        class="entity-card"
                    >
                        <div>
                            <h2>{{ employee.name || "Ohne Namen" }}</h2>
                            <p v-if="employee.weeklyTargetMinutes !== null">
                                {{
                                    hours(
                                        employee.weeklyTargetMinutes,
                                    )?.toLocaleString("de-DE", {
                                        maximumFractionDigits: 2,
                                    })
                                }}
                                Std./Woche · Monatssoll
                                {{
                                    hours(
                                        monthlyTargetMinutes(
                                            employee.weeklyTargetMinutes,
                                            state.month,
                                            state.settings,
                                        ),
                                    )?.toLocaleString("de-DE", {
                                        maximumFractionDigits: 2,
                                    })
                                }}
                                Std.
                            </p>
                            <p>
                                {{ employee.active ? "Aktiv" : "Inaktiv" }} ·
                                {{
                                    employee.roleIds
                                        .map((id) => roleById(id)?.name ?? id)
                                        .join(", ") || "Keine Rolle"
                                }}
                            </p>
                        </div>
                        <div class="button-row">
                            <button
                                class="button secondary"
                                type="button"
                                @click="employeeEdit = clone(employee)"
                            >
                                Bearbeiten</button
                            ><button
                                class="button danger"
                                type="button"
                                @click="deleteEmployee(employee)"
                            >
                                Löschen
                            </button>
                        </div>
                    </article>
                </div>
                <div v-if="employeeEdit" class="editor-card">
                    <h2>Mitarbeitende Person</h2>
                    <p class="muted">
                        Vertragsziel in Stunden pro Woche. Das Monatssoll folgt
                        der gewählten Berechnungsgrundlage und wird auf ganze
                        Minuten gerundet. Das ist ein durchschnittliches Wochenziel; die
                        einzelnen Wochen dürfen abweichen. Das Ziel wirkt bei
                        „Vertragsziele berücksichtigen“; „Arbeitszeit
                        minimieren“ plant weiterhin nur den Bedarf.
                    </p>
                    <p
                        v-if="
                            employeeEdit.weeklyTargetMinutes !== null &&
                            Number.isSafeInteger(
                                employeeEdit.weeklyTargetMinutes,
                            ) &&
                            employeeEdit.weeklyTargetMinutes >= 0
                        "
                        class="muted"
                    >
                        Abgeleitetes Soll für {{ state.month }}:
                        {{
                            hours(
                                monthlyTargetMinutes(
                                    employeeEdit.weeklyTargetMinutes,
                                    state.month,
                                    state.settings,
                                ),
                            )?.toLocaleString("de-DE", {
                                maximumFractionDigits: 2,
                            })
                        }}
                        Stunden.
                    </p>
                    <p class="muted">
                        Für alle gelten maximal
                        {{ state.settings.maxConsecutiveDays }} Arbeitstage in
                        Folge sowie die globalen Ruhe- und Tageshöchstzeiten
                        (unter Dienstplan). Persönliche Angaben können diese
                        Grenzen nur verschärfen. Vorhandene Dienste aus
                        Nachbarmonaten zählen für Wochenlimits und Folgetage
                        mit. Sie ändern das Monatssoll und die Planstunden nicht.
                    </p>
                    <p class="muted">
                        Zeitangaben in Dezimalstunden: 7,75 = 7 Stunden 45
                        Minuten. Leere optionale Felder setzen keine Grenze.
                    </p>
                    <div class="form-grid">
                        <label>Name<input v-model="employeeEdit.name" /></label
                        ><label
                            >Wöchentliches Stundenziel (optional)<input
                                :value="hours(employeeEdit.weeklyTargetMinutes)"
                                @input="
                                    employeeEdit.weeklyTargetMinutes =
                                        hoursInput($event)
                                "
                                type="number"
                                step="0.01"
                                min="0" /></label
                        ><label
                            >Max. Folgetage<input
                                :value="
                                    employeeEdit.constraints.maxConsecutiveDays
                                "
                                @input="
                                    employeeEdit.constraints.maxConsecutiveDays =
                                        nullableInput($event)
                                "
                                type="number"
                                min="1"
                                placeholder="keine zusätzliche Grenze" /></label
                        ><label
                            >Max. Tage/Woche<input
                                :value="employeeEdit.constraints.maxDaysPerWeek"
                                @input="
                                    employeeEdit.constraints.maxDaysPerWeek =
                                        nullableInput($event)
                                "
                                type="number"
                                min="1"
                                placeholder="keine zusätzliche Grenze" /></label
                        ><label
                            >Max. Stunden/Woche<input
                                :value="
                                    hours(
                                        employeeEdit.constraints
                                            .maxMinutesPerWeek,
                                    )
                                "
                                @input="
                                    employeeEdit.constraints.maxMinutesPerWeek =
                                        hoursInput($event)
                                "
                                type="number"
                                step="0.01"
                                min="1"
                                placeholder="keine zusätzliche Grenze" /></label
                        ><label class="check"
                            ><input
                                v-model="employeeEdit.active"
                                type="checkbox"
                            />
                            Aktiv</label
                        ><label
                            >Rollen<select
                                v-model="employeeEdit.roleIds"
                                multiple
                            >
                                <option
                                    v-for="role in state.roles"
                                    :key="role.id"
                                    :value="role.id"
                                >
                                    {{ role.name }}
                                </option>
                            </select></label
                        >
                        <div class="absence-editor">
                            <p class="field-label">Wochenendrhythmus</p>
                            <label>Freier Samstag (optional)
                                <input type="date" :value="employeeEdit.offWeekendAnchor"
                                    @input="employeeEdit.offWeekendAnchor = ($event.target as HTMLInputElement).value || null" />
                            </label>
                            <button v-if="employeeEdit.offWeekendAnchor" type="button" class="button secondary"
                                @click="employeeEdit.offWeekendAnchor = null">Rhythmus entfernen</button>
                            <p class="muted">
                                Wähle einen Samstag, an dem die Person frei hat. Dieser Samstag und sein Sonntag
                                bleiben im Zweiwochenrhythmus frei. Das andere Wochenende wird nicht automatisch belegt.
                            </p>
                            <p v-if="employeeEdit.offWeekendAnchor && new Date(employeeEdit.offWeekendAnchor + 'T00:00:00Z').getUTCDay() !== 6" role="alert">
                                Bitte einen Samstag auswählen.
                            </p>
                            <p v-else-if="weekendsOff.length" class="muted">
                                Frei im gewählten Monat: {{ weekendsOff.map((date) => date.slice(8)).join(", ") }}.
                            </p>
                        </div>
                        <div class="absence-editor">
                            <p class="field-label">Dienstfrei und Urlaub</p>
                            <div class="absence-fields">
                                <label><span id="absence-kind-label">Art</span>
                                    <select v-model="absenceKind" aria-labelledby="absence-kind-label">
                                        <option value="dayOff">Dienstfrei</option>
                                        <option value="vacation">Urlaub</option>
                                    </select>
                                </label>
                                <label>Erster Tag<input v-model="absenceDate" type="date" /></label>
                                <label v-if="!replacingDate">Letzter Tag (optional)<input v-model="absenceUntil" type="date" /></label>
                                <label v-if="absenceKind === 'vacation'">Gutschrift je Tag (Minuten)
                                    <input type="number" min="0" max="1440" step="1" placeholder="Offen"
                                        :value="vacationCredit" @input="vacationCredit = nullableInput($event)" />
                                </label>
                            </div>
                            <p class="muted">
                                Beide Arten sperren den Dienst. Ein Zeitraum gilt für alle Kalendertage, auch am Wochenende.
                                Bei Urlaub bedeutet ein leeres Feld „offen“; 0 bestätigt, dass keine Stunden gutgeschrieben werden.
                            </p>
                            <p v-if="absenceError" role="alert">{{ absenceError }}</p>
                            <button type="button" class="button secondary" :disabled="!absenceDate" @click="addAbsence">
                                {{ replacingDate ? "Änderung übernehmen" : "Abwesenheit hinzufügen" }}
                            </button>
                            <button v-if="replacingDate" type="button" class="button secondary" @click="resetAbsence">Abbrechen</button>
                            <ul v-if="employeeEdit.absences.length || employeeEdit.unavailableDates.length">
                                <li v-for="entry in employeeEdit.absences" :key="'typed:' + entry.date">
                                    {{ entry.date.split("-").reverse().join(".") }} · {{ absenceLabel[entry.kind] }}
                                    <template v-if="entry.kind === 'vacation'">
                                        · {{ entry.creditMinutes === null ? "Gutschrift offen" : entry.creditMinutes + " Min. Gutschrift" }}
                                    </template>
                                    <button type="button" :aria-label="`Abwesenheit am ${entry.date} bearbeiten`" @click="editAbsence(entry)">Bearbeiten</button>
                                    <button type="button" :aria-label="`Abwesenheit am ${entry.date} entfernen`"
                                        @click="removeAbsence(entry.date)">Entfernen</button>
                                </li>
                                <li v-for="date in employeeEdit.unavailableDates.filter((date) => !employeeEdit?.absences.some((entry) => entry.date === date))" :key="date">
                                    {{ date.split("-").reverse().join(".") }} · Abwesenheit (ohne Art)
                                    <button type="button" :aria-label="`Abwesenheit am ${date} klassifizieren`" @click="resetAbsence(); absenceDate = date">Art wählen</button>
                                    <button type="button" :aria-label="`Abwesenheit am ${date} entfernen`"
                                        @click="employeeEdit.unavailableDates = employeeEdit.unavailableDates.filter((item) => item !== date)">Entfernen</button>
                                </li>
                            </ul>
                        </div>
                    </div>
                    <p class="field-label">Erlaubte Wochentage</p>
                    <div class="weekday-row">
                        <label v-for="day in 7" :key="day" class="check"
                            ><input
                                v-model="
                                    employeeEdit.constraints.allowedWeekdays
                                "
                                type="checkbox"
                                :value="day"
                            />{{
                                ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][
                                    day - 1
                                ]
                            }}</label
                        >
                    </div>
                    <div class="button-row">
                        <button
                            class="button primary"
                            type="button"
                            @click="upsertEmployee(employeeEdit)"
                        >
                            Speichern</button
                        ><button
                            class="button secondary"
                            type="button"
                            @click="employeeEdit = null"
                        >
                            Abbrechen
                        </button>
                    </div>
                </div>
            </section>
            <section v-else-if="tab === 'roles'" class="content">
                <div class="section-heading">
                    <div>
                        <p class="eyebrow">Qualifikationen</p>
                        <h1>Rollen</h1>
                    </div>
                    <button
                        class="button primary"
                        type="button"
                        @click="newRole"
                    >
                        + Rolle
                    </button>
                </div>
                <div class="card-grid">
                    <article
                        v-for="role in state.roles"
                        :key="role.id"
                        class="entity-card"
                    >
                        <div>
                            <h2>{{ role.name || "Ohne Namen" }}</h2>
                            <p>
                                {{ role.constraints.allowedWeekdays.length }}
                                erlaubte Wochentage
                            </p>
                        </div>
                        <div class="button-row">
                            <button
                                class="button secondary"
                                type="button"
                                @click="roleEdit = clone(role)"
                            >
                                Bearbeiten</button
                            ><button
                                class="button danger"
                                type="button"
                                @click="deleteRole(role)"
                            >
                                Löschen
                            </button>
                        </div>
                    </article>
                </div>
                <div v-if="roleEdit" class="editor-card">
                    <h2>Rolle</h2>
                    <label>Name<input v-model="roleEdit.name" /></label>
                    <div class="form-grid">
                        <label
                            >Max. Folgetage<input
                                :value="roleEdit.constraints.maxConsecutiveDays"
                                @input="
                                    roleEdit.constraints.maxConsecutiveDays =
                                        nullableInput($event)
                                "
                                type="number"
                                min="1"
                                placeholder="keine zusätzliche Grenze" /></label
                        ><label
                            >Max. Tage/Woche<input
                                :value="roleEdit.constraints.maxDaysPerWeek"
                                @input="
                                    roleEdit.constraints.maxDaysPerWeek =
                                        nullableInput($event)
                                "
                                type="number"
                                min="1"
                                placeholder="keine zusätzliche Grenze" /></label
                        ><label
                            >Max. Stunden/Woche<input
                                :value="
                                    hours(
                                        roleEdit.constraints.maxMinutesPerWeek,
                                    )
                                "
                                @input="
                                    roleEdit.constraints.maxMinutesPerWeek =
                                        hoursInput($event)
                                "
                                type="number"
                                step="0.01"
                                min="1"
                                placeholder="keine zusätzliche Grenze"
                        /></label>
                    </div>
                    <p class="field-label">Erlaubte Wochentage</p>
                    <div class="weekday-row">
                        <label v-for="day in 7" :key="day" class="check"
                            ><input
                                v-model="roleEdit.constraints.allowedWeekdays"
                                type="checkbox"
                                :value="day"
                            />{{
                                ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][
                                    day - 1
                                ]
                            }}</label
                        >
                    </div>
                    <div class="button-row">
                        <button
                            class="button primary"
                            type="button"
                            @click="upsertRole(roleEdit)"
                        >
                            Speichern</button
                        ><button
                            class="button secondary"
                            type="button"
                            @click="roleEdit = null"
                        >
                            Abbrechen
                        </button>
                    </div>
                </div>
            </section>
            <section v-else-if="tab === 'shifts'" class="content">
                <div class="section-heading">
                    <div>
                        <p class="eyebrow">Arbeitszeiten</p>
                        <h1>Schichten</h1>
                    </div>
                    <button
                        class="button primary"
                        type="button"
                        @click="newShift"
                    >
                        + Schicht
                    </button>
                </div>
                <div class="card-grid">
                    <article
                        v-for="shift in state.shifts"
                        :key="shift.id"
                        class="entity-card"
                    >
                        <div>
                            <h2>
                                <span class="code">{{ shift.code }}</span>
                                {{ shift.name }}
                            </h2>
                            <p>
                                {{ shift.planRow }} · {{ shift.start }}–{{
                                    shift.end
                                }}
                                · Pause {{ shift.breakMinutes }} Min. ·
                                {{
                                    shift.allRoles
                                        ? "Alle Rollen"
                                        : "Erlaubte Rollen: " +
                                          shift.roleIds
                                              .map((id) => roleById(id)?.name)
                                              .join(", ")
                                }}
                            </p>
                            <p v-if="shift.companionShiftIds.length">
                                Immer gemeinsam:
                                {{
                                    shift.companionShiftIds
                                        .map(
                                            (id) =>
                                                state.shifts.find(
                                                    (item) => item.id === id,
                                                )?.code,
                                        )
                                        .join(", ")
                                }}
                            </p>
                        </div>
                        <div class="button-row">
                            <button
                                class="button secondary"
                                type="button"
                                @click="shiftEdit = clone(shift)"
                            >
                                Bearbeiten</button
                            ><button
                                class="button danger"
                                type="button"
                                @click="deleteShift(shift)"
                            >
                                Löschen
                            </button>
                        </div>
                    </article>
                </div>
                <div v-if="shiftEdit" class="editor-card">
                    <h2>Schicht und Regeln</h2>
                    <p class="muted">
                        Gleiche Planzeilen-Namen bilden einen Bereich pro
                        Person. Beliebig viele Bereiche sind möglich. Gemeinsam
                        verknüpfte Schichten werden immer für dieselbe Person am
                        selben Tag geplant. Beim manuellen Hinzufügen und
                        Entfernen wird die ganze Kombination bearbeitet.
                        Rollenfreigaben, Ruhezeiten und Zeitgrenzen gelten
                        weiterhin.
                    </p>
                    <div class="form-grid">
                        <label
                            >Planzeile / Bereich<input
                                v-model="shiftEdit.planRow"
                                placeholder="Operativ, Verwaltung, ..." /></label
                        ><label
                            >Immer gemeinsam mit<select
                                v-model="shiftEdit.companionShiftIds"
                                multiple
                            >
                                <option
                                    v-for="other in state.shifts.filter(
                                        (item) => item.id !== shiftEdit?.id,
                                    )"
                                    :key="other.id"
                                    :value="other.id"
                                >
                                    {{ other.code }} - {{ other.name }}
                                </option>
                            </select></label
                        ><label>Kürzel<input v-model="shiftEdit.code" /></label
                        ><label>Name<input v-model="shiftEdit.name" /></label
                        ><label
                            >Beginn<input
                                v-model="shiftEdit.start"
                                type="time" /></label
                        ><label
                            >Ende<input
                                v-model="shiftEdit.end"
                                type="time" /></label
                        ><label
                            >Pause (Min.)<input
                                v-model.number="shiftEdit.breakMinutes"
                                type="number"
                                min="0"
                        /></label>
                    </div>
                    <fieldset class="shift-permissions">
                        <legend>Rollenfreigabe</legend>
                        <label class="permission-toggle">
                            <input
                                v-model="shiftEdit.allRoles"
                                type="checkbox"
                            />
                            Für alle Rollen freigeben
                        </label>
                        <p
                            v-if="shiftEdit.allRoles"
                            class="muted permission-hint"
                        >
                            Alle Mitarbeitenden dürfen diese Schicht übernehmen,
                            sofern ihre weiteren Regeln es erlauben.
                        </p>
                        <template v-else>
                            <p class="muted permission-hint">
                                Mindestens eine Rolle auswählen. Eine passende
                                Rolle genügt; bei Kombinationen muss jede
                                Partnerschicht freigegeben sein.
                            </p>
                            <div class="permission-options">
                                <label
                                    v-for="role in state.roles"
                                    :key="role.id"
                                    class="permission-option"
                                >
                                    <input
                                        v-model="shiftEdit.roleIds"
                                        type="checkbox"
                                        :value="role.id"
                                    />
                                    <span>{{ role.name }}</span>
                                </label>
                            </div>
                        </template>
                    </fieldset>
                    <div class="button-row">
                        <button
                            class="button primary"
                            type="button"
                            @click="upsertShift(shiftEdit)"
                        >
                            Speichern</button
                        ><button
                            class="button secondary"
                            type="button"
                            @click="shiftEdit = null"
                        >
                            Abbrechen
                        </button>
                    </div>
                </div>
            </section>
            <section v-else class="content">
                <div class="section-heading">
                    <div>
                        <p class="eyebrow">Abdeckung</p>
                        <h1>Regelmatrix</h1>
                        <p class="muted">
                            Wochenregeln beziehen sich nur auf die sichtbaren
                            ISO-Wochentage dieses Monats.
                        </p>
                    </div>
                    <button
                        class="button primary"
                        type="button"
                        @click="newRule"
                    >
                        + Regel
                    </button>
                </div>
                <details class="settings-card review-credits">
                    <summary>Beispiel: 2+1 Küchenplätze einrichten</summary>
                    <ol>
                        <li>Lege unter „Rollen“ und „Schichten“ fest, wer welche Einsätze übernehmen darf.
                            Erlaube Ersatzschichten nur für entsprechend freigegebene Personen.</li>
                        <li>Lege zwei aktive Regeln für „Tag“ und „Mitarbeitende“ an.
                            Setze Minimum 2 für den ersten Einsatztyp und Minimum 1 für den zweiten.
                            Wähle je Regel die passenden Rollen und Schichten. Zusätzliche Kräfte,
                            etwa Auszubildende, dürfen die Filter für Mindestplätze nicht erfüllen.</li>
                        <li>Gib beiden Regeln dasselbe Kürzel unter „Besetzungsgruppe“.
                            Damit müssen drei verschiedene Personen die Plätze füllen.
                            Lass das Maximum leer, wenn zusätzliche Besetzung möglich sein soll.</li>
                        <li>Wähle für eine tägliche Pflicht alle sieben Wochentage und lass „Konkrete Daten“ leer.
                            So gelten die Regeln auch am Wochenende und an Feiertagen,
                            unabhängig von Ausnahmen beim Monatssoll.</li>
                        <li>Optimiere den Entwurf und prüfe „Tagesbesetzung“ und „Konflikte und Prüfhinweise“
                            im Dienstplan.</li>
                    </ol>
                    <p class="muted">Zum Beispiel zwei lange und ein kurzer Frühdienst, wenn das zu eurem Betrieb passt.
                        Ein zusätzlicher Spätdienst braucht dann eine separate Regel. Das Beispiel ändert keine Einstellungen.</p>
                </details>
                <ConstraintRuleList
                    :rules="state.rules"
                    :roles="state.roles"
                    :shifts="state.shifts"
                    @edit="editRule"
                    @remove="deleteRule"
                />
                <div class="template-row">
                    <button
                        class="button secondary"
                        type="button"
                        @click="template('exact')"
                    >
                        Vorlage: täglich exakt 3 Personen</button
                    ><button
                        class="button secondary"
                        type="button"
                        @click="template('role')"
                    >
                        Vorlage: täglich mindestens 1 Rolle</button
                    ><button
                        class="button secondary"
                        type="button"
                        @click="template('management')"
                    >
                        Vorlage: wöchentlich 2 Management-Schichten
                    </button>
                </div>
                <div v-if="ruleEdit" class="editor-card">
                    <h2>Regel</h2>
                    <p class="muted">
                        Rollen und Schichten innerhalb eines Filters gelten als
                        ODER; mehrere Regeln gelten gemeinsam. Leere Filter
                        bedeuten alle. Exakte Mengen: Minimum = Maximum. Bei der
                        Verwaltungsvorlage bitte Rolle und Schicht auswählen.
                    </p>
                    <div class="form-grid">
                        <label>Name<input v-model="ruleEdit.name" /></label
                        ><label
                            >Zeitraum<select v-model="ruleEdit.scope">
                                <option value="day">Tag</option>
                                <option value="week">Woche (ISO)</option>
                                <option value="month">Monat</option>
                            </select></label
                        ><label
                            >Messgröße<select v-model="ruleEdit.metric">
                                <option value="employees">Mitarbeitende</option>
                                <option value="assignments">Zuweisungen</option>
                            </select></label
                        ><label
                            >Minimum (optional)<input
                                :value="ruleEdit.min"
                                @input="ruleEdit.min = nullableInput($event)"
                                type="number"
                                min="0" /></label
                        ><label
                            >Maximum (optional)<input
                                :value="ruleEdit.max"
                                @input="ruleEdit.max = nullableInput($event)"
                                type="number"
                                min="0" /></label
                        ><label
                            >Konkrete Daten (optional, YYYY-MM-DD mit
                            Komma)<input
                                :value="ruleEdit.dates.join(', ')"
                                @input="
                                    ruleEdit.dates = (
                                        $event.target as HTMLInputElement
                                    ).value
                                        .split(',')
                                        .map((item) => item.trim())
                                        .filter(Boolean)
                                " /></label
                        ><label class="check"
                            ><input
                                v-model="ruleEdit.enabled"
                                type="checkbox"
                            />
                            Aktiv</label
                        ><label
                            >Rollenfilter<select
                                v-model="ruleEdit.roleIds"
                                multiple
                            >
                                <option
                                    v-for="role in state.roles"
                                    :key="role.id"
                                    :value="role.id"
                                >
                                    {{ role.name }}
                                </option>
                            </select></label
                        ><label
                            >Schichtfilter<select
                                v-model="ruleEdit.shiftIds"
                                multiple
                            >
                                <option
                                    v-for="shift in state.shifts"
                                    :key="shift.id"
                                    :value="shift.id"
                                >
                                    {{ shift.code }} – {{ shift.name }}
                                </option>
                            </select></label
                        >
                    </div>
                    <div class="weekday-row">
                        <label v-for="day in 7" :key="day" class="check"
                            ><input
                                v-model="ruleEdit.weekdays"
                                type="checkbox"
                                :value="day"
                            />{{
                                ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"][
                                    day - 1
                                ]
                            }}</label
                        >
                    </div>
                    <label v-if="(ruleEdit.scope === 'day' && ruleEdit.metric === 'employees') || ruleEdit.staffingGroup !== null">
                        <span id="staffing-group-label">Besetzungsgruppe (optional)</span>
                        <input
                            :value="ruleEdit.staffingGroup ?? ''"
                            list="staffing-groups"
                            maxlength="40"
                            placeholder="z. B. kueche"
                            aria-labelledby="staffing-group-label"
                            aria-describedby="staffing-group-help"
                            @input="ruleEdit.staffingGroup = ($event.target as HTMLInputElement).value.trim().toLowerCase() || null"
                        />
                        <datalist id="staffing-groups">
                            <option v-for="name in [...new Set(state.rules.map(r => r.staffingGroup).filter(name => name !== null))]"
                                    :key="name" :value="name" />
                        </datalist>
                        <small id="staffing-group-help" class="muted">
                            Gleiches Kürzel: Jede Person füllt pro Tag nur einen Mindestplatz.
                            Rolle und Schicht auswählen; ein gesetztes Maximum zählt weiterhin alle passenden Personen.
                        </small>
                    </label>
                    <div class="button-row">
                        <button
                            class="button primary"
                            type="button"
                            @click="upsertRule(ruleEdit)"
                        >
                            Speichern</button
                        ><button
                            class="button secondary"
                            type="button"
                            @click="ruleEdit = null"
                        >
                            Abbrechen
                        </button>
                    </div>
                </div>
            </section>
        </fieldset>
    </main>
</template>
