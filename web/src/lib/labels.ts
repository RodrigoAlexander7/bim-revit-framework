/** Textos de la interfaz para los valores internos del contrato. */
import type { AlertType, ClassificationStatus, PriceComponent, Severity } from './api/types';

export const ALERT_LABEL: Record<AlertType, string> = {
	duplicate_element: 'Elemento duplicado',
	duplicate_charge: 'Partida cobrada dos veces',
	quantity_mismatch: 'Desfase de metrado',
	unit_mismatch: 'Unidad incorrecta',
	price_mismatch: 'Precio unitario atípico',
	arithmetic_error: 'Error aritmético',
	ghost_item: 'Partida fantasma',
	omission: 'Omisión en el Excel',
	unsupported_item: 'Partida sin respaldo',
	mismatch_2d3d: 'Desfase 2D/3D',
	missing_in_3d: 'Falta en el modelo 3D',
	missing_in_2d: 'Falta en el plano 2D',
	classification_review: 'Clasificación por revisar'
};

/** Las familias críticas del reto. */
export const ALERT_FAMILY: Record<AlertType, 'duplicidad' | 'desfase' | 'fantasma' | 'revision'> = {
	duplicate_element: 'duplicidad',
	duplicate_charge: 'duplicidad',
	quantity_mismatch: 'desfase',
	unit_mismatch: 'desfase',
	price_mismatch: 'desfase',
	arithmetic_error: 'desfase',
	mismatch_2d3d: 'desfase',
	missing_in_3d: 'desfase',
	missing_in_2d: 'desfase',
	ghost_item: 'fantasma',
	omission: 'fantasma',
	unsupported_item: 'revision',
	classification_review: 'revision'
};

export const FAMILY_LABEL = {
	duplicidad: 'Duplicidades',
	desfase: 'Desfases 2D/3D y metrados',
	fantasma: 'Partidas fantasma',
	revision: 'Por revisar'
} as const;

export const SEVERITY_LABEL: Record<Severity, string> = { high: 'Alta', medium: 'Media', low: 'Baja' };

export const STATUS_LABEL: Record<ClassificationStatus, string> = {
	accepted: 'Aceptada',
	review: 'En revisión',
	no_match: 'Sin coincidencia',
	confirmed: 'Confirmada'
};

export const COMPONENT_LABEL: Record<PriceComponent, string> = {
	unit_price: 'Precio unitario completo',
	mano_obra_pen: 'Mano de obra',
	materiales_pen: 'Materiales',
	equipos_pen: 'Equipos'
};

export const CATEGORY_LABEL: Record<string, string> = {
	Walls: 'Muros',
	'Structural Columns': 'Columnas',
	Floors: 'Losas',
	'Structural Framing': 'Vigas',
	'Structural Foundations': 'Cimentación',
	Doors: 'Puertas',
	Windows: 'Ventanas',
	'Generic Models': 'Modelos genéricos'
};

export const GEOMETRY_LABEL: Record<string, [string, string]> = {
	length_m: ['largo', 'm'],
	height_m: ['alto', 'm'],
	thickness_m: ['espesor', 'm'],
	width_m: ['ancho', 'm'],
	area_m2: ['área', 'm²'],
	lateral_area_m2: ['área lateral', 'm²'],
	volume_m3: ['volumen', 'm³']
};

export const categoryLabel = (c: string) => CATEGORY_LABEL[c] ?? c;
