<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { actualDuration } from "../../domain/actualWork";
import { employeeHourTotals } from "../../domain/hourTotals";
import { hourReview } from "../../domain/hoursReview";
import { targetCalendarBasis } from "../../domain/targets";
import type { PlannerState } from "../../domain/types";

const props = defineProps<{ state: PlannerState }>();
const emit = defineEmits<{ jumpToDate: [date: string] }>();
const opened = ref(false);
const selected = ref("");
watch(() => props.state.employees.map(employee => employee.id), ids => {
    if (!ids.includes(selected.value)) selected.value = ids[0] ?? "";
}, { immediate: true });
const employee = computed(() => props.state.employees.find(person => person.id === selected.value));
const rows = computed(() => opened.value && employee.value
    ? hourReview(employee.value, props.state.month, props.state.shifts, props.state.assignments, props.state.actualWork)
    : []);
const totals = computed(() => opened.value && employee.value
    ? employeeHourTotals(employee.value, props.state.month, props.state.shifts, props.state.assignments, props.state.settings)
    : null);
const basis = computed(() => opened.value && employee.value
    ? targetCalendarBasis(props.state.month, props.state.settings) : null);
const dateLabel = (date: string) => date.split("-").reverse().join(".");
function trackOpen(event: Event) {
    if (event.currentTarget instanceof HTMLDetailsElement) opened.value = event.currentTarget.open;
}
</script>

<template>
    <details class="settings-card review-credits" @toggle="trackOpen">
        <summary>Stundenaufschlüsselung</summary>
        <p class="muted">Dienste zählen am Startdatum. Dauer minus Pause ergibt die Planzeit.
            Urlaubsgutschrift und erfasste Ist-Zeit werden getrennt angezeigt.</p>
        <label>Mitarbeitende
            <select v-model="selected" aria-label="Person für die Stundenaufschlüsselung">
                <option v-for="person in state.employees" :key="person.id" :value="person.id">{{ person.name }}</option>
            </select>
        </label>
        <p v-if="totals" class="ledger-totals">
            Soll: <strong>{{ totals.target === null ? "–" : actualDuration(totals.target) }}</strong>
            <span>Plan: <strong>{{ actualDuration(totals.planned) }}</strong></span>
            <span>Urlaub bestätigt: <strong>{{ actualDuration(totals.credited) }}</strong>
                <span v-if="totals.unconfirmedVacationDays"> · {{ totals.unconfirmedVacationDays }} offen</span>
            </span>
        </p>
        <div v-if="basis && employee && totals" class="target-basis" aria-label="Berechnung der Sollzeit" role="group">
            <strong>So entsteht die Sollzeit</strong>
            <p v-if="employee.weeklyTargetMinutes === null || totals.target === null">Keine Wochenstunden hinterlegt.</p>
            <template v-else>
                <p data-target-formula>
                    {{ actualDuration(employee.weeklyTargetMinutes) }} h pro Woche × {{ basis.counted }}
                    {{ basis.mode === "weekdays" ? "gezählte Tage (Mo–Fr)" : "Kalendertage" }}
                    ÷ {{ basis.divisor }} = <strong>{{ actualDuration(totals.target) }} h</strong>
                </p>
                <p class="muted">Auf ganze Minuten gerundet. Dienste und Urlaub ändern diese Berechnungsbasis nicht.</p>
                <p v-if="basis.effectiveExclusions.length" data-target-exclusions>
                    Vom Soll ausgenommene Tage: {{ basis.effectiveExclusions.map(dateLabel).join(", ") }}
                </p>
            </template>
        </div>
        <p v-if="!rows.length" class="muted">Keine Dienste, Urlaubstage oder Ist-Einträge in diesem Monat.</p>
        <div v-else class="ledger-scroll" role="region" aria-label="Tageswerte der Stundenaufschlüsselung" tabindex="0">
            <table class="ledger">
                <thead><tr><th scope="col">Datum</th><th scope="col">Planzeit</th>
                    <th scope="col">Urlaubsgutschrift</th><th scope="col">Erfasste Ist-Zeit</th></tr></thead>
                <tbody>
                    <tr v-for="day in rows" :key="day.date" :data-ledger-date="day.date">
                        <th scope="row">
                            <button class="button secondary ledger-date" type="button"
                                :aria-label="`${dateLabel(day.date)} im Dienstplan anzeigen`"
                                @click="emit('jumpToDate', day.date)">{{ dateLabel(day.date) }}</button>
                        </th>
                        <td data-ledger-plan>
                            <ul v-if="day.shifts.length">
                                <li v-for="item in day.shifts" :key="item.assignment.id">
                                    <strong>{{ item.shift.code }}</strong>
                                    {{ item.shift.start }}–{{ item.shift.end }}
                                    <span v-if="item.shift.end < item.shift.start"> (+1 Tag)</span>
                                    − {{ item.shift.breakMinutes }} Min. Pause = {{ actualDuration(item.minutes) }}
                                </li>
                            </ul>
                            <template v-else>–</template>
                        </td>
                        <td data-ledger-credit>{{ day.credit === undefined ? "–" :
                            day.credit === null ? "Offen" : actualDuration(day.credit) }}</td>
                        <td data-ledger-actual>{{ day.actual === undefined ? "Nicht erfasst" : actualDuration(day.actual) }}</td>
                    </tr>
                </tbody>
            </table>
        </div>
    </details>
</template>

<style scoped>
.ledger-totals { display: flex; flex-wrap: wrap; gap: .3rem .9rem; }
.target-basis { margin: .75rem 0; padding: .6rem .8rem; border-inline-start: 2px solid #becdc3; overflow-wrap: anywhere; }
.target-basis p { margin: .25rem 0; }
.ledger-scroll { overflow: auto; }
.ledger { width: 100%; min-width: 530px; border-collapse: collapse; text-align: left; font-size: .86rem; }
.ledger th, .ledger td { padding: .5rem; border-bottom: 1px solid #e1e7e2; vertical-align: top; }
.ledger ul { list-style: none; padding: 0; margin: 0; }
.ledger-date { white-space: nowrap; padding: .3rem .45rem; }
</style>
