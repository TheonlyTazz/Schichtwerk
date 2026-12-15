<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import ActualTimeCalculator from "./ActualTimeCalculator.vue";
import { actualDuration, monthActualWork, parseActualDuration, plannedDaysWithoutActual } from "../../domain/actualWork";
import type { ActualWork, Assignment, Employee } from "../../domain/types";

const props = defineProps<{
    month: string;
    dates: string[];
    employees: Employee[];
    records: ActualWork[];
    assignments: Assignment[];
}>();
const emit = defineEmits<{
    save: [employeeId: string, date: string, minutes: number | null];
}>();
const employeeId = ref("");
const day = ref("");
const duration = ref("");
const durationInput = ref<HTMLInputElement | null>(null);
const error = ref("");
const advanceNotice = ref("");
const reviewEnd = ref("");
const reviewEndInput = ref<HTMLInputElement | null>(null);
const exportError = ref("");
const exportBusy = ref(false);
const person = computed(() => props.employees.find((employee) => employee.id === employeeId.value));

const entries = computed(() => monthActualWork(props.records, employeeId.value, props.month));
const allReviewDates = computed(() => plannedDaysWithoutActual(
    props.assignments, props.records, employeeId.value, props.month,
));
const invalidReviewEnd = computed(() => Boolean(reviewEnd.value) && !props.dates.includes(reviewEnd.value));
const reviewDates = computed(() => invalidReviewEnd.value ? [] : reviewEnd.value
    ? allReviewDates.value.filter((date) => date <= reviewEnd.value)
    : allReviewDates.value);
const selected = computed(() => entries.value.find((entry) => entry.date === day.value));
const nextOpenDay = computed(() => reviewDates.value.includes(day.value)
    ? reviewDates.value.find((date) => date > day.value)
    : undefined);
const total = computed(() => entries.value.reduce((sum, entry) => sum + entry.minutes, 0));
const dateLabel = (date: string) => date.split("-").reverse().join(".");
watch(() => props.employees, (employees) => {
    if (!employees.some((person) => person.id === employeeId.value))
        employeeId.value = employees.find((person) => person.active)?.id ?? employees[0]?.id ?? "";
}, { immediate: true });
watch(() => props.dates, (dates) => {
    if (!dates.includes(day.value)) day.value = dates[0] ?? "";
}, { immediate: true });
watch(() => props.month, () => { reviewEnd.value = ""; });
watch(reviewEnd, () => { advanceNotice.value = ""; });
watch([employeeId, day, selected], () => {
    duration.value = selected.value ? actualDuration(selected.value.minutes) : "";
    error.value = "";
    advanceNotice.value = "";
}, { immediate: true });

function clearReviewEnd(): void {
    reviewEnd.value = "";
    reviewEndInput.value?.focus();
}

async function editDay(date: string): Promise<void> {
    day.value = date;
    await nextTick();
    durationInput.value?.focus();
}

async function useCalculatedDuration(minutes: number): Promise<void> {
    duration.value = actualDuration(minutes);
    error.value = "";
    await nextTick();
    durationInput.value?.focus();
}
async function exportActualPdf(): Promise<void> {
    if (exportBusy.value || !person.value) return;
    const { id, name } = person.value;
    const month = props.month;
    const records = entries.value.map((entry) => ({ ...entry }));
    exportError.value = "";
    exportBusy.value = true;
    try {
        const [{ buildActualWorkPdf }, { downloadPdf }] = await Promise.all([
            import("../../domain/actualWorkPdf"), import("../../services/downloadPdf"),
        ]);
        await downloadPdf(buildActualWorkPdf(month, { id, name }, records, new Date()),
            `Schichtwerk-Ist-Stundenzettel-${month}.pdf`);
    } catch {
        exportError.value = "Ist-Stundenzettel konnte nicht erstellt werden. Bitte erneut versuchen.";
    } finally {
        exportBusy.value = false;
    }
}

async function save(advance = false): Promise<void> {
    const minutes = parseActualDuration(duration.value);
    if (minutes === null) {
        error.value = "Bitte eine Dauer von 0:00 bis 24:00 eingeben, z. B. 7:30.";
        return;
    }
    error.value = "";
    const next = advance ? nextOpenDay.value : undefined;
    if (advance && !next) return;
    const context = { employee: employeeId.value, date: day.value, month: props.month };
    emit("save", context.employee, context.date, minutes);
    if (!next) return;

    // The parent changes records only after validation and a successful browser write.
    await nextTick();
    if (context.month !== props.month || context.employee !== employeeId.value || context.date !== day.value)
        return;
    if (selected.value?.minutes !== minutes) {
        error.value = "Nicht gespeichert. Der aktuelle Tag bleibt ausgewählt.";
        return;
    }
    if (!reviewDates.value.includes(next)) return;
    await editDay(next);
    advanceNotice.value = `Nächster offener geplanter Tag: ${dateLabel(next)}.`;
}
</script>

<template>
    <details class="settings-card review-credits">
        <summary>Ist-Arbeitszeit erfassen</summary>
        <p id="actual-help" class="muted">
            Tatsächlich gearbeitete Zeit ohne Pausen pro Person und Tag eintragen.
            Der Dienstplan und Urlaubsgutschriften bleiben getrennt. 0:00 ist eine
            bewusste Null; ein Tag ohne Eintrag ist nicht erfasst.
        </p>
        <form class="form-grid actual-form" @submit.prevent="save()">
            <div class="actual-field">
                <label for="actual-person">Person</label>
                <select id="actual-person" v-model="employeeId">
                    <option v-for="person in employees" :key="person.id" :value="person.id">
                        {{ person.name }}{{ person.active ? "" : " (inaktiv)" }}
                    </option>
                </select>
            </div>
            <div class="actual-field">
                <label for="actual-date">Datum</label>
                <select id="actual-date" v-model="day">
                    <option v-for="date in dates" :key="date" :value="date">{{ dateLabel(date) }}</option>
                </select>
            </div>
            <div class="actual-field">
                <label for="actual-duration">Arbeitszeit (Std:Min)</label>
                <input id="actual-duration" ref="durationInput" v-model="duration" type="text" placeholder="z. B. 7:30"
                    aria-describedby="actual-help" :aria-invalid="Boolean(error)" @input="error = ''" />
            </div>
            <div class="actual-actions">
                <button type="submit" class="button primary" :disabled="!employeeId || !day">Ist-Zeit speichern</button>
                <button v-if="nextOpenDay" type="button" class="button secondary"
                    @click="save(true)">Speichern und weiter</button>
                <button v-if="selected" type="button" class="button secondary"
                    @click="emit('save', employeeId, day, null)">Ist-Eintrag entfernen</button>
            </div>
        </form>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p class="muted actual-advance-status" role="status">{{ advanceNotice }}</p>
        <ActualTimeCalculator v-if="employeeId && day" :key="JSON.stringify([employeeId, day])"
            @use-duration="useCalculatedDuration" />
        <p class="muted" aria-live="polite">
            {{ entries.length
                ? `Erfasst in diesem Monat: ${actualDuration(total)} Std. · ${entries.length} ${entries.length === 1 ? "Tag" : "Tage"} mit Eintrag`
                : "Für diese Person sind noch keine Ist-Zeiten erfasst." }}
        </p>
        <details v-if="allReviewDates.length" class="actual-review">
            <summary v-if="!reviewEnd">{{ allReviewDates.length === 1 ? "1 geplanter Tag" : `${allReviewDates.length} geplante Tage` }} ohne Ist-Eintrag</summary>
            <summary v-else>Geplante Tage ohne Ist-Eintrag · {{ reviewDates.length }} von {{ allReviewDates.length }} angezeigt</summary>
            <p class="muted">Nur zur Prüfung: Ein geplanter Dienst ist kein Nachweis geleisteter Arbeit. Auch künftige Dienste können hier stehen.</p>
            <div class="actual-actions">
                <div class="actual-field">
                    <label for="actual-review-end">Offene Tage bis einschließlich</label>
                    <input id="actual-review-end" ref="reviewEndInput" v-model="reviewEnd" type="date"
                        :min="dates[0]" :max="dates.at(-1)" :aria-invalid="invalidReviewEnd"
                        aria-describedby="actual-review-end-help" />
                </div>
                <button v-if="reviewEnd" type="button" class="button secondary" @click="clearReviewEnd">Alle offenen Tage anzeigen</button>
            </div>
            <p id="actual-review-end-help" class="muted">Begrenzt nur die Prüfliste und „Speichern und weiter“. Einträge und PDF bleiben unverändert.</p>
            <p v-if="invalidReviewEnd" role="alert" class="error">Bitte ein Datum im angezeigten Monat wählen.</p>
            <p v-else-if="!reviewDates.length" class="muted">Bis einschließlich {{ dateLabel(reviewEnd) }} ist kein geplanter Tag ohne Ist-Eintrag offen.</p>
            <ul v-if="reviewDates.length" class="actual-entries" aria-label="Geplante Tage ohne Ist-Eintrag">
                <li v-for="date in reviewDates" :key="date">
                    <button type="button" class="button secondary"
                        :aria-label="`Ist-Zeit am ${dateLabel(date)} erfassen`"
                        @click="editDay(date)">{{ dateLabel(date) }}</button>
                </li>
            </ul>
        </details>
        <div class="actual-export">
            <button type="button" class="button secondary" :disabled="!person || exportBusy"
                aria-describedby="actual-export-help" @click="exportActualPdf">
                {{ exportBusy ? "PDF wird erstellt …" : "Ist-Stundenzettel als PDF" }}
            </button>
            <p id="actual-export-help" class="muted">Nur gespeicherte Ist-Zeiten für die gewählte Person und den aktuellen Monat.</p>
            <p v-if="exportError" class="error" role="alert">{{ exportError }}</p>
        </div>
        <ul v-if="entries.length" class="actual-entries" aria-label="Erfasste Tage">
            <li v-for="entry in entries" :key="entry.date">
                <button type="button" class="button secondary"
                    :aria-label="`Ist-Zeit am ${dateLabel(entry.date)} bearbeiten`"
                    @click="editDay(entry.date)">{{ dateLabel(entry.date) }} · {{ actualDuration(entry.minutes) }} Std.</button>
            </li>
        </ul>
    </details>
</template>

<style scoped>
.actual-form, .actual-actions, .actual-entries {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: .55rem;
}
.actual-field {
    display: grid;
    gap: .2rem;
    min-width: 8rem;
}
.actual-form select { max-width: 18rem; }
.actual-form input { width: 9rem; }
.actual-advance-status:empty { margin: 0; }
.actual-review { margin-block: .55rem; }
.actual-export { margin-top: .55rem; }
.actual-export p { margin: .25rem 0 0; }
.actual-entries {
    list-style: none;
    padding: 0;
    margin: .5rem 0 0;
}
</style>
