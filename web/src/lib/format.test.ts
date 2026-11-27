import { describe, expect, it } from 'vitest';
import { confidence, pct, PROJECT_ID, signedSoles, slugify, soles, toNumber } from './format';

describe('formato', () => {
	it('formatea soles desde el Decimal del backend (string)', () => {
		expect(soles('89370.69')).toMatch(/^S\/ 89.370[.,]69$|^S\/ 89,370\.69$/);
		expect(soles(null)).toBe('—');
	});

	it('marca el signo del delta', () => {
		expect(signedSoles('1450')).toMatch(/^\+S\//);
		expect(signedSoles(-320)).toMatch(/^−S\//);
		expect(signedSoles(0)).toBe('S/ 0.00');
	});

	it('porcentajes y confianza', () => {
		expect(pct(3.4, true)).toMatch(/^\+3[.,]4 %$/);
		expect(pct(null)).toBe('—');
		expect(confidence(0.943)).toBe('94 %');
	});

	it('no convierte basura en número', () => {
		expect(toNumber('abc')).toBeNull();
		expect(toNumber('')).toBeNull();
	});

	it('genera ids de proyecto válidos para el backend', () => {
		const id = slugify('Edificio Multifamiliar — Cayma Nº 3');
		expect(id).toBe('edificio-multifamiliar-cayma-n-3');
		expect(PROJECT_ID.test(id)).toBe(true);
	});
});
