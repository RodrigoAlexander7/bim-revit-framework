<script lang="ts">
	import { api, ApiError } from '$lib/api/client';
	import type { DxfReport, SyncPayload, TeamReport } from '$lib/api/types';
	import DataPreviewModal, { type PreviewPayload } from '$lib/components/DataPreviewModal.svelte';
	import FilePick from '$lib/components/FilePick.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Messages from '$lib/components/Messages.svelte';
	import { dateTime, soles } from '$lib/format';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText, toast } from '$lib/stores/toast.svelte';

	const store = useProject();
	let busy = $state<string | null>(null);
	let mergeJson = $state(false);

	// Vista previa en modal
	let preview = $state<PreviewPayload | null>(null);
	let previewLoading = $state(false);

	// Reportes de la última validación
	let teamReport = $state<TeamReport | null>(null);
	let teamLoaded = $state<Record<string, number> | null>(null);

	// Formulario DXF
	let level = $state('Nivel 2');
	let elevation = $state(3);
	let height = $state(2.5);
	let slab = $state<number | null>(null);
	let dxfReport = $state<DxfReport | null>(null);
	let pendingDxf = $state<File | null>(null);

	const levels = $derived(
		[...new Set((store.model?.elements ?? []).map((e) => e.level).filter(Boolean) as string[])].sort()
	);
	const inp = $derived(store.inputs);
	const pendingCount = $derived(
		inp?.preliminary.loaded ? inp.preliminary.review + inp.preliminary.no_match : 0
	);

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
					toast('El libro tiene errores: no se cargó nada. Revisa el detalle abajo.', 'error');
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
				const r = await api.uploadCad(store.id, pendingDxf!, {
					level,
					elevation_m: elevation,
					height_m: height,
					slab_thickness_m: slab,
					strict
				});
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
					toast(`El JSON venía del proyecto «${payload.project_id}»: se importó en «${store.id}».`, 'info');
					payload.project_id = store.id;
				}
				if (mergeJson && store.version) {
					payload.version = store.version;
				}
				const r = await api.sync(payload, mergeJson);
				toast(
					r.stored_as === 'cad_2d'
						? 'Plano 2D cargado.'
						: mergeJson
							? `Disciplina federada en ${payload.version} (${r.elements ?? ''} elementos en total).`
							: `Versión ${payload.version} sincronizada.`,
					'ok'
				);
				await store.load();
			} catch (e) {
				toast(errorText(e), 'error');
			}
		});
	}

	async function onExcel(kind: 'preliminary' | 'control', file: File) {
		await run(kind, async () => {
			try {
				const lines =
					kind === 'preliminary'
						? await api.uploadPreliminary(store.id, file)
						: await api.uploadControl(store.id, file);
				const review = lines.filter((l) => l.classification.requires_engineer_review).length;
				toast(`${lines.length} líneas cargadas${review ? ` (${review} para revisión)` : ''}.`, 'ok');
				await store.load();
			} catch (e) {
				toast(errorText(e), 'error');
			}
		});
	}

	async function openPreview(kind: 'model' | 'cad' | 'preliminary' | 'control' | 'catalog', version?: string) {
		previewLoading = true;
		preview = null;
		try {
			if (kind === 'model') {
				const m = await api.model(store.id, version);
				preview = {
					kind: 'elements',
					title: `Modelo 3D · ${m.version}`,
					subtitle: `${m.elements.length} elementos · origen: ${m.source}`,
					downloadUrl: api.downloadUrl.model(store.id, m.version),
					items: m.elements
				};
			} else if (kind === 'cad') {
				const c = await api.cad(store.id);
				preview = {
					kind: 'elements',
					title: 'Plano 2D (DXF)',
					subtitle: `${c.elements.length} elementos extruidos`,
					downloadUrl: api.downloadUrl.cad(store.id),
					items: c.elements
				};
			} else if (kind === 'preliminary') {
				const lines = await api.preliminary(store.id);
				preview = {
					kind: 'lines',
					title: 'Presupuesto preliminar (Excel)',
					subtitle: `${lines.length} filas leídas y clasificadas`,
					downloadUrl: inp?.preliminary.has_file ? api.downloadUrl.preliminary(store.id) : undefined,
					items: lines
				};
			} else if (kind === 'control') {
				const lines = await api.control(store.id);
				preview = {
					kind: 'lines',
					title: 'Presupuesto de control (S10 / Excel)',
					subtitle: `${lines.length} filas de referencia`,
					downloadUrl: inp?.control.has_file ? api.downloadUrl.control(store.id) : undefined,
					items: lines
				};
			} else {
				const apus = await api.catalog();
				preview = {
					kind: 'catalog',
					title: 'Catálogo de APUs activo',
					subtitle: `${apus.length} partidas · ${inp?.team.source_file ?? 'catálogo base'}`,
					downloadUrl: inp?.team.has_file ? api.downloadUrl.teamData() : undefined,
					items: apus
				};
			}
		} catch (e) {
			toast(errorText(e), 'error');
		} finally {
			previewLoading = false;
		}
	}

	function copyId() {
		navigator.clipboard?.writeText(store.id).then(() => toast('Identificador copiado.', 'ok'));
	}
</script>

<div class="grid">
	<!-- Flujo guiado superior (persiste desde el servidor) -->
	<section class="card card-pad stepper-card">
		<div class="row st-head">
			<div>
				<h2>Flujo de carga del proyecto</h2>
				<p class="muted small">
					Todo lo que subes se guarda en el servidor. Aquí ves en tiempo real qué está cargado, puedes inspeccionar su contenido o descargarlo.
				</p>
			</div>
			<span class="spacer"></span>
			<span class="chip" class:ok={store.readinessCount === 4} class:medium={store.readinessCount < 4}>
				{store.readinessCount} de 4 insumos cargados
			</span>
		</div>

		<div class="stepper">
			<div class="st" class:done={store.hasModel} class:req={!store.hasModel}>
				<span class="st-num">{store.hasModel ? '✓' : '1'}</span>
				<div>
					<strong>Modelo 3D</strong>
					<span>{store.hasModel ? `${store.versions.join(', ')} cargado` : 'Requerido para presupuesto y auditoría'}</span>
				</div>
			</div>
			<div class="st" class:done={store.hasCad}>
				<span class="st-num">{store.hasCad ? '✓' : '2'}</span>
				<div>
					<strong>Plano 2D (DXF)</strong>
					<span>{store.hasCad ? `${inp?.cad.levels.length ?? store.summary?.cad_levels.length} nivel(es)` : 'Opcional · cruce 2D/3D'}</span>
				</div>
			</div>
			<div class="st" class:done={store.hasPreliminary}>
				<span class="st-num">{store.hasPreliminary ? '✓' : '3'}</span>
				<div>
					<strong>Excel preliminar</strong>
					<span>{store.hasPreliminary ? `${inp?.preliminary.rows ?? ''} filas` : 'Opcional · partidas y omisiones'}</span>
				</div>
			</div>
			<div class="st" class:done={store.hasControl}>
				<span class="st-num">{store.hasControl ? '✓' : '4'}</span>
				<div>
					<strong>Control S10</strong>
					<span>{store.hasControl ? `${inp?.control.rows ?? ''} filas` : 'Opcional · contraste final'}</span>
				</div>
			</div>
		</div>
	</section>

	{#if !store.hasModel}
		<div class="banner warn">
			<Icon name="alert" size={18} />
			<span>
				<b>Falta el Paso 1 (Modelo 3D):</b> sin una versión sincronizada desde Revit o cargada en JSON (<code class="mono">v1.json</code>), las pestañas <i>Resumen</i>, <i>Presupuesto 5D</i>, <i>Cambios</i> y <i>Escenarios</i> permanecen en espera.
			</span>
		</div>
	{/if}

	<!-- Grid principal de 4 pasos ordenados -->
	<div class="steps-grid">
		<!-- PASO 1: MODELO 3D -->
		<section class="card card-pad step-card" class:loaded={store.hasModel} class:attention={!store.hasModel}>
			<div class="step-head">
				<div class="row">
					<span class="step-tag">Paso 1</span>
					<h3>Modelo 3D (Revit o JSON)</h3>
				</div>
				{#if store.hasModel}
					<span class="chip ok"><Icon name="check-circle" size={12} /> {store.versions.length} versión(es)</span>
				{:else}
					<span class="chip medium"><Icon name="alert" size={12} /> Requerido</span>
				{/if}
			</div>
			<p class="muted desc">
				Sincroniza directo desde el plugin de <b>Revit</b> (Número de proyecto <code class="mono">{store.id}</code>) o sube <code class="mono">v1.json</code> / <code class="mono">v2.json</code>.
			</p>

			{#if inp?.versions.length}
				<div class="loaded-list">
					{#each inp.versions as v}
						<div class="loaded-row">
							<div class="linfo">
								<div class="row tight">
									<strong class="mono">{v.version}</strong>
									<span class="chip">{v.elements} elem.</span>
									<span class="num strong">{soles(v.total_cost_pen)}</span>
								</div>
								<span class="faint small">{v.source}{v.timestamp ? ` · ${dateTime(v.timestamp)}` : ''}</span>
							</div>
							<div class="row tight">
								<button class="btn small ghost" onclick={() => openPreview('model', v.version)} title="Ver elementos">
									<Icon name="eye" size={14} /> Ver
								</button>
								<a class="btn small ghost" href={api.downloadUrl.model(store.id, v.version)} download title="Descargar JSON">
									<Icon name="download" size={14} />
								</a>
							</div>
						</div>
					{/each}
				</div>
			{/if}

			{#if store.hasModel}
				<label class="row tight small" style="margin: 4px 0 8px; cursor: pointer;">
					<input type="checkbox" bind:checked={mergeJson} />
					<span>Agregar disciplina a <b>{store.version}</b> (federar sin reemplazar)</span>
				</label>
			{/if}

			<FilePick
				label={mergeJson && store.hasModel ? `Agregar disciplina JSON a ${store.version}` : store.hasModel ? 'Subir otra versión (v2.json…)' : 'Subir modelo JSON (v1.json)'}
				accept=".json"
				compact={store.hasModel}
				busy={busy === 'json'}
				onfile={onJson}
			/>

			<div class="row foot-actions">
				<button class="btn small ghost" onclick={copyId}>
					<Icon name="copy" size={13} /> Copiar ID para Revit
				</button>
				{#if store.hasModel}
					<span class="spacer"></span>
					<a class="btn small primary" href="/p/{store.id}">Ver Resumen →</a>
				{/if}
			</div>
		</section>

		<!-- PASO 2: PLANO DXF -->
		<section class="card card-pad step-card" class:loaded={store.hasCad}>
			<div class="step-head">
				<div class="row">
					<span class="step-tag">Paso 2</span>
					<h3>Plano 2D DXF (por nivel)</h3>
				</div>
				{#if store.hasCad}
					<span class="chip ok"><Icon name="check-circle" size={12} /> {inp?.cad.total_elements ?? ''} elem.</span>
				{:else}
					<span class="chip">Pendiente</span>
				{/if}
			</div>
			<p class="muted desc">
				Capas <code class="mono">MUROS</code>, <code class="mono">COLUMNAS</code> y <code class="mono">LOSAS</code> en metros. También puedes enviarlo desde AutoCAD (<code class="mono">KIPUSYNC</code>).
			</p>

			{#if inp?.cad.loaded}
				<div class="loaded-list">
					<div class="loaded-row">
						<div class="linfo">
							<div class="row tight">
								{#each inp.cad.levels as lv}
									<span class="chip ok">{lv.level}: {lv.elements} elem.</span>
								{/each}
							</div>
							{#if inp.cad.timestamp}
								<span class="faint small">Última carga: {dateTime(inp.cad.timestamp)}</span>
							{/if}
						</div>
						<div class="row tight">
							<button class="btn small ghost" onclick={() => openPreview('cad')} title="Ver elementos 2D">
								<Icon name="eye" size={14} /> Ver
							</button>
							<a class="btn small ghost" href={api.downloadUrl.cad(store.id)} download title="Descargar JSON 2D">
								<Icon name="download" size={14} />
							</a>
						</div>
					</div>
				</div>
			{/if}

			<FilePick
				label={store.hasCad ? 'Agregar o reemplazar nivel (.dxf)' : 'Subir plano DXF'}
				accept=".dxf"
				compact={store.hasCad}
				busy={busy === 'dxf'}
				onfile={onDxf}
			>
				<label>Nivel
					<input list="levels" bind:value={level} />
					<datalist id="levels">{#each levels as l}<option value={l}></option>{/each}</datalist>
				</label>
				<label>Cota (m) <input type="number" step="0.01" bind:value={elevation} /></label>
				<label>Altura (m) <input type="number" step="0.01" min="0.5" bind:value={height} /></label>
				<label>Losa (m) <input type="number" step="0.01" min="0" placeholder="opc." bind:value={slab} /></label>
			</FilePick>

			{#if store.hasCad}
				<div class="row foot-actions">
					<span class="spacer"></span>
					<a class="btn small" href="/p/{store.id}/modelo">
						<Icon name="box" size={13} /> Abrir en Visor 3D →
					</a>
				</div>
			{/if}
		</section>

		<!-- PASO 3: PRESUPUESTO PRELIMINAR -->
		<section class="card card-pad step-card" class:loaded={store.hasPreliminary}>
			<div class="step-head">
				<div class="row">
					<span class="step-tag">Paso 3</span>
					<h3>Presupuesto preliminar (Excel)</h3>
				</div>
				{#if store.hasPreliminary}
					<span class="chip ok"><Icon name="check-circle" size={12} /> {inp?.preliminary.rows ?? 0} filas</span>
				{:else}
					<span class="chip">Pendiente</span>
				{/if}
			</div>
			<p class="muted desc">
				Excel del proyectista en texto libre. El sistema clasifica cada línea contra el catálogo y marca las dudosas para revisión del ingeniero.
			</p>

			{#if inp?.preliminary.loaded}
				<div class="loaded-list">
					<div class="loaded-row">
						<div class="linfo">
							<div class="row tight">
								<span class="chip ok">{inp.preliminary.accepted + inp.preliminary.confirmed} listas</span>
								{#if pendingCount > 0}
									<span class="chip medium">{pendingCount} por confirmar</span>
								{:else}
									<span class="chip">0 pendientes</span>
								{/if}
							</div>
							<span class="faint small">
								{inp.preliminary.accepted} auto · {inp.preliminary.confirmed} confirmadas · {inp.preliminary.review} en revisión · {inp.preliminary.no_match} sin match
							</span>
						</div>
						<div class="row tight">
							<button class="btn small ghost" onclick={() => openPreview('preliminary')} title="Ver filas clasificadas">
								<Icon name="eye" size={14} /> Ver
							</button>
							{#if inp.preliminary.has_file}
								<a class="btn small ghost" href={api.downloadUrl.preliminary(store.id)} download title="Descargar Excel original">
									<Icon name="download" size={14} />
								</a>
							{/if}
						</div>
					</div>
				</div>
			{/if}

			<FilePick
				label={store.hasPreliminary ? 'Reemplazar Excel preliminar' : 'Subir Excel preliminar'}
				accept=".xlsx"
				compact={store.hasPreliminary}
				busy={busy === 'preliminary'}
				onfile={(f) => onExcel('preliminary', f)}
			/>

			{#if store.hasPreliminary}
				<div class="row foot-actions">
					<span class="spacer"></span>
					<a class="btn small" href="/p/{store.id}/auditoria">
						<Icon name="shield" size={13} />
						{pendingCount > 0 ? `Revisar ${pendingCount} filas en Auditoría →` : 'Ir a Auditoría →'}
					</a>
				</div>
			{/if}
		</section>

		<!-- PASO 4: PRESUPUESTO DE CONTROL S10 -->
		<section class="card card-pad step-card" class:loaded={store.hasControl}>
			<div class="step-head">
				<div class="row">
					<span class="step-tag">Paso 4</span>
					<h3>Presupuesto de control (S10 / Excel)</h3>
				</div>
				{#if store.hasControl}
					<span class="chip ok"><Icon name="check-circle" size={12} /> {inp?.control.rows ?? 0} filas</span>
				{:else}
					<span class="chip">Pendiente</span>
				{/if}
			</div>
			<p class="muted desc">
				Presupuesto manual de referencia para contrastar metrados y montos partida por partida contra el cálculo determinista BIM.
			</p>

			{#if inp?.control.loaded}
				<div class="loaded-list">
					<div class="loaded-row">
						<div class="linfo">
							<strong>{inp.control.rows} partidas de control</strong>
							<span class="faint small">Guardado en el servidor para Contraste S10</span>
						</div>
						<div class="row tight">
							<button class="btn small ghost" onclick={() => openPreview('control')} title="Ver presupuesto de control">
								<Icon name="eye" size={14} /> Ver
							</button>
							{#if inp.control.has_file}
								<a class="btn small ghost" href={api.downloadUrl.control(store.id)} download title="Descargar Excel de control">
									<Icon name="download" size={14} />
								</a>
							{/if}
						</div>
					</div>
				</div>
			{/if}

			<FilePick
				label={store.hasControl ? 'Reemplazar Excel de control' : 'Subir presupuesto de control'}
				accept=".xlsx"
				compact={store.hasControl}
				busy={busy === 'control'}
				onfile={(f) => onExcel('control', f)}
			/>

			{#if store.hasControl}
				<div class="row foot-actions">
					<span class="spacer"></span>
					<a class="btn small" href="/p/{store.id}/contraste">
						<Icon name="scale" size={13} /> Ver Contraste S10 →
					</a>
				</div>
			{/if}
		</section>
	</div>

	<!-- CONFIGURACIÓN GLOBAL: LIBRO DEL EQUIPO / CATÁLOGO APUs -->
	<section class="card card-pad team-card">
		<div class="team-grid">
			<div class="grid-tight">
				<div class="row">
					<span class="step-tag global">Catálogo global</span>
					<h3>Libro del equipo (Google Sheets → .xlsx)</h3>
					{#if inp?.team.loaded}
						<span class="chip ok"><Icon name="check-circle" size={12} /> {inp.team.apus} APUs</span>
					{:else if inp}
						<span class="chip">{inp.team.apus} APUs (base)</span>
					{/if}
				</div>
				<p class="muted desc">
					Actualiza el catálogo de APUs, partidas fantasma, escenarios, errores sembrados y (si trae pestañas de presupuesto) carga automáticamente preliminar y control en este proyecto.
				</p>
				{#if inp}
					<div class="row tight">
						<span class="chip">{inp.team.apus} APUs</span>
						<span class="chip">{inp.team.scenarios} escenarios</span>
						<span class="chip">{inp.team.seeded_errors} errores sembrados</span>
						{#if inp.team.source_file}
							<span class="faint small mono">{inp.team.source_file}</span>
						{/if}
					</div>
				{/if}
				<div class="row tight">
					<button class="btn small" onclick={() => openPreview('catalog')}>
						<Icon name="eye" size={14} /> Ver catálogo de APUs
					</button>
					{#if inp?.team.has_file}
						<a class="btn small" href={api.downloadUrl.teamData()} download>
							<Icon name="download" size={14} /> Descargar libro (.xlsx)
						</a>
					{/if}
				</div>
			</div>

			<div>
				<FilePick
					label={inp?.team.loaded ? 'Actualizar libro del equipo' : 'Subir libro del equipo (.xlsx)'}
					accept=".xlsx"
					busy={busy === 'team'}
					onfile={onTeam}
				/>
			</div>
		</div>
	</section>

	{#if dxfReport}
		<section class="card card-pad result">
			<div class="row">
				<h3>Resultado de validación DXF</h3>
				<span class="faint">{dxfReport.file_name} · unidades: {dxfReport.units}</span>
				<span class="spacer"></span>
				{#each Object.entries(dxfReport.layers) as [layer, n]}<span class="chip">{layer}: {n}</span>{/each}
			</div>
			<Messages errors={dxfReport.errors} warnings={dxfReport.warnings} okText="El plano cumple todas las reglas." />
			{#if pendingDxf && !dxfReport.ok && dxfReport.elements > 0}
				<div class="row">
					<button class="btn" onclick={() => loadDxf(false)} disabled={busy === 'dxf'}>
						Cargar igual ({dxfReport.elements} elementos válidos)
					</button>
					<span class="faint small">Lo recomendable es corregir el DXF y volver a subirlo.</span>
				</div>
			{/if}
		</section>
	{/if}

	{#if teamReport}
		<section class="card card-pad result">
			<div class="row">
				<h3>Validación del libro del equipo</h3>
				<span class="chip" class:high={teamReport.total_errores > 0} class:ok={teamReport.total_errores === 0}>
					{teamReport.total_errores} error(es)
				</span>
				<span class="chip medium">{teamReport.total_avisos} aviso(s)</span>
				{#if teamLoaded}
					<span class="spacer"></span>
					<span class="faint small">
						Cargado: {teamLoaded.apus} APUs · {teamLoaded.scenarios} escenarios · {teamLoaded.seeded_errors} errores sembrados
					</span>
				{/if}
			</div>
			<div class="tabs-report">
				{#each teamReport.pestanas as t}
					<Messages title={t.pestana} subtitle={t.responsable} errors={t.errores} warnings={t.avisos} />
				{/each}
			</div>
		</section>
	{/if}
</div>

<DataPreviewModal data={preview} loading={previewLoading} onclose={() => ((preview = null), (previewLoading = false))} />

<style>
	.stepper-card {
		display: grid;
		gap: 14px;
	}
	.st-head p {
		margin: 3px 0 0;
	}
	.stepper {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 10px;
	}
	.st {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 10px 12px;
		border-radius: var(--radius-sm);
		background: var(--surface-2);
		border: 1px solid var(--border);
	}
	.st.done {
		background: var(--ok-soft);
		border-color: var(--ok-border);
	}
	.st.req {
		background: var(--medium-soft);
		border-color: var(--medium-border);
	}
	.st-num {
		width: 24px;
		height: 24px;
		border-radius: 50%;
		display: grid;
		place-items: center;
		font-size: 0.78rem;
		font-weight: 700;
		background: var(--surface);
		border: 1px solid var(--border-strong);
		color: var(--text-2);
		flex-shrink: 0;
	}
	.st.done .st-num {
		background: var(--ok);
		border-color: var(--ok);
		color: #fff;
	}
	.st.req .st-num {
		background: var(--medium);
		border-color: var(--medium);
		color: #fff;
	}
	.st strong {
		display: block;
		font-size: 0.84rem;
	}
	.st span {
		display: block;
		font-size: 0.75rem;
		color: var(--text-2);
	}

	.steps-grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 16px;
	}
	.step-card {
		display: flex;
		flex-direction: column;
		gap: 12px;
	}
	.step-card.loaded {
		border-top: 3px solid var(--ok);
	}
	.step-card.attention {
		border-top: 3px solid var(--medium);
	}
	.step-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		flex-wrap: wrap;
	}
	.step-tag {
		font-size: 0.7rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.05em;
		padding: 2px 7px;
		border-radius: 5px;
		background: var(--brand);
		color: #fff;
	}
	.step-tag.global {
		background: var(--brand-2);
	}
	.desc {
		margin: 0;
		font-size: 0.85rem;
	}
	code {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 4px;
		padding: 0 5px;
	}
	.loaded-list {
		display: grid;
		gap: 6px;
	}
	.loaded-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		padding: 9px 11px;
		border-radius: var(--radius-sm);
		background: var(--surface-2);
		border: 1px solid var(--border);
	}
	.linfo {
		display: grid;
		gap: 3px;
		min-width: 0;
	}
	.tight {
		gap: 6px;
	}
	.strong {
		font-weight: 650;
		font-size: 0.88rem;
	}
	.small {
		font-size: 0.78rem;
	}
	.foot-actions {
		margin-top: auto;
		padding-top: 4px;
	}

	.team-grid {
		display: grid;
		grid-template-columns: minmax(0, 1.3fr) minmax(260px, 0.9fr);
		gap: 18px;
		align-items: center;
	}
	.grid-tight {
		display: grid;
		gap: 9px;
	}
	.result {
		display: grid;
		gap: 10px;
	}
	.tabs-report {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
		gap: 10px;
	}

	@media (max-width: 980px) {
		.stepper {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.steps-grid,
		.team-grid {
			grid-template-columns: 1fr;
		}
	}
	@media (max-width: 560px) {
		.stepper {
			grid-template-columns: 1fr;
		}
	}
</style>
