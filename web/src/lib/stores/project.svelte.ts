/**
 * Estado del proyecto abierto, compartido por todas sus pestañas (contexto de Svelte).
 * Se recarga solo cuando el backend avisa por WebSocket (p. ej. Revit sincronizó v2).
 */
import { getContext, setContext } from 'svelte';
import { api, ApiError } from '../api/client';
import { connectLive, type LiveState } from '../api/live';
import type { AuditResponse, ModelBudget, ProjectSummary, SyncPayload } from '../api/types';
import { errorText, toast } from './toast.svelte';

const KEY = Symbol('project');

export class ProjectStore {
	readonly id: string;
	summary = $state<ProjectSummary | null>(null);
	/** versión elegida por el usuario; undefined = la última */
	chosenVersion = $state<string | undefined>(undefined);
	audit = $state<AuditResponse | null>(null);
	budget = $state<ModelBudget | null>(null);
	model = $state<SyncPayload | null>(null);
	cad = $state<SyncPayload | null>(null);
	live = $state<LiveState>('connecting');
	clients = $state<Record<string, number>>({});
	loading = $state(true);
	error = $state<string | null>(null);
	/** cambia cada vez que llegan datos nuevos: las pestañas lo usan para recargar lo suyo */
	revision = $state(0);
	selection = $state<string[]>([]);

	private stopLive: (() => void) | null = null;

	constructor(id: string) {
		this.id = id;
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
	get revitOnline(): boolean {
		return (this.clients.revit ?? 0) > 0;
	}
	get autocadOnline(): boolean {
		return (this.clients.autocad ?? 0) > 0;
	}

	async load(): Promise<void> {
		this.error = null;
		try {
			this.summary = await api.project(this.id);
			const v = this.version;
			const [audit, budget, model, cad, clients] = await Promise.all([
				v ? api.audit(this.id, v) : null,
				v ? api.budget(this.id, v) : null,
				v ? api.model(this.id, v) : null,
				this.summary.cad_levels.length ? api.cad(this.id).catch(() => null) : null,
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
