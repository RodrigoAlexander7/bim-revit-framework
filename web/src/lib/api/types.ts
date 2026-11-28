/**
 * Tipos del contrato de datos (docs/arq/contrato-datos.md, backend/src/kipubim/domain/models.py).
 * Los montos llegan como string (Decimal exacto del backend): se formatean, nunca se suman aquí.
 */

export type Money = string;
export type Vec3 = [number, number, number];

export interface Geometry {
	length_m?: number | null;
	height_m?: number | null;
	thickness_m?: number | null;
	width_m?: number | null;
	area_m2?: number | null;
	lateral_area_m2?: number | null;
	volume_m3?: number | null;
	bbox_min?: Vec3 | null;
	bbox_max?: Vec3 | null;
}

export interface Element {
	element_id: string;
	global_id?: string | null;
	source_type: 'bim_3d' | 'cad_2d';
	category: string;
	family_name: string;
	type_name: string;
	level?: string | null;
	material?: string | null;
	geometry: Geometry;
	hosted_elements: string[];
	parameters: Record<string, string | number | boolean>;
}

export interface SyncPayload {
	project_id: string;
	version: string;
	source: string;
	timestamp?: string | null;
	elements: Element[];
}

export interface ProjectSummary {
	project_id: string;
	name: string;
	description: string;
	created_at: string;
	updated_at: string;
	versions: string[];
	latest_total_pen: Money | null;
	cad_levels: string[];
	has_preliminary: boolean;
	has_control: boolean;
}

export interface VersionInputInfo {
	version: string;
	source: string;
	timestamp?: string | null;
	elements: number;
	lines: number;
	unassigned: number;
	total_cost_pen: Money;
}

export interface CadLevelInfo {
	level: string;
	elements: number;
}

export interface ProjectInputs {
	versions: VersionInputInfo[];
	cad: {
		loaded: boolean;
		total_elements: number;
		timestamp?: string | null;
		levels: CadLevelInfo[];
	};
	preliminary: {
		loaded: boolean;
		rows: number;
		accepted: number;
		confirmed: number;
		review: number;
		no_match: number;
		has_file: boolean;
	};
	control: {
		loaded: boolean;
		rows: number;
		has_file: boolean;
	};
	team: {
		loaded: boolean;
		source_file?: string | null;
		catalog_source: string;
		apus: number;
		scenarios: number;
		seeded_errors: number;
		labeled_descriptions: number;
		has_file: boolean;
	};
}

export interface Candidate {
	code: string;
	name: string;
	similarity: number;
}

export interface ClassificationEvidence {
	method: string;
	normalized_text: string;
	similarity_top1: number;
	similarity_top2: number;
	margin: number;
	thresholds: { tau_sim: number; tau_margin: number; tau_min: number };
	candidates: Candidate[];
	flags: string[];
}

export type ClassificationStatus = 'accepted' | 'review' | 'no_match' | 'confirmed';

export interface Classification {
	code: string | null;
	name: string | null;
	confidence: number;
	requires_engineer_review: boolean;
	status: ClassificationStatus;
	evidence: ClassificationEvidence;
}

export interface BudgetLine {
	code: string;
	name: string;
	unit: string;
	quantity: Money;
	unit_price_pen: Money;
	subtotal_pen: Money;
	element_id: string;
	origin: 'modeled' | 'ghost';
	formula: string;
	apu_source: string;
	norm_reference?: string | null;
	assignment: 'rule' | 'ai' | 'ai_review';
	assumption?: string | null;
}

export interface UnassignedElement {
	element_id: string;
	category: string;
	family_name: string;
	reason: string;
	classification?: Classification | null;
}

export interface ModelBudget {
	project_id: string;
	version: string;
	lines: BudgetLine[];
	unassigned: UnassignedElement[];
	element_classifications: Record<string, Classification>;
	total_cost_pen: Money;
}

export interface PreliminaryLine {
	row: number;
	item?: string | null;
	element_id?: string | null;
	description_raw: string;
	unit_raw?: string | null;
	quantity?: Money | null;
	unit_price_pen?: Money | null;
	declared_subtotal_pen?: Money | null;
	classification: Classification;
}

export type AlertType =
	| 'duplicate_element'
	| 'duplicate_charge'
	| 'quantity_mismatch'
	| 'unit_mismatch'
	| 'price_mismatch'
	| 'arithmetic_error'
	| 'ghost_item'
	| 'omission'
	| 'unsupported_item'
	| 'mismatch_2d3d'
	| 'missing_in_3d'
	| 'missing_in_2d'
	| 'classification_review';

export type Severity = 'high' | 'medium' | 'low';

export interface Alert {
	id: string;
	type: AlertType;
	severity: Severity;
	element_id?: string | null;
	element_ids: string[];
	part_code?: string | null;
	norm_reference?: string | null;
	ai_confidence?: number | null;
	ai_evidence?: Record<string, unknown> | null;
	requires_engineer_review: boolean;
	estimated_impact_pen?: Money | null;
	message: string;
}

export interface AuditResponse {
	project_id: string;
	version: string;
	total_cost_pen: Money;
	delta_vs_previous_pen?: Money | null;
	delta_pct?: number | null;
	alerts: Alert[];
	executive_summary: string;
}

export interface ElementChange {
	element_id: string;
	status: 'added' | 'removed' | 'modified';
	category: string;
	family_name: string;
	level?: string | null;
	geometry_changes: Record<string, [number | null, number | null]>;
	cost_before_pen: Money;
	cost_after_pen: Money;
	delta_pen: Money;
}

export interface CodeChange {
	code: string;
	name: string;
	unit: string;
	quantity_before: Money;
	quantity_after: Money;
	subtotal_before_pen: Money;
	subtotal_after_pen: Money;
	delta_pen: Money;
}

export interface BudgetDiff {
	project_id: string;
	from_version: string;
	to_version: string;
	total_before_pen: Money;
	total_after_pen: Money;
	delta_pen: Money;
	delta_pct: number | null;
	element_changes: ElementChange[];
	code_changes: CodeChange[];
	executive_summary: string;
}

export interface ContrastRow {
	code: string;
	name: string;
	unit: string;
	kipubim_quantity: Money;
	control_quantity: Money | null;
	kipubim_subtotal_pen: Money;
	control_subtotal_pen: Money | null;
	quantity_diff_pct: number | null;
	subtotal_diff_pct: number | null;
	within_tolerance: boolean | null;
}

export interface ContrastTable {
	project_id: string;
	version: string;
	tolerance_pct: number;
	rows: ContrastRow[];
	kipubim_total_pen: Money;
	control_total_pen: Money;
	total_diff_pct: number | null;
	unmatched_control_rows: PreliminaryLine[];
	assumptions: string[];
}

export type PriceComponent = 'unit_price' | 'mano_obra_pen' | 'materiales_pen' | 'equipos_pen';

export interface Scenario {
	id: string;
	name: string;
	kind: 'price_change' | 'alternative';
	part_code: string;
	component?: PriceComponent | null;
	change_pct?: number | null;
	alternative_code?: string | null;
	assumption: string;
	source: string;
}

export interface ScenarioLine {
	code: string;
	name: string;
	unit: string;
	quantity: Money;
	unit_price_before_pen: Money;
	unit_price_after_pen: Money;
	subtotal_before_pen: Money;
	subtotal_after_pen: Money;
	delta_pen: Money;
	labor_hours_before: number;
	labor_hours_after: number;
	waste_quantity_before: number;
	waste_quantity_after: number;
	replaced_by?: string | null;
}

export interface ScenarioResult {
	scenario: Scenario;
	project_id: string;
	version: string;
	total_before_pen: Money;
	total_after_pen: Money;
	delta_pen: Money;
	delta_pct: number | null;
	labor_hours_before: number;
	labor_hours_after: number;
	crew_days_before: number;
	crew_days_after: number;
	lines: ScenarioLine[];
	warnings: string[];
	assumptions: string[];
}

export interface NoBimEstimate {
	project_id: string;
	version: string;
	detected_impact_pen: Money;
	alerts_counted: number;
	rework_factor: number | null;
	cost_in_field_pen: Money | null;
	savings_pen: Money | null;
	assumptions: string[];
}

export interface SeededError {
	id: string;
	version: string;
	type: string;
	where: string;
	element_id?: string | null;
	layer?: string | null;
	part_code?: string | null;
	description: string;
	expected: string;
	expected_impact_pen?: Money | null;
	calculation?: string | null;
}

export interface ExamItem {
	seeded: SeededError;
	detected: boolean;
	alert_id?: string | null;
	alert_type?: string | null;
	alert_message?: string | null;
	detected_impact_pen?: Money | null;
	impact_matches?: boolean | null;
}

export interface ExamResult {
	project_id: string;
	version: string;
	total: number;
	detected: number;
	items: ExamItem[];
}

export interface AIText {
	text: string;
	source: 'ai' | 'template';
	model?: string | null;
	verified: boolean;
	note?: string | null;
}

export interface SecondOpinion {
	row: number;
	available: boolean;
	code?: string | null;
	name?: string | null;
	reason?: string | null;
	model?: string | null;
	note?: string | null;
}

export interface ChatAnswer {
	answer: string;
	source: 'ai' | 'deterministic';
	model?: string | null;
	verified: boolean;
	note?: string | null;
	suggestions: string[];
	norm_citations?: NormChunk[];
}

export interface BudgetTotals {
	direct_cost_pen: Money;
	gg_pct: number;
	gg_pen: Money;
	utility_pct: number;
	utility_pen: Money;
	subtotal_pen: Money;
	igv_pct: number;
	igv_pen: Money;
	total_pen: Money;
}

export interface PhaseScheduleItem {
	phase_id: string;
	name: string;
	start_week: number;
	duration_weeks: number;
	color?: string;
}

export interface PhaseBudget {
	phase_id: string;
	name: string;
	color: string;
	start_week: number;
	duration_weeks: number;
	totals: BudgetTotals;
	part_count: number;
	lines_count: number;
	element_ids: string[];
	part_codes: string[];
	top_items: { code: string; name: string; unit: string; quantity: Money; subtotal_pen: Money }[];
}

export interface CashflowWeek {
	week: number;
	weekly_direct_pen: Money;
	weekly_total_pen: Money;
	cumulative_total_pen: Money;
	cumulative_pct: number;
	active_phases: string[];
}

export interface PhasesReport {
	project_id: string;
	version: string;
	totals: BudgetTotals;
	total_weeks: number;
	phases: PhaseBudget[];
	cashflow: CashflowWeek[];
}

export interface RiskBin {
	min_pen: number;
	max_pen: number;
	count: number;
}

export interface RiskDriver {
	driver: string;
	base_pen: Money;
	volatility_pct: number;
	usd_sensitive: boolean;
	low_impact_pen: Money;
	high_impact_pen: Money;
	variance_share_pct: number;
}

export interface RiskReport {
	project_id: string;
	version: string;
	region: string;
	region_label: string;
	region_factor: number;
	usd_pen_rate: number;
	usd_source: string;
	bcrp_index_factor: number;
	iterations: number;
	seed: number;
	base_direct_pen: Money;
	base_total_pen: Money;
	p50_total_pen: Money;
	p80_total_pen: Money;
	p95_total_pen: Money;
	recommended_contingency_pen: Money;
	recommended_contingency_pct: number;
	histogram: RiskBin[];
	drivers: RiskDriver[];
	assumptions: string[];
	ai_brief?: AIText | null;
}

export interface MarketSnapshot {
	usd_pen_rate: number;
	source: string;
	updated_at: string;
	live: boolean;
	bcrp_series?: string | null;
	regions: Record<string, { label: string; factor: number }>;
	supplier_note: string;
	material_benchmarks: { material: string; unit: string; range_pen: string; source: string }[];
}

export interface NormChunk {
	chunk_id: string;
	section: string;
	title: string;
	page: number;
	excerpt: string;
	score: number;
}

export interface APU {
	code: string;
	name: string;
	unit: string;
	source: string;
	unit_price_pen: Money;
	waste_factor_pct: number;
	labor_hours_per_unit: number;
	norm_reference?: string | null;
}

export interface DxfReport {
	file_name: string;
	units: string;
	layers: Record<string, number>;
	elements: number;
	ok: boolean;
	errors: string[];
	warnings: string[];
}

export interface TeamReportTab {
	pestana: string;
	responsable: string | null;
	errores: string[];
	avisos: string[];
}

export interface TeamReport {
	total_errores: number;
	total_avisos: number;
	pestanas: TeamReportTab[];
}

export interface TeamData {
	loaded: boolean;
	source_file?: string;
	scenarios?: Scenario[];
	kpis?: { name: string; measures: string; how: string; unit?: string | null; source: string }[];
	no_bim_assumptions?: { name: string; value: number; unit: string; source: string }[];
	seeded_errors?: SeededError[];
}

export interface Health {
	status: string;
	apus: number;
	team_data: boolean;
	ai: { enabled: boolean; model: string | null };
	projects: number;
}

export type LiveEvent =
	| { action: 'project_updated'; version?: string }
	| { action: 'clients_changed' }
	| { action: 'highlight_elements'; element_ids: string[] };
