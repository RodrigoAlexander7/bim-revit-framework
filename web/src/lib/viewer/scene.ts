/**
 * Geometría del visor, sin three.js (se prueba con vitest).
 * El contrato usa Z hacia arriba (Revit); three.js usa Y hacia arriba: (x, y, z) → (x, z, −y).
 */
import type { Element } from '../api/types';

export interface Box {
	id: string;
	category: string;
	level: string | null;
	source: 'bim_3d' | 'cad_2d';
	/** centro y tamaño ya en coordenadas de three.js */
	center: [number, number, number];
	size: [number, number, number];
	color: string;
	label: string;
}

export interface Bounds {
	min: [number, number, number];
	max: [number, number, number];
	center: [number, number, number];
	radius: number;
}

export const CATEGORY_COLOR: Record<string, string> = {
	Walls: '#c9a27e',
	'Structural Columns': '#64748b',
	Floors: '#b8c4cf',
	'Structural Framing': '#7c8fa3',
	'Structural Foundations': '#8b7d6b',
	Doors: '#a16207',
	Windows: '#38bdf8',
	'Generic Models': '#f59e0b'
};
export const CAD_COLOR = '#0d9488';
const DEFAULT_COLOR = '#94a3b8';
const MIN_SIZE = 0.02; // las piezas en planta (2D) no tienen espesor vertical

export function toThree([x, y, z]: [number, number, number]): [number, number, number] {
	return [x, z, -y];
}

export function elementBox(e: Element): Box | null {
	const a = e.geometry.bbox_min;
	const b = e.geometry.bbox_max;
	if (!a || !b) return null;
	const lo = toThree(a);
	const hi = toThree(b);
	const min = lo.map((v, i) => Math.min(v, hi[i])) as [number, number, number];
	const max = lo.map((v, i) => Math.max(v, hi[i])) as [number, number, number];
	const size = max.map((v, i) => Math.max(MIN_SIZE, v - min[i])) as [number, number, number];
	const center = min.map((v, i) => v + (max[i] - v) / 2) as [number, number, number];
	return {
		id: e.element_id,
		category: e.category,
		level: e.level ?? null,
		source: e.source_type,
		center,
		size,
		color: e.source_type === 'cad_2d' ? CAD_COLOR : (CATEGORY_COLOR[e.category] ?? DEFAULT_COLOR),
		label: e.family_name || e.category
	};
}

export function boxes(elements: Element[]): Box[] {
	return elements.map(elementBox).filter((b): b is Box => b !== null);
}

export function bounds(items: Box[]): Bounds | null {
	if (!items.length) return null;
	const min: [number, number, number] = [Infinity, Infinity, Infinity];
	const max: [number, number, number] = [-Infinity, -Infinity, -Infinity];
	for (const b of items) {
		for (let i = 0; i < 3; i++) {
			min[i] = Math.min(min[i], b.center[i] - b.size[i] / 2);
			max[i] = Math.max(max[i], b.center[i] + b.size[i] / 2);
		}
	}
	const center = min.map((v, i) => (v + max[i]) / 2) as [number, number, number];
	const radius = Math.hypot(max[0] - min[0], max[1] - min[1], max[2] - min[2]) / 2;
	return { min, max, center, radius: Math.max(radius, 1) };
}
