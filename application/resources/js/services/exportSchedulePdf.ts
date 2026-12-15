import type { PlannerState } from "../domain/types";
import { buildSchedulePdf } from "../domain/schedulePdf";
import { downloadPdf } from "./downloadPdf";

export function exportSchedulePdf(state: PlannerState): Promise<void> {
    return downloadPdf(buildSchedulePdf(state, new Date()), `Schichtwerk-Dienstplan-${state.month}.pdf`);
}
