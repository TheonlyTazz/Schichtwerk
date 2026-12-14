import pdfMake from "pdfmake/build/pdfmake";
import bundledFonts from "pdfmake/build/vfs_fonts";
import type { PlannerState } from "../domain/types";
import { buildSchedulePdf } from "../domain/schedulePdf";

export async function exportSchedulePdf(state: PlannerState): Promise<void> {
    const source: unknown = bundledFonts;
    if (!source || typeof source !== "object")
        throw new Error("PDF-Schriften fehlen");
    const fonts: Record<string, string> = {};
    for (const [name, data] of Object.entries(source)) {
        if (typeof data !== "string") throw new Error("Ungültige PDF-Schrift");
        fonts[name] = data;
    }
    const document = buildSchedulePdf(state, new Date());
    const blob = await new Promise<Blob>((resolve, reject) => {
        const timeout = window.setTimeout(
            () => reject(new Error("Zeitlimit beim PDF-Export erreicht")),
            30000,
        );
        try {
            pdfMake
                .createPdf(document, undefined, undefined, fonts)
                .getBlob((result) => {
                    window.clearTimeout(timeout);
                    resolve(result);
                });
        } catch (reason: unknown) {
            window.clearTimeout(timeout);
            reject(reason);
        }
    });
    const url = URL.createObjectURL(blob);
    const link = window.document.createElement("a");
    link.href = url;
    link.download = `Schichtwerk-Dienstplan-${state.month}.pdf`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 60000);
}
