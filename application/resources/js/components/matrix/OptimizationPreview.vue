<script setup lang="ts">
import { ref } from "vue";
import type { ChangeDay } from "../../domain/optimizationPreview";
const props = defineProps<{
    proposal: { fromDate: string | null; message: string; dates: ChangeDay[]; added: number; removed: number; minuteDelta: number };
    stale: boolean;
    busy: boolean;
}>();
defineEmits<{ apply: []; discard: [] }>();
const heading = ref<HTMLElement | null>(null);
defineExpose({ focus: () => heading.value?.focus() });
const displayDate = (date: string) => date.split("-").reverse().join(".");
const duration = (minutes: number) => `${Math.floor(Math.abs(minutes) / 60)}:${String(Math.abs(minutes) % 60).padStart(2, "0")}`;
const signedDuration = (minutes: number) => (minutes === 0 ? "" : minutes > 0 ? "+" : "−") + duration(minutes);
</script>

<template>
    <section class="settings-card optimization-preview" aria-labelledby="optimization-preview-heading">
        <h2 id="optimization-preview-heading" ref="heading" tabindex="-1">Vorschlag vor Übernahme</h2>
        <p>{{ proposal.message }}</p>
        <p class="muted">
            {{ proposal.fromDate ? "Ab " + displayDate(proposal.fromDate) : "Ganzer Monat" }}.
            Der gespeicherte Entwurf und der PDF-Export ändern sich erst nach der Übernahme.
        </p>
        <p v-if="stale" role="status" class="muted">Entwurf oder Stichtag wurde geändert. Bitte neu berechnen.</p>
        <template v-if="proposal.dates.length">
            <p class="optimization-count">
                {{ proposal.added }} hinzu · {{ proposal.removed }} weg ·
                {{ signedDuration(proposal.minuteDelta) }} Std. Planzeit netto
            </p>
            <details class="optimization-days">
                <summary>Änderungen an {{ proposal.dates.length }} {{ proposal.dates.length === 1 ? "Tag" : "Tagen" }}</summary>
                <div v-for="day in proposal.dates" :key="day.date" class="optimization-day">
                    <h3><time :datetime="day.date">{{ displayDate(day.date) }}</time></h3>
                    <ul>
                        <li v-for="entry in day.entries" :key="JSON.stringify([entry.kind, entry.employeeId, entry.shiftId])">
                            <strong>{{ entry.kind === "added" ? "Hinzu" : "Weg" }}</strong> ·
                            {{ entry.employee }} · {{ entry.shift }} · {{ duration(entry.minutes) }} Std.
                        </li>
                    </ul>
                </div>
            </details>
        </template>
        <p v-else>Keine Änderungen an den Einsätzen.</p>
        <div class="button-row">
            <button type="button" class="button secondary" @click="$emit('discard')">
                {{ proposal.dates.length ? "Vorschlag verwerfen" : "Schließen" }}
            </button>
            <button v-if="proposal.dates.length" type="button" class="button primary"
                :disabled="props.stale || props.busy" @click="$emit('apply')">Vorschlag übernehmen</button>
        </div>
    </section>
</template>
