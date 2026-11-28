<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { APU, Alert, ExamResult, PreliminaryLine, SecondOpinion, Severity } from '$lib/api/types';
	import AlertItem from '$lib/components/AlertItem.svelte';
	import Confidence from '$lib/components/Confidence.svelte';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import { qty, soles } from '$lib/format';
	import { ALERT_FAMILY, FAMILY_LABEL, STATUS_LABEL } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText, toast } from '$lib/stores/toast.svelte';
	import Viewer3D from '$lib/viewer/Viewer3D.svelte';

	type Family = keyof typeof FAMILY_LABEL;
	const store = useProject();

	let family = $state<Family | 'todas'>((page.url.searchParams.get('f') as Family) ?? 'todas');
	let severity = $state<Severity | 'todas'>('todas');
	let onlyReview = $state(false);
	let search = $state('');
	let activeId = $state<string | null>(null);

	let catalog = $state<APU[]>([]);
	let lines = $state<PreliminaryLine[] | null>(null);
	let prelimAlerts = $state<Alert[]>([]);
	let exam = $state<ExamResult | null>(null);
	let picks = $state<Record<number, string>>({});
	let opinions = $state<Record<number, SecondOpinion | 'loading'>>({});
	let batchLoading = $state(false);

	const alerts = $derived(store.hasModel ? (store.audit?.alerts ?? []) : prelimAlerts);
	const filtered = $derived(
		alerts.filter(
			(a) =>
				(family === 'todas' || ALERT_FAMILY[a.type] === family) &&
				(severity === 'todas' || a.severity === severity) &&
				(!onlyReview || a.requires_engineer_review) &&
				(!search || `${a.message} ${a.part_code ?? ''} ${a.element_id ?? ''}`.toLowerCase().includes(search.toLowerCase()))
		)
	);
	const counts = $derived(
		Object.fromEntries((Object.keys(FAMILY_LABEL) as Family[]).map((f) => [f, alerts.filter((a) => ALERT_FAMILY[a.type] === f).length]))
	);
	const pending = $derived((lines ?? []).filter((l) => l.classification.status === 'review' || l.classification.status === 'no_match'));
	const elements = $derived([...(store.model?.elements ?? []), ...(store.cad?.elements ?? [])]);

	onMount(() => {
		api.catalog().then((c) => (catalog = c)).catch(() => (catalog = []));
	});

	$effect(() => {
		void store.revision;
		if (store.summary?.has_preliminary) {
			api.preliminary(store.id).then((l) => (lines = l)).catch(() => (lines = null));
			if (!store.hasModel) {
				api.preliminaryAudit(store.id).then((a) => (prelimAlerts = a)).catch(() => (prelimAlerts = []));
			}
		} else {
			lines = null;
			prelimAlerts = [];
		}
		if (store.hasModel) {
			api.exam(store.id, store.version).then((e) => (exam = e)).catch(() => (exam = null));
		} else {
			exam = null;
		}
	});

	function idsOf(a: Alert): string[] {
		return [...new Set([...(a.element_ids ?? []), ...(a.element_id ? [a.element_id] : [])])];
	}

	function focus(a: Alert) {
		activeId = a.id;
		store.highlight(idsOf(a));
	}

	function selectedCode(line: PreliminaryLine): string {
		return picks[line.row] ?? line.classification.evidence.candidates[0]?.code ?? '';
	}

	async function confirm(line: PreliminaryLine) {
		const code = selectedCode(line);
		if (!code) {
			toast('Elige una partida del desplegable antes de confirmar.', 'error');
			return;
		}
		try {
			await api.confirm(store.id, line.row, code);
			toast(`Fila ${line.row} confirmada como ${code}. Auditoría actualizada.`, 'ok');
			await store.load();
		} catch (e) {
			toast(errorText(e), 'error');
		}
	}

	async function ask(line: PreliminaryLine) {
		opinions[line.row] = 'loading';
		try {
			const op = await api.secondOpinion(store.id, line.row);
			opinions[line.row] = op;
			if (op.code) picks[line.row] = op.code;
		} catch (e) {
			delete opinions[line.row];
			toast(errorText(e), 'error');
		}
	}

	async function assistAll() {
		if (!pending.length || batchLoading) return;
		batchLoading = true;
		for (const l of pending) opinions[l.row] = 'loading';
		try {
			const results = await api.aiAssistPreliminary(store.id);
			let suggested = 0;
			for (const op of results) {
				opinions[op.row] = op;
				if (op.code) {
					picks[op.row] = op.code;
					suggested++;
				}
			}
			toast(
				suggested > 0
					? `Gemini sugirió partida para ${suggested} de ${results.length} fila(s). Revisa y pulsa Confirmar.`
					: 'Gemini completó la revisión. Revisa las observaciones por fila.',
				'ok'
			);
		} catch (e) {
			for (const l of pending) {
				if (opinions[l.row] === 'loading') delete opinions[l.row];
			}
			toast(errorText(e), 'error');
		} finally {
			batchLoading = false;
		}
	}
</script>

{#if !store.hasModel && !store.hasPreliminary}
	<Empty
		icon="shield"
		title="Sin datos para auditar"
		text="Sincroniza el modelo 3D (Revit o JSON) o sube un Excel preliminar en Centro de datos para iniciar la auditoría."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
{:else}
	{#if !store.hasModel}
		<div class="banner warn" style="margin-bottom: 16px;">
			<Icon name="alert" size={18} />
			<span>
				<b>Auditoría parcial (sin modelo 3D):</b> ya puedes revisar y confirmar las filas de tu Excel preliminar. Para detectar duplicidades 3D, desfases 2D/3D y partidas fantasma, sube el modelo 3D en Centro de datos.
			</span>
			<span class="spacer"></span>
			<a class="btn small primary" href="/p/{store.id}/datos">Cargar modelo 3D →</a>
		</div>
	{/if}

	<div class:layout={store.hasModel} class:grid={!store.hasModel}>
		<div class="grid">
			{#if store.hasModel || alerts.length > 0}
				<section class="card card-pad">
					<div class="filters row">
						<div class="seg" role="group" aria-label="Familia de alerta">
							<button class:on={family === 'todas'} onclick={() => (family = 'todas')}>Todas <b>{alerts.length}</b></button>
							{#each Object.entries(FAMILY_LABEL) as [k, label]}
								<button class:on={family === k} onclick={() => (family = k as Family)}>{label} <b>{counts[k]}</b></button>
							{/each}
						</div>
					</div>
					<div class="row filters2">
						<select bind:value={severity} aria-label="Severidad">
							<option value="todas">Toda severidad</option>
							<option value="high">Alta</option>
							<option value="medium">Media</option>
							<option value="low">Baja</option>
						</select>
						<label class="check"><input type="checkbox" bind:checked={onlyReview} /> Solo las que requieren revisión</label>
						<span class="spacer"></span>
						<input type="search" placeholder="Buscar ElementId, partida o texto…" bind:value={search} />
					</div>
				</section>

				{#each filtered as a (a.id)}
					<AlertItem alert={a} active={activeId === a.id} onfocus={focus} />
				{:else}
					<p class="muted">No hay alertas con estos filtros.</p>
				{/each}
			{/if}

			{#if pending.length}
				<section class="card card-pad">
					<div class="section-title">
						<h3>Líneas del Excel por confirmar ({pending.length})</h3>
						<span class="faint small">human-in-the-loop: la IA propone, el ingeniero aprueba</span>
						<span class="spacer"></span>
						<button
							class="btn small ai-action"
							onclick={assistAll}
							disabled={batchLoading || !store.aiEnabled}
							title={store.aiEnabled
								? 'Consultar a Gemini sobre todas las filas pendientes'
								: 'Configura GEMINI_API_KEY en backend/.env para activar asistencia masiva'}
						>
							<Icon name="sparkles" size={13} />
							{#if batchLoading}
								Consultando Gemini…
							{:else if store.aiEnabled}
								Asistir pendientes con Gemini
							{:else}
								Gemini desactivado
							{/if}
						</button>
					</div>

					<div class="scroll-x">
						<table>
							<thead>
								<tr>
									<th>Fila</th>
									<th>Texto del proyectista</th>
									<th>Confianza</th>
									<th>Partida asignada</th>
									<th>Acciones</th>
								</tr>
							</thead>
							<tbody>
								{#each pending as l (l.row)}
									{@const op = opinions[l.row]}
									{@const candCodes = new Set(l.classification.evidence.candidates.map((c) => c.code))}
									<tr>
										<td class="mono">{l.row}</td>
										<td>
											<div>{l.description_raw}</div>
											<div class="faint small">{qty(l.quantity, l.unit_raw ?? '')} · {STATUS_LABEL[l.classification.status]}</div>
											{#if op && op !== 'loading'}
												<div class="opinion">
													<span class="chip ai"><Icon name="sparkles" size={11} /> IA</span>
													{op.available
														? op.code
															? `${op.code} — ${op.reason ?? ''}`
															: `Ninguna candidata: ${op.reason ?? ''}`
														: op.note}
												</div>
											{/if}
										</td>
										<td><Confidence value={l.classification.confidence} review /></td>
										<td>
											<select
												value={selectedCode(l)}
												onchange={(e) => (picks[l.row] = e.currentTarget.value)}
												aria-label="Seleccionar partida para fila {l.row}"
											>
												{#if !l.classification.evidence.candidates.length && !picks[l.row]}
													<option value="">— Elegir partida del catálogo —</option>
												{/if}
												{#if l.classification.evidence.candidates.length}
													<optgroup label="Candidatas sugeridas">
														{#each l.classification.evidence.candidates as c}
															<option value={c.code}>{c.code} · {c.name} ({Math.round(c.similarity * 100)} %)</option>
														{/each}
													</optgroup>
												{/if}
												{#if catalog.length}
													<optgroup label="Catálogo completo">
														{#each catalog.filter((a) => !candCodes.has(a.code)) as a}
															<option value={a.code}>{a.code} · {a.name} ({a.unit})</option>
														{/each}
													</optgroup>
												{/if}
											</select>
										</td>
										<td class="actions">
											<button
												class="btn small"
												onclick={() => ask(l)}
												disabled={op === 'loading' || !store.aiEnabled}
												title={store.aiEnabled ? 'Pedir segunda opinión a Gemini' : 'Requiere GEMINI_API_KEY en backend/.env'}
											>
												<Icon name="sparkles" size={12} />
												{op === 'loading' ? 'Consultando…' : 'Opinión IA'}
											</button>
											<button class="btn small primary" onclick={() => confirm(l)} disabled={!selectedCode(l)}>
												<Icon name="check" size={12} /> Confirmar
											</button>
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				</section>
			{:else if lines && lines.length > 0 && !store.hasModel}
				<section class="card card-pad">
					<div class="section-title">
						<h3>Presupuesto preliminar clasificado ({lines.length} filas)</h3>
						<span class="chip ok"><Icon name="check-circle" size={12} /> Todas las filas confirmadas o aceptadas</span>
					</div>
					<div class="scroll-x">
						<table>
							<thead>
								<tr><th>Fila</th><th>Descripción</th><th class="num">Metrado</th><th>Partida</th><th>Estado</th></tr>
							</thead>
							<tbody>
								{#each lines as l}
									<tr>
										<td class="mono">{l.row}</td>
										<td>{l.description_raw}</td>
										<td class="num">{qty(l.quantity, l.unit_raw ?? '')}</td>
										<td><span class="mono">{l.classification.code ?? '—'}</span> · {l.classification.name ?? ''}</td>
										<td><span class="chip ok">{STATUS_LABEL[l.classification.status]}</span></td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				</section>
			{/if}

			{#if exam && exam.total}
				<details class="card card-pad exam" open={exam.detected < exam.total}>
					<summary>
						<strong>Autoevaluación con los errores sembrados</strong>
						<span class="chip" class:ok={exam.detected === exam.total} class:high={exam.detected < exam.total}>
							{exam.detected}/{exam.total} detectados
						</span>
					</summary>
					<div class="scroll-x">
						<table>
							<thead><tr><th>ID</th><th>Error sembrado</th><th>Esperado</th><th>Resultado</th></tr></thead>
							<tbody>
								{#each exam.items as it}
									<tr>
										<td class="mono">{it.seeded.id}</td>
										<td>{it.seeded.description}</td>
										<td class="muted">{it.seeded.expected}</td>
										<td>
											{#if it.detected}
												<span class="chip ok"><Icon name="check" size={11} /> {it.alert_id}</span>
												{#if it.detected_impact_pen}<span class="faint small"> {soles(it.detected_impact_pen)}</span>{/if}
												{#if it.impact_matches === false}<span class="chip medium">impacto distinto</span>{/if}
											{:else}
												<span class="chip high"><Icon name="x" size={11} /> no detectado</span>
											{/if}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				</details>
			{/if}
		</div>

		{#if store.hasModel}
			<aside class="card side">
				<Viewer3D {elements} selected={store.selection} onselect={(id) => store.highlight(id ? [id] : [])} height="calc(100vh - 210px)" />
				{#if store.selection.length}
					<div class="row sel">
						<span>Seleccionado: <b class="mono">{store.selection.map((s) => `#${s}`).join(', ')}</b></span>
						<span class="spacer"></span>
						<button class="btn small ghost" onclick={() => ((store.selection = []), (activeId = null))}>Limpiar</button>
					</div>
				{/if}
			</aside>
		{/if}
	</div>
{/if}

<style>
	.layout {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(350px, 0.78fr);
		gap: 16px;
		align-items: start;
	}
	.side {
		padding: 10px;
		position: sticky;
		top: 112px;
	}
	.sel {
		padding: 8px 6px 2px;
		font-size: 0.86rem;
	}
	.seg {
		display: flex;
		flex-wrap: wrap;
		gap: 5px;
	}
	.seg button {
		font: inherit;
		font-size: 0.82rem;
		border: 1px solid var(--border);
		background: var(--surface-2);
		border-radius: 999px;
		padding: 4px 12px;
		cursor: pointer;
		color: var(--text-2);
		transition: background 0.15s, border-color 0.15s, color 0.15s;
	}
	.seg button:hover {
		border-color: var(--border-strong);
		color: var(--text);
	}
	.seg button.on {
		background: var(--brand);
		border-color: var(--brand);
		color: #fff;
	}
	.seg b {
		margin-left: 4px;
	}
	.filters2 {
		margin-top: 10px;
	}
	.check {
		display: flex;
		align-items: center;
		gap: 6px;
		font-weight: 500;
		cursor: pointer;
	}
	.check input {
		height: auto;
	}
	input[type='search'] {
		width: min(300px, 100%);
	}
	.small {
		font-size: 0.78rem;
	}
	.ai-action {
		background: var(--ai-soft);
		border-color: var(--ai-border);
		color: var(--ai);
	}
	.ai-action:hover:not(:disabled) {
		background: #ede9fe;
		border-color: var(--ai);
	}
	.opinion {
		margin-top: 6px;
		font-size: 0.83rem;
		color: var(--ai);
		display: flex;
		align-items: center;
		gap: 6px;
		flex-wrap: wrap;
	}
	.actions {
		display: flex;
		gap: 6px;
		flex-wrap: wrap;
	}
	td select {
		max-width: 280px;
	}
	.exam summary {
		display: flex;
		gap: 10px;
		align-items: center;
		cursor: pointer;
		margin-bottom: 8px;
	}
	@media (max-width: 1180px) {
		.layout {
			grid-template-columns: 1fr;
		}
		.side {
			position: static;
		}
	}
</style>
