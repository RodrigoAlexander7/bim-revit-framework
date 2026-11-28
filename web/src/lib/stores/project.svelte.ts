/**
 * Estado del proyecto abierto, compartido por todas sus pestañas (contexto de Svelte).
 * Se recarga automáticamente cuando el backend avisa por WebSocket (p. ej. Revit sincronizó v2).
 */
import { getContext, setContext } from 'svelte';
import { api, ApiError } from '../api/client';
import { connectLive, type LiveState } from '../api/live';
import type { AuditResponse, ModelBudget, ProjectInputs, ProjectSummary, SyncPayload } from '../api/types';
import { errorText, toast } from './toast.svelte';

const KEY = Symbol('project');
const ROLE_STORAGE_KEY = 'kipubim_view_role';

export type ViewRole = 'todos' | 'tecnico' | 'costos' | 'gerencia';

export class ProjectStore {
	readonly id: string;
	summary = $state<ProjectSummary | null>(null);
	inputs = $state<ProjectInputs | null>(null);
	/** versión elegida por el usuario; undefined = la última */
	chosenVersion = $state<string | undefined>(undefined);
	audit = $state<AuditResponse | null>(null);
	budget = $state<ModelBudget | null>(null);
	model = $state<SyncPayload | null>(null);
	cad = $state<SyncPayload | null>(null);
	live = $state<LiveState>('connecting');
	clients = $state<Record<string, number>>({});
	aiEnabled = $state<boolean>(false);
	aiModel = $state<string | null>(null);
	loading = $state(true);
	error = $state<string | null>(null);
	/** cambia cada vez que llegan datos nuevos: las pestañas lo usan para recargar lo suyo */
	revision = $state(0);
	selection = $state<string[]>([]);
	/** Vista por rol (filtro inteligente de navegación, sin login ni fricción) */
	role = $state<ViewRole>('todos');
	/** Parámetros de pie de presupuesto (Desafío 3: GG 10 %, Utilidad 8 %, IGV 18 %) */
	ggPct = $state(10);
	utilityPct = $state(8);
	igvPct = $state(18);

	private stopLive: (() => void) | null = null;

	constructor(id: string) {
		this.id = id;
		if (typeof localStorage !== 'undefined') {
			const saved = localStorage.getItem(ROLE_STORAGE_KEY);
			if (saved === 'todos' || saved === 'tecnico' || saved === 'costos' || saved === 'gerencia') {
				this.role = saved;
			}
		}
	}

	setRole(next: ViewRole): void {
		this.role = next;
		if (typeof localStorage !== 'undefined') {
			localStorage.setItem(ROLE_STORAGE_KEY, next);
		}
	}

	get versions(): string[] {
		return this.summary?.versions ?? [];
	}
	get version(): string | undefined {
		return this.chosenVersion ?? this.versions.at(-1);
	}
	get hasModel(): boolean {
		return this.versions.length > 0;
	}
	get hasCad(): boolean {
		return (this.summary?.cad_levels.length ?? 0) > 0;
	}
	get hasPreliminary(): boolean {
		return Boolean(this.summary?.has_preliminary);
	}
	get hasControl(): boolean {
		return Boolean(this.summary?.has_control);
	}
	get readinessCount(): number {
		return [this.hasModel, this.hasCad, this.hasPreliminary, this.hasControl].filter(Boolean).length;
	}
	get pendingReviewCount(): number {
		if (!this.inputs?.preliminary.loaded) return 0;
		return this.inputs.preliminary.review + this.inputs.preliminary.no_match;
	}
	get alertCount(): number {
		return this.audit?.alerts.length ?? 0;
	}
	get revitOnline(): boolean {
		return (this.clients.revit ?? 0) > 0;
	}
	get autocadOnline(): boolean {
		return (this.clients.autocad ?? 0) > 0;
	}

	/** Pie de presupuesto calculado a partir del Costo Directo del motor. */
	get budgetPie() {
		const cd = Number(this.budget?.total_cost_pen ?? this.audit?.total_cost_pen ?? 0);
		const gg = cd * (this.ggPct / 100);
		const util = cd * (this.utilityPct / 100);
		const subtotal = cd + gg + util;
		const igv = subtotal * (this.igvPct / 100);
		const total = subtotal + igv;
		return { cd, gg, util, subtotal, igv, total };
	}

	async load(): Promise<void> {
		this.error = null;
		try {
			const [summary, inputs, health] = await Promise.all([
				api.project(this.id),
				api.inputs(this.id).catch(() => null),
				api.health().catch(() => null)
			]);
			this.summary = summary;
			this.inputs = inputs;
			if (health) {
				this.aiEnabled = health.ai.enabled;
				this.aiModel = health.ai.model ?? null;
			}
			const v = this.version;
			const [audit, budget, model, cad, clients] = await Promise.all([
				v ? api.audit(this.id, v) : null,
				v ? api.budget(this.id, v) : null,
				v ? api.model(this.id, v) : null,
				summary.cad_levels.length ? api.cad(this.id).catch(() => null) : null,
				api.clients(this.id).catch(() => ({}))
			]);
			Object.assign(this, { audit, budget, model, cad, clients });
			this.revision++;
		} catch (e) {
			this.error = e instanceof ApiError && e.status === 404 ? 'El proyecto no existe.' : errorText(e);
		} finally {
			this.loading = false;
		}
	}

	async setVersion(v: string): Promise<void> {
		this.chosenVersion = v === this.versions.at(-1) ? undefined : v;
		this.selection = [];
		await this.load();
	}

	/** Selecciona en la web y pide a Revit/AutoCAD que resalten (si están conectados). */
	async highlight(ids: string[]): Promise<void> {
		this.selection = ids;
		if (!ids.length) return;
		try {
			const r = await api.highlight(this.id, ids);
			if (r.delivered_to > 0) toast(`Resaltado en ${r.delivered_to === 1 ? 'el plugin' : `${r.delivered_to} plugins`} (Revit/AutoCAD).`, 'ok');
		} catch (e) {
			toast(errorText(e), 'error');
		}
	}

	startLive(): void {
		this.stopLive = connectLive(
			this.id,
			(e) => {
				if (e.action === 'project_updated') {
					if (e.version) toast(`Nueva versión ${e.version} sincronizada.`, 'ok');
					this.load();
				} else if (e.action === 'clients_changed') {
					api.clients(this.id).then((c) => (this.clients = c)).catch(() => {});
				}
			},
			(s) => (this.live = s)
		);
	}

	stop(): void {
		this.stopLive?.();
	}
}

export function setProject(store: ProjectStore): ProjectStore {
	return setContext(KEY, store);
}

export function useProject(): ProjectStore {
	return getContext<ProjectStore>(KEY);
}
