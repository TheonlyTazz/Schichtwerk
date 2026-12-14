<script setup lang="ts">
import { computed } from "vue";
import { absenceOn, absenceLabel, assignmentAbsence, isRotationOff } from "../../domain/absences";
import { employeeHourTotals } from "../../domain/hourTotals";
import type { Assignment, Employee, Shift, TargetCalendarSettings } from "../../domain/types";
import {
    allowedForEmployee,
    companionGroup,
    planningRows,
} from "../../domain/constraints";

const props = defineProps<{
    month: string;
    targetSettings: TargetCalendarSettings;
    employees: Employee[];
    shifts: Shift[];
    dates: string[];
    assignments: Assignment[];
}>();

const emit = defineEmits<{
    add: [employeeId: string, date: string, shiftId: string];
    remove: [assignmentId: string];
    toggleLock: [assignmentId: string];
}>();

const rows = computed(() =>
    props.employees.flatMap((employee) => {
        const labels = planningRows(employee, props.shifts, props.assignments);
        if (!labels.length) labels.push("Keine freigegebenen Schichten");
        const totals = employeeHourTotals(
            employee,
            props.month,
            props.shifts,
            props.assignments,
            props.targetSettings,
        );
        return labels.map((label, index) => ({
            employee,
            label,
            first: index === 0,
            span: labels.length,
            totals,
        }));
    }),
);
const displayHours = (minutes: number | null): string =>
    minutes === null
        ? "–"
        : (minutes / 60).toLocaleString("de-DE", { maximumFractionDigits: 2 });
function forCell(
    employeeId: string,
    date: string,
    label: string,
): Assignment[] {
    return props.assignments.filter(
        (item) =>
            item.employeeId === employeeId &&
            item.date === date &&
            props.shifts.some(
                (shift) => shift.id === item.shiftId && shift.planRow === label,
            ),
    );
}
function absenceText(employee: Employee, date: string): string | undefined {
    const absence = absenceOn(employee, date);
    return absence ? absenceLabel[absence.kind]
        : isRotationOff(date, employee.offWeekendAnchor) ? "Wochenende frei"
        : employee.unavailableDates.includes(date) ? "Abwesend" : undefined;
}
function available(employee: Employee, date: string, label: string): Shift[] {
    return props.shifts.filter(
        (shift) =>
            shift.planRow === label &&
            companionGroup(shift.id, props.shifts).every((item) =>
                allowedForEmployee(item, employee) && !assignmentAbsence(employee, date, item),
            ) &&
            !props.assignments.some(
                (item) =>
                    item.employeeId === employee.id &&
                    item.date === date &&
                    item.shiftId === shift.id,
            ),
    );
}
</script>

<template>
    <div class="matrix-scroll">
        <table class="assignment-grid">
            <thead>
                <tr>
                    <th class="employee-column">Mitarbeitende</th>
                    <th class="hours-column hours-target">
                        Soll<small>Std./Monat</small>
                    </th>
                    <th class="hours-column hours-planned">
                        Plan<small>Std./Monat</small>
                    </th>
                    <th class="hours-column days-off-column">
                        Dienstfrei<small>Tage</small>
                    </th>
                    <th class="hours-column hours-vacation">
                        Urlaub<small>Std. gutgeschrieben</small>
                    </th>
                    <th class="hours-column hours-difference">
                        Differenz<small>Stunden</small>
                    </th>
                    <th v-for="date in dates" :key="date">
                        {{ date.slice(8, 10)
                        }}<small>{{
                            new Date(`${date}T12:00:00`).toLocaleDateString(
                                "de-DE",
                                { weekday: "short" },
                            )
                        }}</small>
                    </th>
                </tr>
            </thead>
            <tbody>
                <tr
                    v-for="entry in rows"
                    :key="`${entry.employee.id}:${entry.label}`"
                >
                    <th class="employee-column">
                        {{ entry.employee.name }}<small>{{ entry.label }}</small
                        ><small>{{
                            entry.employee.active ? "aktiv" : "inaktiv"
                        }}</small>
                    </th>
                    <td
                        v-if="entry.first"
                        :rowspan="entry.span"
                        class="hours-column hours-target"
                    >
                        {{ displayHours(entry.totals.target) }}
                    </td>
                    <td
                        v-if="entry.first"
                        :rowspan="entry.span"
                        class="hours-column hours-planned"
                    >
                        {{ displayHours(entry.totals.planned) }}
                    </td>
                    <td v-if="entry.first" :rowspan="entry.span" class="hours-column days-off-column">
                        {{ entry.totals.daysOff }}
                    </td>
                    <td v-if="entry.first" :rowspan="entry.span" class="hours-column hours-vacation">
                        {{ displayHours(entry.totals.credited) }}
                        <small v-if="entry.totals.unconfirmedVacationDays">
                            {{ entry.totals.unconfirmedVacationDays }} offen
                        </small>
                    </td>
                    <td
                        v-if="entry.first"
                        :rowspan="entry.span"
                        class="hours-column hours-difference"
                        :class="{
                            'hours-negative':
                                entry.totals.difference !== null &&
                                entry.totals.difference < 0,
                        }"
                    >
                        {{ displayHours(entry.totals.difference) }}
                        <small v-if="entry.totals.unconfirmedVacationDays">
                            {{ entry.totals.unconfirmedVacationDays }} Urlaubstag(e) offen
                        </small>
                    </td>
                    <td
                        v-for="date in dates"
                        :key="date"
                        class="assignment-cell"
                    >
                        <div
                            v-for="assignment in forCell(
                                entry.employee.id,
                                date,
                                entry.label,
                            )"
                            :key="assignment.id"
                            class="assignment-chip"
                            :class="{ locked: assignment.locked }"
                        >
                            <span>{{
                                shifts.find(
                                    (shift) => shift.id === assignment.shiftId,
                                )?.code ?? "?"
                            }}</span>
                            <button
                                type="button"
                                title="Sperre umschalten"
                                @click="emit('toggleLock', assignment.id)"
                            >
                                {{ assignment.locked ? "🔒" : "·" }}
                            </button>
                            <button
                                type="button"
                                title="Dienst entfernen"
                                @click="emit('remove', assignment.id)"
                            >
                                ×
                            </button>
                        </div>
                        <small v-if="absenceText(entry.employee, date)" class="absence-chip">
                            {{ absenceText(entry.employee, date) }}
                        </small>
                        <select v-else
                            :disabled="!entry.employee.active"
                            aria-label="Dienst hinzufügen"
                            @change="
                                (event) => {
                                    const value = (
                                        event.target as HTMLSelectElement
                                    ).value;
                                    if (value)
                                        emit(
                                            'add',
                                            entry.employee.id,
                                            date,
                                            value,
                                        );
                                    (event.target as HTMLSelectElement).value =
                                        '';
                                }
                            "
                        >
                            <option value="">+</option>
                            <option
                                v-for="shift in available(
                                    entry.employee,
                                    date,
                                    entry.label,
                                )"
                                :key="shift.id"
                                :value="shift.id"
                            >
                                {{ shift.code }}
                            </option>
                        </select>
                    </td>
                </tr>
                <tr v-if="employees.length === 0">
                    <td :colspan="dates.length + 6" class="empty-state">
                        Noch keine Mitarbeitenden angelegt.
                    </td>
                </tr>
            </tbody>
        </table>
    </div>
</template>
