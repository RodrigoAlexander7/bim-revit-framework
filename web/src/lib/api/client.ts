/**
 * Cliente HTTP de la API (/api/v1). Un solo lugar para rutas, errores y serialización:
 * las páginas nunca construyen URLs a mano.
 */
import type {
	AIText,
	Alert,
	APU,
	AuditResponse,
	BudgetDiff,
	ChatAnswer,
	ContrastTable,
	DxfReport,
	ExamResult,
	Health,
	MarketSnapshot,
	ModelBudget,
	NoBimEstimate,
	NormChunk,
	PhaseScheduleItem,
	PhasesReport,
	PreliminaryLine,
	ProjectInputs,
	ProjectSummary,
	RiskReport,
	Scenario,
	ScenarioResult,
	SecondOpinion,
	SyncPayload,
	TeamData,
	TeamReport
} from './types';

export class ApiError extends Error {
	constructor(
		readonly status: number,
		message: string,
		readonly body: unknown = null
	) {
		super(message);
	}

	/** Reporte detallado que algunos endpoints devuelven con el error (DXF, libro del equipo). */
	get report(): unknown {
		return (this.body as { report?: unknown } | null)?.report ?? null;
	}
}

type Query = Record<string, string | number | boolean | null | undefined>;

function qs(query?: Query): string {
	if (!query) return '';
	const p = new URLSearchParams();
	for (const [k, v] of Object.entries(query)) if (v !== null && v !== undefined && v !== '') p.set(k, String(v));
	const s = p.toString();
	return s ? `?${s}` : '';
}

async function request<T>(method: string, path: string, init: { query?: Query; json?: unknown; form?: FormData } = {}): Promise<T> {
	const headers: Record<string, string> = { Accept: 'application/json' };
	let body: BodyInit | undefined;
	if (init.json !== undefined) {
		headers['Content-Type'] = 'application/json';
		body = JSON.stringify(init.json);
	} else if (init.form) {
		body = init.form;
	}
	let res: Response;
	try {
		res = await fetch(`${path}${qs(init.query)}`, { method, headers, body });
	} catch {
		throw new ApiError(0, 'No hay conexión con el servidor de KipuBIM.');
	}
	if (res.status === 204) return undefined as T;
	const text = await res.text();
	const data = text ? safeJson(text) : null;
	if (!res.ok) {
		const detail = (data as { detail?: unknown } | null)?.detail;
		throw new ApiError(res.status, typeof detail === 'string' ? detail : `Error ${res.status}`, data);
	}
	return data as T;
}

function safeJson(text: string): unknown {
	try {
		return JSON.parse(text);
	} catch {
		return text;
	}
}

function upload(file: File, extra: Record<string, string> = {}): FormData {
	const form = new FormData();
	form.set('file', file, file.name);
	for (const [k, v] of Object.entries(extra)) form.set(k, v);
	return form;
}

const v1 = '/api/v1';
const p = (id: string) => `${v1}/projects/${encodeURIComponent(id)}`;

export const api = {
	health: () => request<Health>('GET', '/health'),
	catalog: () => request<APU[]>('GET', `${v1}/catalog`),

	projects: () => request<ProjectSummary[]>('GET', `${v1}/projects`),
	project: (id: string) => request<ProjectSummary>('GET', p(id)),
	createProject: (body: { project_id: string; name: string; description?: string }) =>
		request<ProjectSummary>('POST', `${v1}/projects`, { json: body }),
	deleteProject: (id: string) => request<void>('DELETE', p(id)),

	sync: (payload: SyncPayload, merge = false) =>
		request<Record<string, unknown>>('POST', `${v1}/sync`, { json: payload, query: merge ? { merge: true } : undefined }),
	model: (id: string, version?: string) => request<SyncPayload>('GET', `${p(id)}/model`, { query: { version } }),
	cad: (id: string) => request<SyncPayload>('GET', `${p(id)}/cad`),
	checkCad: (id: string, file: File, level: string, height_m: number) =>
		request<DxfReport>('POST', `${p(id)}/cad/check`, { form: upload(file, { level, height_m: String(height_m) }) }),
	uploadCad: (id: string, file: File, opts: { level: string; elevation_m: number; height_m: number; slab_thickness_m?: number | null; strict: boolean }) =>
		request<{ report: DxfReport; stored_elements: number; plan_elements_total: number }>('POST', `${p(id)}/cad`, {
			form: upload(file, {
				level: opts.level,
				elevation_m: String(opts.elevation_m),
				height_m: String(opts.height_m),
				...(opts.slab_thickness_m ? { slab_thickness_m: String(opts.slab_thickness_m) } : {}),
				strict: String(opts.strict)
			})
		}),
	uploadPreliminary: (id: string, file: File) => request<PreliminaryLine[]>('POST', `${p(id)}/preliminary`, { form: upload(file) }),
	uploadControl: (id: string, file: File) => request<PreliminaryLine[]>('POST', `${p(id)}/control`, { form: upload(file) }),
	uploadTeamData: (file: File, projectId?: string) =>
		request<{ report: TeamReport; loaded: Record<string, number> }>('POST', `${v1}/team-data`, {
			form: upload(file),
			query: { project_id: projectId }
		}),
	teamData: () => request<TeamData>('GET', `${v1}/team-data`),

	preliminary: (id: string) => request<PreliminaryLine[]>('GET', `${p(id)}/preliminary`),
	control: (id: string) => request<PreliminaryLine[]>('GET', `${p(id)}/control`),
	inputs: (id: string) => request<ProjectInputs>('GET', `${p(id)}/inputs`),
	confirm: (id: string, row: number, code: string) =>
		request<PreliminaryLine>('POST', `${p(id)}/preliminary/${row}/confirm`, { json: { code } }),
	secondOpinion: (id: string, row: number) => request<SecondOpinion>('POST', `${p(id)}/preliminary/${row}/second-opinion`),
	aiAssistPreliminary: (id: string) => request<SecondOpinion[]>('POST', `${p(id)}/preliminary/ai-assist`),
	chat: (id: string, question: string, version?: string) =>
		request<ChatAnswer>('POST', `${p(id)}/chat`, { json: { question, version } }),

	downloadUrl: {
		preliminary: (id: string) => `${p(id)}/files/preliminary`,
		control: (id: string) => `${p(id)}/files/control`,
		model: (id: string, version?: string) => `${p(id)}/files/model${qs({ version })}`,
		cad: (id: string) => `${p(id)}/files/cad`,
		teamData: () => `${v1}/team-data/file`,
		expedienteXlsx: (id: string, opts?: { version?: string; region?: string; gg_pct?: number; utility_pct?: number; igv_pct?: number }) =>
			`${p(id)}/expediente.xlsx${qs(opts)}`,
		expedientePdf: (id: string, opts?: { version?: string; region?: string; gg_pct?: number; utility_pct?: number; igv_pct?: number }) =>
			`${p(id)}/expediente.pdf${qs(opts)}`,
		expedienteTyp: (id: string, opts?: { version?: string; region?: string; gg_pct?: number; utility_pct?: number; igv_pct?: number }) =>
			`${p(id)}/expediente.typ${qs(opts)}`,
		phasesTemplate: (id: string) => `${p(id)}/phases/template`
	},

	preliminaryAudit: (id: string) => request<Alert[]>('GET', `${p(id)}/preliminary/audit`),
	phases: (id: string, opts?: { version?: string; gg_pct?: number; utility_pct?: number; igv_pct?: number }) =>
		request<PhasesReport>('GET', `${p(id)}/phases`, { query: opts }),
	savePhases: (id: string, schedule: PhaseScheduleItem[], opts?: { version?: string; gg_pct?: number; utility_pct?: number; igv_pct?: number }) =>
		request<PhasesReport>('PUT', `${p(id)}/phases`, { json: { schedule }, query: opts }),
	uploadPhases: (id: string, file: File, opts?: { version?: string }) =>
		request<PhasesReport>('POST', `${p(id)}/phases/upload`, { form: upload(file), query: opts }),

	market: () => request<MarketSnapshot>('GET', `${v1}/market`),
	risk: (id: string, opts?: { version?: string; region?: string; iterations?: number; gg_pct?: number; utility_pct?: number; igv_pct?: number }) =>
		request<RiskReport>('GET', `${p(id)}/risk`, { query: opts }),
	normaStatus: () => request<{ available: boolean; total_chunks: number; total_pages: number; source: string }>('GET', `${v1}/norma/status`),
	normaSearch: (q: string, top_k = 5) => request<NormChunk[]>('GET', `${v1}/norma/search`, { query: { q, top_k } }),

	budget: (id: string, version?: string) => request<ModelBudget>('GET', `${p(id)}/budget`, { query: { version } }),
	audit: (id: string, version?: string) => request<AuditResponse>('GET', `${p(id)}/audit`, { query: { version } }),
	auditReport: (id: string, version?: string) => request<AIText>('GET', `${p(id)}/audit/report`, { query: { version } }),
	diff: (id: string, from_version?: string, to_version?: string) =>
		request<BudgetDiff>('GET', `${p(id)}/diff`, { query: { from_version, to_version } }),
	diffReport: (id: string, from_version?: string, to_version?: string) =>
		request<AIText>('GET', `${p(id)}/diff/report`, { query: { from_version, to_version } }),
	contrast: (id: string, version?: string, tolerance_pct = 2) =>
		request<ContrastTable>('GET', `${p(id)}/contrast`, { query: { version, tolerance_pct } }),
	scenarios: (id: string, version?: string, crew_size = 8) =>
		request<ScenarioResult[]>('GET', `${p(id)}/scenarios`, { query: { version, crew_size } }),
	evaluateScenario: (id: string, scenario: Scenario, version?: string, crew_size = 8) =>
		request<ScenarioResult>('POST', `${p(id)}/scenarios/evaluate`, { json: { scenario, version, crew_size } }),
	noBim: (id: string, version?: string, rework_factor?: number | null) =>
		request<NoBimEstimate>('GET', `${p(id)}/no-bim`, { query: { version, rework_factor } }),
	exam: (id: string, version?: string) => request<ExamResult>('GET', `${p(id)}/exam`, { query: { version } }),

	clients: (id: string) => request<Record<string, number>>('GET', `${p(id)}/clients`),
	highlight: (id: string, element_ids: string[]) =>
		request<{ delivered_to: number }>('POST', `${p(id)}/highlight`, { json: { element_ids } })
};
