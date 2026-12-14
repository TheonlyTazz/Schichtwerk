<script setup lang="ts">
import { computed, ref } from "vue";
import type { LeaveRequest, PlannerState } from "../../domain/types";
import { daysInMonth } from "../../domain/constraints";
import { requestDates } from "../../domain/leave";

const props = defineProps<{ state: PlannerState }>();
const emit = defineEmits<{
    create: [
        request: Pick<
            LeaveRequest,
            "employeeId" | "kind" | "startDate" | "endDate"
        >,
    ];
    status: [id: string, status: LeaveRequest["status"]];
}>();
const employeeId = ref("");
const kind = ref<LeaveRequest["kind"]>("vacation");
const startDate = ref("");
const endDate = ref("");
const filter = ref<"all" | LeaveRequest["status"]>("all");
const labels = {
    pending: "Offen",
    approved: "Genehmigt",
    rejected: "Abgelehnt",
};
const dates = computed(() => daysInMonth(props.state.month));
const listed = computed(() =>
    props.state.leaveRequests
        .filter(
            (item) => filter.value === "all" || item.status === filter.value,
        )
        .sort(
            (a, b) =>
                a.startDate.localeCompare(b.startDate) ||
                a.id.localeCompare(b.id),
        ),
);
const calendar = computed(() => {
    const result = new Map<string, LeaveRequest[]>();
    for (const item of props.state.leaveRequests) {
        if (item.status === "rejected") continue;
        for (const date of requestDates(item.startDate, item.endDate)) {
            if (!date.startsWith(`${props.state.month}-`)) continue;
            const key = JSON.stringify([item.employeeId, date]);
            const entries = result.get(key) ?? [];
            entries.push(item);
            result.set(key, entries);
        }
    }
    return result;
});
function cell(employee: string, date: string): LeaveRequest[] {
    return calendar.value.get(JSON.stringify([employee, date])) ?? [];
}
function codes(employee: string, date: string, manual: boolean): string {
    const entries = cell(employee, date).map(
        (item) =>
            `${item.kind === "vacation" ? "U" : "W"}${item.status === "pending" ? "?" : ""}`,
    );
    if (manual) entries.push("A");
    return [...new Set(entries)].join(" / ");
}
const displayDate = (date: string): string =>
    date.split("-").reverse().join(".");
function conflicts(item: LeaveRequest): number {
    if (item.status !== "approved") return 0;
    return props.state.assignments.filter(
        (assignment) =>
            assignment.employeeId === item.employeeId &&
            assignment.date >= item.startDate &&
            assignment.date <= item.endDate,
    ).length;
}
function submit(): void {
    emit("create", {
        employeeId: employeeId.value,
        kind: kind.value,
        startDate: startDate.value,
        endDate: endDate.value,
    });
}
</script>

<template>
    <div class="section-heading">
        <div>
            <p class="eyebrow">Verfügbarkeit</p>
            <h1>Urlaub & Wunschfrei</h1>
            <p class="muted">
                Anfragen sammeln, prüfen und freigeben. Nur genehmigte Tage
                sperren die Planung.
            </p>
        </div>
    </div>
    <div class="leave-intro">
        <p>
            Offene Wünsche sind noch keine Sperre. Genehmigte Anfragen gelten
            zusätzlich zu den Abwesenheitstagen im Mitarbeiterprofil.
        </p>
        <p>
            Bestehende Dienste werden nicht gelöscht oder entsperrt.
            Überschneidungen bleiben als Konflikt sichtbar. Urlaubskonto und
            Stundengutschriften sind noch nicht hinterlegt.
        </p>
    </div>
    <form class="editor-card" @submit.prevent="submit">
        <h2>Neue Anfrage</h2>
        <div class="form-grid">
            <label
                >Person<select v-model="employeeId" required>
                    <option disabled value="">Person auswählen</option>
                    <option
                        v-for="person in state.employees"
                        :key="person.id"
                        :value="person.id"
                    >
                        {{ person.name }}
                    </option>
                </select></label
            >
            <label
                >Anfrageart<select v-model="kind">
                    <option value="vacation">Urlaub</option>
                    <option value="day_off">Wunschfrei</option>
                </select></label
            >
            <label>Von<input v-model="startDate" type="date" required /></label>
            <label
                >Bis einschließlich<input
                    v-model="endDate"
                    type="date"
                    :min="startDate"
                    required
            /></label>
        </div>
        <button
            class="button primary"
            type="submit"
            :disabled="!state.employees.length"
        >
            Anfrage erfassen
        </button>
        <p v-if="!state.employees.length" class="muted">
            Zuerst eine Person unter Mitarbeitende anlegen.
        </p>
    </form>
    <div class="settings-card">
        <h2>Abwesenheitsübersicht · {{ state.month }}</h2>
        <p class="muted">
            U = Urlaub · W = Wunschfrei · ? = offen · A = Abwesenheit aus dem
            Mitarbeiterprofil. Angaben sind Kalendertage, keine
            Urlaubskonto-Buchungen.
        </p>
        <div class="matrix-scroll">
            <table class="assignment-grid leave-grid">
                <thead>
                    <tr>
                        <th class="employee-column">Mitarbeitende</th>
                        <th v-for="date in dates" :key="date">
                            {{ date.slice(8) }}
                        </th>
                    </tr>
                </thead>
                <tbody>
                    <tr v-for="person in state.employees" :key="person.id">
                        <th class="employee-column">{{ person.name }}</th>
                        <td
                            v-for="date in dates"
                            :key="date"
                            :class="{
                                'leave-approved':
                                    cell(person.id, date).some(
                                        (item) => item.status === 'approved',
                                    ) || person.unavailableDates.includes(date),
                                'leave-pending': cell(person.id, date).some(
                                    (item) => item.status === 'pending',
                                ),
                            }"
                        >
                            {{
                                codes(
                                    person.id,
                                    date,
                                    person.unavailableDates.includes(date),
                                )
                            }}
                        </td>
                    </tr>
                    <tr v-if="!state.employees.length">
                        <td :colspan="dates.length + 1">
                            Noch keine Mitarbeitenden angelegt.
                        </td>
                    </tr>
                </tbody>
            </table>
        </div>
    </div>
    <div class="settings-card">
        <div class="section-heading">
            <h2>Anfragen</h2>
            <label class="leave-status-filter"
                >Statusfilter<select v-model="filter">
                    <option value="all">Alle</option>
                    <option value="pending">Offen</option>
                    <option value="approved">Genehmigt</option>
                    <option value="rejected">Abgelehnt</option>
                </select></label
            >
        </div>
        <p v-if="!listed.length" class="muted">
            Keine Anfragen für diesen Filter.
        </p>
        <article v-for="item in listed" :key="item.id" class="leave-request">
            <div>
                <h3>
                    {{
                        state.employees.find(
                            (person) => person.id === item.employeeId,
                        )?.name
                    }}
                    · {{ item.kind === "vacation" ? "Urlaub" : "Wunschfrei" }}
                </h3>
                <p>
                    {{ displayDate(item.startDate) }} –
                    {{ displayDate(item.endDate) }} ·
                    <span class="leave-status" :class="item.status">{{
                        labels[item.status]
                    }}</span>
                </p>
                <p v-if="conflicts(item)" class="leave-conflict">
                    {{ conflicts(item) }} bestehende Einsätze überschneiden sich
                    mit dieser Abwesenheit. Bitte im Dienstplan prüfen.
                </p>
            </div>
            <div class="button-row">
                <button
                    v-if="item.status !== 'approved'"
                    class="button primary"
                    type="button"
                    @click="emit('status', item.id, 'approved')"
                >
                    Genehmigen</button
                ><button
                    v-if="item.status !== 'rejected'"
                    class="button secondary"
                    type="button"
                    @click="emit('status', item.id, 'rejected')"
                >
                    {{
                        item.status === "approved"
                            ? "Genehmigung aufheben"
                            : "Ablehnen"
                    }}
                </button>
            </div>
        </article>
    </div>
</template>
