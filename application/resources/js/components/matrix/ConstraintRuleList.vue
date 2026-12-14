<script setup lang="ts">
import type { CoverageRule, Role, Shift } from "../../domain/types";
defineProps<{ rules: CoverageRule[]; roles: Role[]; shifts: Shift[] }>();
const emit = defineEmits<{
    edit: [rule: CoverageRule];
    remove: [rule: CoverageRule];
}>();
</script>
<template>
    <div class="rule-list">
        <article v-for="rule in rules" :key="rule.id" class="rule-card">
            <div>
                <span class="status-dot" :class="{ off: !rule.enabled }"></span
                ><strong>{{ rule.name }}</strong
                ><small
                    >{{ rule.enabled ? "aktiv" : "deaktiviert" }} ·
                    {{ rule.scope }} · {{ rule.metric }}</small
                >
            </div>
            <div class="rule-summary">
                <span v-if="rule.staffingGroup">Gruppe: {{ rule.staffingGroup }} · getrennte Plätze</span>
                <span
                    >{{ rule.min === null ? "—" : rule.min }} bis
                    {{ rule.max === null ? "—" : rule.max }}</span
                ><span>{{
                    rule.roleIds
                        .map(
                            (id) =>
                                roles.find((role) => role.id === id)?.name ??
                                id,
                        )
                        .join(", ") || "alle Rollen"
                }}</span
                ><span>{{
                    rule.shiftIds
                        .map(
                            (id) =>
                                shifts.find((shift) => shift.id === id)?.code ??
                                id,
                        )
                        .join(", ") || "alle Schichten"
                }}</span>
            </div>
            <div class="button-row">
                <button
                    type="button"
                    class="button secondary"
                    @click="emit('edit', rule)"
                >
                    Bearbeiten</button
                ><button
                    type="button"
                    class="button danger"
                    @click="emit('remove', rule)"
                >
                    Löschen
                </button>
            </div>
        </article>
        <p v-if="rules.length === 0" class="empty-state">
            Noch keine Regeln. Vorlagen sind unten verfügbar.
        </p>
    </div>
</template>
