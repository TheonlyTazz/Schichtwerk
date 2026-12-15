<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { reviewWishes, wishKey } from "../../domain/wishes";
import { daysInMonth } from "../../domain/constraints";
import type { PlannerState, ShiftWish } from "../../domain/types";

const props = defineProps<{
    state: PlannerState;
    busy: boolean;
    onSaveWish: (wish: ShiftWish, update: boolean) => boolean;
}>();
const emit = defineEmits<{
    remove: [wish: ShiftWish];
    jumpToDate: [date: string];
}>();
const employee = ref("");
const date = ref("");
const type = ref<ShiftWish["kind"]>("free");
const shift = ref("");
const editing = ref<string | null>(null);
const kindInput = ref<HTMLSelectElement | null>(null);
const summary = ref<HTMLElement | null>(null);
const days = computed(() => daysInMonth(props.state.month));
const wishes = computed(() => reviewWishes(props.state));
const met = computed(() => wishes.value.filter(wish => wish.fulfilled).length);
const displayDate = (value: string) => value.split("-").reverse().join(".");
function reset() {
    editing.value = null;
    employee.value = "";
    date.value = "";
    type.value = "free";
    shift.value = "";
}
watch(wishes, (rows) => {
    if (editing.value && !rows.some(row => wishKey(row) === editing.value)) reset();
});
async function save() {
    if (props.busy || !employee.value || !days.value.includes(date.value)) return;
    if (props.onSaveWish({
        employeeId: employee.value, date: date.value, kind: type.value,
        shiftId: type.value === "work" ? shift.value || null : null,
    }, editing.value !== null)) {
        reset();
        await nextTick();
        summary.value?.focus({ preventScroll: true });
    }
}
async function edit(wish: ShiftWish) {
    editing.value = wishKey(wish);
    employee.value = wish.employeeId;
    date.value = wish.date;
    type.value = wish.kind;
    shift.value = wish.shiftId ?? "";
    await nextTick();
    kindInput.value?.focus();
}
function remove(wish: ShiftWish) {
    emit("remove", wish);
    summary.value?.focus({ preventScroll: true });
}
</script>

<template>
    <details class="settings-card review-credits shift-wishes">
        <summary ref="summary">Schichtwünsche · {{ wishes.length ? met + " von " + wishes.length + " im Entwurf erfüllt" : "keine für diesen Monat" }}</summary>
        <p class="muted">
            Wünsche sind keine Sperren. Besetzung, Vertragsziele und andere Planungsziele haben Vorrang.
            Bei gleichwertigen Plänen berücksichtigt der Optimierer möglichst viele Wünsche.
        </p>
        <form class="wish-form" @submit.prevent="save">
            <label>Person
                <select aria-label="Person" v-model="employee" :disabled="busy || editing !== null" required>
                    <option value="">Person wählen</option>
                    <option v-for="person in state.employees" :key="person.id" :value="person.id">
                        {{ person.name }}{{ person.active ? "" : " (inaktiv)" }}
                    </option>
                </select>
            </label>
            <label>Datum
                <select aria-label="Datum" v-model="date" :disabled="busy || editing !== null" required>
                    <option value="">Datum wählen</option>
                    <option v-for="day in days" :key="day" :value="day">{{ displayDate(day) }}</option>
                </select>
            </label>
            <label>Wunschart
                <select aria-label="Wunschart" ref="kindInput" v-model="type" :disabled="busy">
                    <option value="free">Wunschfrei</option>
                    <option value="work">Wunschdienst</option>
                </select>
            </label>
            <label v-if="type === 'work'">Gewünschte Schicht
                <select aria-label="Gewünschte Schicht" v-model="shift" :disabled="busy">
                    <option value="">Beliebige Schicht</option>
                    <option v-for="option in state.shifts" :key="option.id" :value="option.id">
                        {{ option.code }} · {{ option.name }}
                    </option>
                </select>
            </label>
            <button type="submit" class="button secondary" :disabled="busy || !employee || !date">
                {{ editing ? "Änderung speichern" : "Wunsch speichern" }}
            </button>
            <button v-if="editing" type="button" class="button secondary" @click="reset">Abbrechen</button>
        </form>
        <ul v-if="wishes.length" class="issue-list wishes-list">
            <li v-for="wish in wishes" :key="wishKey(wish)" class="wish-row">
                <strong>{{ displayDate(wish.date) }} · {{ wish.name }}</strong>
                <span>{{ wish.description }} <strong>· {{ wish.fulfilled ? "Erfüllt" : "Nicht erfüllt" }}</strong></span>
                <div class="wish-actions">
                    <button class="button secondary" type="button" @click="$emit('jumpToDate', wish.date)">Zum Datum</button>
                    <button class="button secondary" type="button" :disabled="busy" @click="edit(wish)">Bearbeiten</button>
                    <button class="button secondary" type="button" :disabled="busy" @click="remove(wish)">Entfernen</button>
                </div>
            </li>
        </ul>
        <p class="muted">Die Übersicht bewertet nur den aktuellen Dienstplan, keine Ist-Stunden. Wünsche werden nicht im PDF gedruckt.</p>
    </details>
</template>
