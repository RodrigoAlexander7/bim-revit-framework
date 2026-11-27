import { describe, expect, it } from 'vitest';
import type { Element } from '../api/types';
import { bounds, boxes, CAD_COLOR, elementBox, toThree } from './scene';

const el = (over: Partial<Element>): Element => ({
	element_id: '1',
	source_type: 'bim_3d',
	category: 'Walls',
	family_name: 'Muro',
	type_name: '',
	geometry: {},
	hosted_elements: [],
	parameters: {},
	...over
});

describe('visor 3D', () => {
	it('convierte Z-arriba (Revit) a Y-arriba (three.js)', () => {
		expect(toThree([1, 2, 3])).toEqual([1, 3, -2]);
	});

	it('arma la caja del muro desde su bbox', () => {
		const b = elementBox(el({ geometry: { bbox_min: [0, 0, 3], bbox_max: [6.2, 0.15, 5.5] } }))!;
		expect(b.size[0]).toBeCloseTo(6.2);
		expect(b.size[1]).toBeCloseTo(2.5);
		expect(b.size[2]).toBeCloseTo(0.15);
		expect(b.center[1]).toBeCloseTo(4.25);
	});

	it('da espesor mínimo a las piezas 2D y las colorea aparte', () => {
		const b = elementBox(el({ source_type: 'cad_2d', geometry: { bbox_min: [0, 0, 3], bbox_max: [6, 0.15, 3] } }))!;
		expect(b.size[1]).toBeGreaterThan(0);
		expect(b.color).toBe(CAD_COLOR);
	});

	it('ignora elementos sin bbox y calcula los límites', () => {
		const list = boxes([
			el({ element_id: 'a', geometry: { bbox_min: [0, 0, 0], bbox_max: [10, 8, 3] } }),
			el({ element_id: 'b' })
		]);
		expect(list.map((b) => b.id)).toEqual(['a']);
		const bb = bounds(list)!;
		expect(bb.center).toEqual([5, 1.5, -4]);
		expect(bb.radius).toBeGreaterThan(6);
		expect(bounds([])).toBeNull();
	});
});
