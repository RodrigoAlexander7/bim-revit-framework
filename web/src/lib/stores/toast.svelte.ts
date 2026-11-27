/** Avisos breves (toasts) para confirmar acciones: «Enviado a Revit», «Plano cargado»… */

export type ToastTone = 'info' | 'ok' | 'error';
export interface Toast {
	id: number;
	text: string;
	tone: ToastTone;
}

let seq = 0;
export const toasts = $state<Toast[]>([]);

export function toast(text: string, tone: ToastTone = 'info', ms = 3800): void {
	const id = ++seq;
	toasts.push({ id, text, tone });
	setTimeout(() => dismiss(id), ms);
}

export function dismiss(id: number): void {
	const i = toasts.findIndex((t) => t.id === id);
	if (i >= 0) toasts.splice(i, 1);
}

export function errorText(e: unknown): string {
	return e instanceof Error ? e.message : String(e);
}
