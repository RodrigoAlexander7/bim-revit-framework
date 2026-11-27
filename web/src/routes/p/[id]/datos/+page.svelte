<script lang="ts">
	import { api, ApiError } from '$lib/api/client';
	import type { DxfReport, SyncPayload, TeamReport } from '$lib/api/types';
	import FilePick from '$lib/components/FilePick.svelte';
	import Messages from '$lib/components/Messages.svelte';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText, toast } from '$lib/stores/toast.svelte';

	const store = useProject();
	let busy = $state<string | null>(null);

	// Libro del equipo
	let teamReport = $state<TeamReport | null>(null);
	let teamLoaded = $state<Record<string, number> | null>(null);

	// Plano DXF
	let level = $state('Nivel 1');
	let elevation = $state(0);
	let height = $state(2.8);
	let slab = $state<number | null>(null);
	let dxfReport = $state<DxfReport | null>(null);
	let pendingDxf = $state<File | null>(null);

	const levels = $derived([...new Set((store.model?.elements ?? []).map((e) => e.level).filter(Boolean) as string[])].sort());

	async function run<T>(key: string, fn: () => Promise<T>): Promise<T | undefined> {
		busy = key;
		try {
			return await fn();
		} finally {
			busy = null;
		}
	}

	async function onTeam(file: File) {
		teamReport = null;
		teamLoaded = null;
		await run('team', async () => {
			try {
				const r = await api.uploadTeamData(file, store.id);
				teamReport = r.report;
				teamLoaded = r.loaded;
				toast('Libro del equipo cargado: catálogo, escenarios y presupuestos actualizados.', 'ok');
				await store.load();
			} catch (e) {
				if (e instanceof ApiError && e.report) {
					teamReport = e.report as TeamReport;
					toast('El libro tiene errores: no se cargó nada. Revisa los mensajes por pestaña.', 'error');
				} else toast(errorText(e), 'error');
			}
		});
	}

	async function onDxf(file: File) {
		dxfReport = null;
		pendingDxf = file;
		const report = await run('dxf', () => api.checkCad(store.id, file, level, height));
		dxfReport = report ?? null;
		if (report?.ok) await loadDxf(true);
	}

	async function loadDxf(strict: boolean) {
		if (!pendingDxf) return;
		await run('dxf', async () => {
			try {
				const r = await api.uploadCad(store.id, pendingDxf!, { level, elevation_m: elevation, height_m: height, slab_thickness_m: slab, strict });
				dxfReport = r.report;
				pendingDxf = null;
				toast(`Plano cargado: ${r.stored_elements} elementos en ${level}.`, 'ok');
				await store.load();
			} catch (e) {
				if (e instanceof ApiError && e.report) dxfReport = e.report as DxfReport;
				toast(errorText(e), 'error');
			}
		});
	}

	async function onJson(file: File) {
		await run('json', async () => {
			try {
				const payload = JSON.parse(await file.text()) as SyncPayload;
				if (!Array.isArray(payload.elements)) throw new Error('El JSON no tiene la lista «elements» del contrato.');
				if (payload.project_id !== store.id) {
					toast(`El JSON era del proyecto «${payload.project_id}»: se cargó en «${store.id}».`, 'info');
					payload.project_id = store.id;
				}
				const r = await api.sync(payload);
				toast(r.stored_as === 'cad_2d' ? 'Plano 2D cargado.' : `Versión ${payload.version} sincronizada.`, 'ok');
				await store.load();
			} catch (e) {
				toast(errorText(e), 'error');
			}
		});
	}

	async function onExcel(kind: 'preliminary' | 'control', file: File) {
		await run(kind, async () => {
			try {
				const lines = kind === 'preliminary' ? await api.uploadPreliminary(store.id, file) : await api.uploadControl(store.id, file);
				const review = lines.filter((l) => l.classification.requires_engineer_review).length;
				toast(`${lines.length} líneas leídas${review ? `, ${review} para revisión del ingeniero` : ''}.`, 'ok');
				await store.load();
			} catch (e) {
				toast(errorText(e), 'error');
			}
		});
	}

	function copyId() {
		navigator.clipboard?.writeText(store.id).then(() => toast('Identificador copiado.', 'ok'));
	}
</script>

<div class="intro card card-pad">
	<div>
		<h3>Conectores de 1 clic</h3>
		<p class="muted">
			En <b>Revit</b>: Gestionar → Información de proyecto → <b>Número de proyecto</b> = <code class="mono">{store.id}</code>, y luego
			pulsa <b>KipuBIM → Sincronizar</b>. En <b>AutoCAD</b>: comando <code class="mono">KIPUPROYECTO</code> y después
			<code class="mono">KIPUSYNC</code>. Esta página se actualiza sola cuando llegan los datos.
		</p>
	</div>
	<button class="btn" onclick={copyId}>Copiar identificador</button>
</div>

<div class="cards">
	<FilePick
		title="Libro del equipo (Google Sheets → .xlsx)"
		description="Catálogo de APUs, partidas fantasma, mapeo, escenarios, errores sembrados y presupuestos. Se valida antes de cargar: si hay ❌, no se toca nada."
		accept=".xlsx"
		busy={busy === 'team'}
		onfile={onTeam}
	/>

	<FilePick
		title="Plano DXF (por nivel)"
		description="Capas MUROS, COLUMNAS y LOSAS con polilíneas cerradas, en metros. Primero se revisa; si cumple las reglas se carga."
		accept=".dxf"
		busy={busy === 'dxf'}
		onfile={onDxf}
	>
		<label>Nivel
			<input list="levels" bind:value={level} />
			<datalist id="levels">{#each levels as l}<option value={l}></option>{/each}</datalist>
		</label>
		<label>Cota del nivel (m) <input type="number" step="0.01" bind:value={elevation} /></label>
		<label>Altura de entrepiso (m) <input type="number" step="0.01" min="0.5" bind:value={height} /></label>
		<label>Espesor de losa (m) <input type="number" step="0.01" min="0" placeholder="opcional" bind:value={slab} /></label>
	</FilePick>

	<FilePick
		title="Modelo en JSON (plan B)"
		description="Si Revit no está disponible: el mismo payload que envía el plugin (v1.json, v2.json)."
		accept=".json"
		busy={busy === 'json'}
		onfile={onJson}
	/>

	<FilePick
		title="Presupuesto preliminar (Excel)"
		description="El Excel del proyectista, en texto libre: la IA reconoce cada línea con su % de confianza y el ingeniero confirma las dudosas."
		accept=".xlsx"
		busy={busy === 'preliminary'}
		onfile={(f) => onExcel('preliminary', f)}
	/>

	<FilePick
		title="Presupuesto de control (S10/Excel)"
		description="Presupuesto hecho a mano para la tabla de contraste."
		accept=".xlsx"
		busy={busy === 'control'}
		onfile={(f) => onExcel('control', f)}
	/>
</div>

{#if dxfReport}
	<section class="card card-pad result">
		<div class="row">
			<h3>Revisión del plano</h3>
			<span class="faint">{dxfReport.file_name} · unidades: {dxfReport.units}</span>
			<span class="spacer"></span>
			{#each Object.entries(dxfReport.layers) as [layer, n]}<span class="chip">{layer}: {n}</span>{/each}
		</div>
		<Messages errors={dxfReport.errors} warnings={dxfReport.warnings} okText="El plano cumple las reglas." />
		{#if pendingDxf && !dxfReport.ok && dxfReport.elements > 0}
			<div class="row">
				<button class="btn" onclick={() => loadDxf(false)} disabled={busy === 'dxf'}>Cargar igual ({dxfReport.elements} elementos válidos)</button>
				<span class="faint">Lo recomendable es corregir el DXF y volver a subirlo.</span>
			</div>
		{/if}
	</section>
{/if}

{#if teamReport}
	<section class="card card-pad result">
		<div class="row">
			<h3>Validación del libro del equipo</h3>
			<span class="chip" class:high={teamReport.total_errores > 0} class:ok={teamReport.total_errores === 0}>{teamReport.total_errores} error(es)</span>
			<span class="chip medium">{teamReport.total_avisos} aviso(s)</span>
			{#if teamLoaded}
				<span class="spacer"></span>
				<span class="faint">Cargado: {teamLoaded.apus} APUs · {teamLoaded.scenarios} escenarios · {teamLoaded.seeded_errors} errores sembrados{teamLoaded.control_lines ? ` · control ${teamLoaded.control_lines} líneas` : ''}{teamLoaded.preliminary_lines ? ` · preliminar ${teamLoaded.preliminary_lines} líneas` : ''}</span>
			{/if}
		</div>
		<div class="tabs-report">
			{#each teamReport.pestanas as t}
				<Messages title={t.pestana} subtitle={t.responsable} errors={t.errores} warnings={t.avisos} />
			{/each}
		</div>
	</section>
{/if}

<style>
	.intro {
		display: flex;
		gap: 16px;
		align-items: center;
		margin-bottom: 16px;
	}
	.intro p {
		margin: 4px 0 0;
	}
	code {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 4px;
		padding: 0 5px;
	}
	.cards {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
		gap: 16px;
	}
	.result {
		margin-top: 16px;
		display: grid;
		gap: 10px;
	}
	.tabs-report {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
		gap: 10px;
	}
	@media (max-width: 720px) {
		.intro {
			flex-direction: column;
			align-items: flex-start;
		}
	}
</style>
