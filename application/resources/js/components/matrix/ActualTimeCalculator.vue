<script setup lang="ts">
import { computed, ref } from "vue";
import { actualDuration, actualInterval } from "../../domain/actualWork";

const emit = defineEmits<{ useDuration: [minutes: number] }>();
const start = ref("");
const end = ref("");
const pause = ref("");
const followingDay = ref(false);
const result = computed(() => actualInterval(start.value,end.value,pause.value,followingDay.value));
const errorText = computed(() => {
    switch (result.value.kind) {
        case "invalidTime": return "Bitte gültige Uhrzeiten eingeben.";
        case "invalidBreak": return "Bitte 0 bis 1.440 ganze Pausenminuten eingeben.";
        case "invalidSpan": return "Das Ende muss nach dem Beginn liegen. Bei Arbeit über Mitternacht „Ende am Folgetag“ wählen.";
        case "breakTooLong": return "Die Pause darf nicht länger sein als die Zeit zwischen Beginn und Ende.";
        default: return "";
    }
});
function useDuration() {
    if (result.value.kind === "ok") emit("useDuration",result.value.net);
}
</script>

<template>
    <details class="actual-time-calculator">
        <summary>Nettozeit berechnen</summary>
        <p class="muted">
            Tatsächliche Uhrzeiten und Pause eingeben (ohne Pause: 0). Bei mehreren Abschnitten
            oder einer Zeitumstellung die Nettozeit direkt eingeben.
        </p>
        <div class="actual-time-fields">
            <label for="actual-clock-start">Beginn</label>
            <input id="actual-clock-start" v-model="start" type="time" step="60" />
            <label for="actual-clock-end">Ende</label>
            <input id="actual-clock-end" v-model="end" type="time" step="60" />
            <label for="actual-clock-pause">Pause (Minuten)</label>
            <input id="actual-clock-pause" :value="pause" type="number" min="0" max="1440" step="1"
                @input="pause = ($event.target as HTMLInputElement).value" />
        </div>
        <label class="actual-following-day"><input v-model="followingDay" type="checkbox" /> Ende am Folgetag</label>
        <p v-if="followingDay" class="muted">Die gesamte berechnete Zeit geht ins Feld für das oben gewählte Datum.
            Falls beide Kalendertage getrennt erfasst werden sollen, die Nettozeiten einzeln eintragen.</p>
        <p v-if="errorText" class="error" role="status">{{ errorText }}</p>
        <p v-else-if="result.kind === 'ok'" role="status">
            {{ actualDuration(result.gross) }} Std. minus
            {{ actualDuration(result.pause) }} Std. Pause =
            <strong>{{ actualDuration(result.net) }} Std. netto</strong>
        </p>
        <p v-else class="muted">Beginn, Ende und Pause sind nötig.</p>
        <button type="button" class="button secondary" :disabled="result.kind !== 'ok'" @click="useDuration">
            Nettozeit ins Feld übernehmen
        </button>
        <span class="muted calculator-note">Speichern erst mit „Ist-Zeit speichern“. Die Uhrzeiten werden nicht gespeichert.</span>
    </details>
</template>

<style scoped>
.actual-time-calculator { margin-block: .6rem; padding: .55rem; border: 1px solid #d5dfd9; border-radius: .4rem; }
.actual-time-calculator summary { cursor: pointer; }
.actual-time-calculator p { margin-block: .35rem; }
.actual-time-fields { display: grid; grid-template-columns: max-content minmax(0, 9rem); gap: .3rem .55rem; align-items: center; }
.actual-time-fields input { min-width: 0; width: 100%; }
.actual-following-day { display: flex; align-items: center; gap: .35rem; margin-top: .35rem; }
.calculator-note { display: block; margin-top: .25rem; }
</style>
