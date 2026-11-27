<script lang="ts">
	import { page } from '$app/state';
	import { api } from '$lib/api/client';
	import type { Alert, ExamResult, PreliminaryLine, SecondOpinion, Severity } from '$lib/api/types';
	import AlertItem from '$lib/components/AlertItem.svelte';
	import Confidence from '$lib/components/Confidence.svelte';
	import Empty from '$lib/components/Empty.svelte';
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

	let lines = $state<PreliminaryLine[] | null>(null);
	let exam = $state<ExamResult | null>(null);
	let picks = $state<Record<number, string>>({});
	let opinions = $state<Record<number, SecondOpinion | 'loading'>>({});

	const alerts = $derived(store.audit?.alerts ?? []);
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

	$effect(() => {
		void store.revision;
		if (!store.hasModel) return;
		api.exam(store.id, store.version).then((e) => (exam = e)).catch(() => (exam = null));
		if (store.summary?.has_preliminary)
			api.preliminary(store.id).then((l) => (lines = l)).catch(() => (lines = null));
	});

	function idsOf(a: Alert): string[] {
		return [...new Set([...(a.element_ids ?? []), ...(a.element_id ? [a.element_id] : [])])];
	}

	function focus(a: Alert) {
		activeId = a.id;
		store.highlight(idsOf(a));
	}

	async function confirm(line: PreliminaryLine) {
		const code = picks[line.row] ?? line.classification.evidence.candidates[0]?.code;
		if (!code) return;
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
</script>

{#if !store.hasModel}
	<Empty title="Sin modelo para auditar" text="Sincroniza desde Revit o carga un modelo en la pestaña Datos." />
{:else}
	<div class="layout">
		<div class="grid">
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

			{#if pending.length}
				<section class="card card-pad">
					<div class="section-title">
						<h3>Líneas del Excel por confirmar</h3>
						<span class="faint">human-in-the-loop: la IA propone, el ingeniero aprueba</span>
					</div>
					<div class="scroll-x"><table>
						<thead>
							<tr><th>Fila</th><th>Texto del proyectista</th><th>Confianza</th><th>Partida</th><th></th></tr>
						</thead>
						<tbody>
							{#each pending as l (l.row)}
								{@const op = opinions[l.row]}
								<tr>
									<td class="mono">{l.row}</td>
									<td>
										<div>{l.description_raw}</div>
										<div class="faint small">{qty(l.quantity, l.unit_raw ?? '')} · {STATUS_LABEL[l.classification.status]}</div>
										{#if op && op !== 'loading'}
											<div class="opinion">
												<span class="chip ai">✦ IA</span>
												{op.available ? (op.code ? `${op.code} — ${op.reason ?? ''}` : `Ninguna candidata: ${op.reason ?? ''}`) : op.note}
											</div>
										{/if}
									</td>
									<td><Confidence value={l.classification.confidence} review /></td>
									<td>
										<select
											value={picks[l.row] ?? l.classification.evidence.candidates[0]?.code}
											onchange={(e) => (picks[l.row] = e.currentTarget.value)}
										>
											{#each l.classification.evidence.candidates as c}
												<option value={c.code}>{c.code} · {c.name} ({Math.round(c.similarity * 100)} %)</option>
											{/each}
										</select>
									</td>
									<td class="actions">
										<button class="btn small" onclick={() => ask(l)} disabled={op === 'loading'}>
											{op === 'loading' ? 'Consultando…' : 'Segunda opinión IA'}
										</button>
										<button class="btn small primary" onclick={() => confirm(l)}>Confirmar</button>
									</td>
								</tr>
							{/each}
						</tbody>
					</table></div>
				</section>
			{/if}

			{#if exam && exam.total}
				<details class="card card-pad exam" open={exam.detected < exam.total}>
					<summary>
						<strong>Autoevaluación con los errores sembrados</strong>
						<span class="chip" class:ok={exam.detected === exam.total} class:high={exam.detected < exam.total}>{exam.detected}/{exam.total} detectados</span>
					</summary>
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
											<span class="chip ok">✓ {it.alert_id}</span>
											{#if it.detected_impact_pen}<span class="faint small">{soles(it.detected_impact_pen)}</span>{/if}
											{#if it.impact_matches === false}<span class="chip medium">impacto distinto</span>{/if}
										{:else}
											<span class="chip high">✗ no detectado</span>
										{/if}
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</details>
			{/if}
		</div>

		<aside class="card side">
			<Viewer3D {elements} selected={store.selection} onselect={(id) => store.highlight(id ? [id] : [])} height="calc(100vh - 230px)" />
			{#if store.selection.length}
				<div class="row sel">
					<span>Seleccionado: <b class="mono">{store.selection.map((s) => `#${s}`).join(', ')}</b></span>
					<span class="spacer"></span>
					<button class="btn small ghost" onclick={() => ((store.selection = []), (activeId = null))}>Limpiar</button>
				</div>
			{/if}
		</aside>
	</div>
{/if}

<style>
	.layout {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(360px, 0.8fr);
		gap: 16px;
		align-items: start;
	}
	.side {
		padding: 10px;
		position: sticky;
		top: 64px;
	}
	.sel {
		padding: 8px 6px 2px;
		font-size: 0.88rem;
	}
	.seg {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
	}
	.seg button {
		font: inherit;
		border: 1px solid var(--border);
		background: var(--surface-2);
		border-radius: 999px;
		padding: 4px 12px;
		cursor: pointer;
		color: var(--text-2);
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
	}
	.check input {
		height: auto;
	}
	input[type='search'] {
		width: min(320px, 100%);
	}
	.small {
		font-size: 0.8rem;
	}
	.opinion {
		margin-top: 6px;
		font-size: 0.85rem;
		color: var(--ai);
	}
	.actions {
		display: flex;
		gap: 6px;
		flex-wrap: wrap;
	}
	td select {
		max-width: 300px;
	}
	.exam summary {
		display: flex;
		gap: 10px;
		align-items: center;
		cursor: pointer;
		margin-bottom: 8px;
	}
	@media (max-width: 1100px) {
		.layout {
			grid-template-columns: 1fr;
		}
		.side {
			position: static;
		}
	}
</style>
