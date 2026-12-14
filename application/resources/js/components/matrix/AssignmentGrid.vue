<script setup lang="ts">
import { computed } from "vue";
import type { Assignment, Employee, Shift } from "../../domain/types";
import {
    allowedForEmployee,
    companionGroup,
    planningRows,
} from "../../domain/constraints";

const props = defineProps<{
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
        if (!labels.length)
            return [{ employee, label: "Keine freigegebenen Schichten" }];
        return labels.map((label) => ({ employee, label }));
    }),
);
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
function available(employee: Employee, date: string, label: string): Shift[] {
    return props.shifts.filter(
        (shift) =>
            shift.planRow === label &&
            companionGroup(shift.id, props.shifts).every((item) =>
                allowedForEmployee(item, employee),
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
                        <select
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
                    <td :colspan="dates.length + 1" class="empty-state">
                        Noch keine Mitarbeitenden angelegt.
                    </td>
                </tr>
            </tbody>
        </table>
    </div>
</template>
