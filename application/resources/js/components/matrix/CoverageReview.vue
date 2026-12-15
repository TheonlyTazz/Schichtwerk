<script setup lang="ts">
import { computed, ref } from "vue";
import type { DailyCoverage } from "../../domain/constraints";

const props = defineProps<{ rows: DailyCoverage[] }>();
const emit = defineEmits<{ jumpToDate: [date: string] }>();
const includeCovered = ref(false);
const gaps = computed(() => new Set(props.rows.filter(row => row.covered < row.required).map(row => row.date)).size);
const days = computed(() => {
    const grouped = new Map<string, DailyCoverage[]>();
    for (const row of props.rows) {
        if (!includeCovered.value && row.covered >= row.required) continue;
        const group = grouped.get(row.date) ?? [];
        group.push(row);
        grouped.set(row.date, group);
    }
    return [...grouped].map(([date, rules]) => ({ date, rules }));
});
const formatter = new Intl.DateTimeFormat("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", timeZone: "UTC" });
const dateLabel = (date: string) => formatter.format(new Date(date + "T12:00:00Z"));
const units = { group: "Plätze", employees: "Personen", assignments: "Dienste" };
</script>

<template>
    <details class="settings-card review-credits">
        <summary>Tagesbesetzung · {{
            !rows.length ? "keine täglichen Mindestregeln"
                : gaps === 0 ? "keine Lücken"
                : gaps === 1 ? "1 Tag mit Lücken" : `${gaps} Tage mit Lücken`
        }}</summary>
        <p v-if="!rows.length" class="muted">
            Für diesen Monat greifen keine täglichen Mindestregeln. Das bedeutet nicht, dass die Besetzung geprüft ist.
        </p>
        <template v-else>
            <p class="muted">
                Gezählt wird nach den eingestellten Mindestregeln für den aktuellen Entwurf.
                Pro Besetzungsgruppe kann eine Person nur einen Platz belegen.
                Andere Verstöße stehen unter „Konflikte und Prüfhinweise“.
            </p>
            <label class="coverage-toggle"><input type="checkbox" v-model="includeCovered" /> Erfüllte Mindestregeln mit anzeigen</label>
            <p v-if="!days.length" class="muted">Alle eingestellten täglichen Mindestbesetzungen sind erfüllt.</p>
            <section v-for="day in days" :key="day.date" class="coverage-day">
                <div class="coverage-heading">
                    <h3><time :datetime="day.date">{{ dateLabel(day.date) }}</time></h3>
                    <button class="coverage-jump" type="button"
                        :aria-label="`${dateLabel(day.date)} im Dienstplan anzeigen`"
                        @click="emit('jumpToDate', day.date)">
                        Zum Tag im Plan <span aria-hidden="true">↓</span>
                    </button>
                </div>
                <ul>
                    <li v-for="row in day.rules" :key="row.key">
                        <span><strong>{{ row.unit === "group" ? `Gruppe ${row.label}` : row.label }}</strong>
                            <small v-if="row.ruleNames.length" class="muted">{{ row.ruleNames.join(" · ") }}</small>
                        </span>
                        <span :class="{ error: row.covered < row.required }">
                            {{ units[row.unit] }}: {{ row.covered }} von {{ row.required }}
                            <strong v-if="row.covered < row.required"> · {{ row.required - row.covered }} offen</strong>
                        </span>
                    </li>
                </ul>
            </section>
        </template>
    </details>
</template>

<style scoped>
.coverage-toggle { display: flex; align-items: center; gap: .45rem; }
.coverage-toggle input { width: auto; }
.coverage-heading { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between;
    gap: .25rem .75rem; margin-top: .65rem; }
.coverage-day h3 { margin: 0; font-size: 1rem; }
.coverage-jump { border: 0; background: transparent; padding: .3rem .1rem;
    color: #295a43; text-decoration: underline; font: inherit; cursor: pointer; }
.coverage-day ul { margin: 0; padding: 0; list-style: none; }
.coverage-day li { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between;
    gap: .15rem 1rem; border-bottom: 1px solid #dfe6e2; padding: .3rem 0; overflow-wrap: anywhere; }
.coverage-day small { display: block; }
</style>
