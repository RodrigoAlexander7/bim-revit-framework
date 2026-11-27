/** Formato es-PE. La web solo formatea: todo número viene calculado por el motor. */

const pen = new Intl.NumberFormat('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const num = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });

export function toNumber(v: string | number | null | undefined): number | null {
	if (v === null || v === undefined || v === '') return null;
	const n = typeof v === 'number' ? v : Number(v);
	return Number.isFinite(n) ? n : null;
}

/** "S/ 89,370.69" */
export function soles(v: string | number | null | undefined): string {
	const n = toNumber(v);
	return n === null ? '—' : `S/ ${pen.format(n)}`;
}

/** "+S/ 1,450.00" / "−S/ 320.00" */
export function signedSoles(v: string | number | null | undefined): string {
	const n = toNumber(v);
	if (n === null) return '—';
	if (n === 0) return 'S/ 0.00';
	return `${n > 0 ? '+' : '−'}S/ ${pen.format(Math.abs(n))}`;
}

export function pct(v: number | null | undefined, signed = false): string {
	if (v === null || v === undefined || !Number.isFinite(v)) return '—';
	const s = `${num.format(Math.abs(v))} %`;
	if (!signed) return `${v < 0 ? '−' : ''}${s}`;
	return v === 0 ? s : `${v > 0 ? '+' : '−'}${s}`;
}

export function qty(v: string | number | null | undefined, unit?: string): string {
	const n = toNumber(v);
	if (n === null) return '—';
	return unit ? `${num.format(n)} ${unit}` : num.format(n);
}

export function confidence(v: number | null | undefined): string {
	return v === null || v === undefined ? '—' : `${Math.round(v * 100)} %`;
}

export function trend(v: string | number | null | undefined): 'up' | 'down' | 'flat' {
	const n = toNumber(v);
	return !n ? 'flat' : n > 0 ? 'up' : 'down';
}

export function dateTime(iso: string | null | undefined): string {
	if (!iso) return '—';
	const d = new Date(iso);
	return Number.isNaN(d.getTime())
		? iso
		: d.toLocaleString('es-PE', { dateStyle: 'medium', timeStyle: 'short' });
}

/** "Edificio Arequipa 01" → "edificio-arequipa-01" (id válido para el backend). */
export function slugify(text: string): string {
	return text
		.normalize('NFD')
		.replace(/[̀-ͯ]/g, '')
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, '-')
		.replace(/^-+|-+$/g, '')
		.slice(0, 63);
}

export const PROJECT_ID = /^[a-z0-9][a-z0-9-]{1,62}$/;
