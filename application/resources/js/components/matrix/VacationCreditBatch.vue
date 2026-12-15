<script setup lang="ts">
import { computed, ref, watch } from "vue";

const props = defineProps<{ name: string; dates: string[]; busy: boolean }>();
const emit = defineEmits<{ confirm: [dates: string[], minutes: number] }>();
const checked = ref<string[]>([]);
const minutes = ref<number | "">("");
const chosen = computed(() => props.dates.filter(date => checked.value.includes(date)));
watch(() => props.dates, () => {
    checked.value = [...chosen.value];
    if (!checked.value.length) minutes.value = "";
});
const validMinutes = computed(() => typeof minutes.value === "number" &&
    Number.isInteger(minutes.value) && minutes.value >= 0 && minutes.value <= 1440);
const total = computed(() => typeof minutes.value === "number" ? minutes.value * chosen.value.length : 0);
const displayDate = (date: string) => date.split("-").reverse().join(".");
function submit() {
    if (props.busy || !chosen.value.length || !validMinutes.value || typeof minutes.value !== "number") return;
    emit("confirm", [...chosen.value], minutes.value);
}
</script>

<template>
    <details class="vacation-batch">
        <summary>Mehrere Urlaubstage auf einmal bestätigen</summary>
        <p class="muted">Nur auswählen, wenn für diese Tage dieselbe Gutschrift gilt. Es wird nichts vorgeschlagen.</p>
        <form @submit.prevent="submit">
            <fieldset :disabled="busy">
                <legend>Offene Urlaubstage für {{ name }}</legend>
                <div class="vacation-batch-actions">
                    <button class="button secondary" type="button" @click="checked = [...dates]"
                        :disabled="chosen.length === dates.length">Alle offenen Tage auswählen</button>
                    <button class="button secondary" type="button" @click="checked = []"
                        :disabled="!chosen.length">Auswahl aufheben</button>
                </div>
                <div class="vacation-batch-days">
                    <label v-for="date in dates" :key="date">
                        <input type="checkbox" v-model="checked" :value="date" />
                        {{ displayDate(date) }}
                    </label>
                </div>
                <div class="vacation-batch-actions">
                    <label>Gutschrift je ausgewähltem Tag (Minuten)
                        <input v-model.number="minutes" type="number" min="0" max="1440" step="1" required />
                    </label>
                    <button class="button secondary" type="submit" :disabled="!chosen.length || !validMinutes">
                        Auswahl bestätigen ({{ chosen.length }})
                    </button>
                </div>
                <p class="muted" aria-live="polite">
                    {{ chosen.length }} ausgewählt<template v-if="chosen.length && validMinutes"> · {{ total }} Minuten gesamt</template>
                </p>
            </fieldset>
        </form>
    </details>
</template>
