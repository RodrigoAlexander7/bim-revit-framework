<script lang="ts">
	import { untrack } from 'svelte';
	import { api } from '$lib/api/client';
	import type { AIText as AITextT, BudgetDiff, ElementChange } from '$lib/api/types';
	import AIText from '$lib/components/AIText.svelte';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { pct, qty, signedSoles, soles, trend } from '$lib/format';
	import { categoryLabel, GEOMETRY_LABEL } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText } from '$lib/stores/toast.svelte';
	import Viewer3D from '$lib/viewer/Viewer3D.svelte';

	const store = useProject();
	let from = $state<string | undefined>(undefined);
	let to = $state<string | undefined>(undefined);
	let diff = $state<BudgetDiff | null>(null);
	let report = $state<AITextT | null>(null);
	let loading = $state(false);
	let error = $state<string | null>(null);

	const STATUS = { added: 'Nuevo', removed: 'Eliminado', modified: 'Modificado' } as const;

	let picked = false; // si el usuario eligió versiones, no se las cambiamos al llegar una nueva
	let lastLoadedKey = '';

	$effect(() => {
		void store.revision;
		const vs = store.versions;
		if (vs.length < 2) return;
		untrack(() => {
			if (!picked || !to || !vs.includes(to)) to = vs.at(-1);
			if (!picked || !from || !vs.includes(from) || from === to) from = vs[vs.indexOf(to!) - 1] ?? vs[0];
			const key = `${from}::${to}::${vs.join(',')}`;
			if (key !== lastLoadedKey) {
				lastLoadedKey = key;
				load();
			}
		});
	});

	function choose(which: 'from' | 'to', v: string) {
		picked = true;
		if (which === 'from') from = v;
		else to = v;
		lastLoadedKey = `${from}::${to}::${store.versions.join(',')}`;
		load();
	}

	async function load() {
		if (!from || !to || from === to) return;
		loading = true;
		error = null;
		try {
			diff = await api.diff(store.id, from, to);
			report = null;
			report = await api.diffReport(store.id, from, to);
		} catch (e) {
			error = errorText(e);
		} finally {
			loading = false;
		}
	}

	function geometry(c: ElementChange): string {
		return Object.entries(c.geometry_changes)
			.map(([k, [a, b]]) => {
				const [label, unit] = GEOMETRY_LABEL[k] ?? [k, ''];
				return `${label} ${a ?? '—'} → ${b ?? '—'} ${unit}`;
			})
			.join(' · ');
	}
	const changedIds = $derived(diff?.element_changes.map((c) => c.element_id) ?? []);
</script>

{#if store.versions.length < 2}
	<Empty
		icon="diff"
		title="Se necesitan dos versiones para comparar"
		text="Sincroniza v1 y luego v2 desde Revit (o sube v1.json y v2.json en Centro de datos): el Budget Diff se calcula aquí automáticamente."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
{:else}
	<div class="row bar">
		<label>De
			<select value={from} onchange={(e) => choose('from', e.currentTarget.value)}>
				{#each store.versions as v}<option value={v}>{v}</option>{/each}
			</select>
		</label>
		<span class="arrow">→</span>
		<label>A
			<select value={to} onchange={(e) => choose('to', e.currentTarget.value)}>
				{#each store.versions as v}<option value={v}>{v}</option>{/each}
			</select>
		</label>
		{#if from === to}<span class="faint">Elige dos versiones distintas.</span>{/if}
		{#if loading}<span class="faint">Calculando…</span>{/if}
		{#if error}<span class="error">{error}</span>{/if}
	</div>

	{#if diff}
		<div class="kpis">
			<Kpi label="Total {diff.from_version}" value={soles(diff.total_before_pen)} />
			<Kpi label="Total {diff.to_version}" value={soles(diff.total_after_pen)} />
			<Kpi
				label="Variación exacta"
				value={signedSoles(diff.delta_pen)}
				hint={pct(diff.delta_pct, true)}
				tone={trend(diff.delta_pen) === 'up' ? 'up' : trend(diff.delta_pen) === 'down' ? 'down' : 'default'}
			/>
			<Kpi label="Elementos con cambios" value={String(diff.element_changes.length)} />
		</div>

		<div class="layout">
			<div class="grid">
				<AIText title="Informe ejecutivo del cambio" {report} loading={loading && !report} onrefresh={load} />

				<section class="card">
					<h3 class="pad">Cambios por elemento</h3>
					<table>
						<thead><tr><th>Elemento</th><th>Cambio</th><th>Geometría</th><th class="num">Antes</th><th class="num">Después</th><th class="num">Δ</th></tr></thead>
						<tbody>
							{#each diff.element_changes as c (c.element_id)}
								<tr class="clickable" class:sel={store.selection.includes(c.element_id)} onclick={() => store.highlight([c.element_id])}>
									<td><span class="mono">#{c.element_id}</span><div class="faint small">{categoryLabel(c.category)} · {c.level ?? ''}</div></td>
									<td><span class="chip" class:ok={c.status === 'added'} class:high={c.status === 'removed'}>{STATUS[c.status]}</span></td>
									<td class="small">{geometry(c)}</td>
									<td class="num">{soles(c.cost_before_pen)}</td>
									<td class="num">{soles(c.cost_after_pen)}</td>
									<td class="num strong">{signedSoles(c.delta_pen)}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</section>

				<section class="card">
					<h3 class="pad">Cambios por partida</h3>
					<table>
						<thead><tr><th>Partida</th><th class="num">Metrado antes</th><th class="num">Metrado después</th><th class="num">Δ</th></tr></thead>
						<tbody>
							{#each diff.code_changes as c (c.code)}
								<tr>
									<td><span class="mono">{c.code}</span> {c.name}</td>
									<td class="num">{qty(c.quantity_before, c.unit)}</td>
									<td class="num">{qty(c.quantity_after, c.unit)}</td>
									<td class="num strong">{signedSoles(c.delta_pen)}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</section>
			</div>
			<aside class="card side">
				<div class="row vhead">
					<strong>{diff.to_version}</strong><span class="faint">en rojo: lo que cambió</span>
					<span class="spacer"></span>
					<button class="btn small" onclick={() => store.highlight(changedIds)}>Resaltar todo en Revit</button>
				</div>
				<Viewer3D elements={store.model?.elements ?? []} selected={store.selection.length ? store.selection : changedIds} onselect={(id) => store.highlight(id ? [id] : [])} height="520px" />
			</aside>
		</div>
	{/if}
{/if}

<style>
	.bar {
		margin-bottom: 14px;
	}
	.bar label {
		grid-auto-flow: column;
		align-items: center;
		gap: 8px;
	}
	.arrow {
		color: var(--text-3);
	}
	.error {
		color: var(--high);
	}
	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
		gap: 14px;
		margin-bottom: 16px;
	}
	.layout {
		display: grid;
		grid-template-columns: minmax(0, 1.2fr) minmax(340px, 1fr);
		gap: 16px;
		align-items: start;
	}
	.pad {
		padding: 14px 16px 6px;
	}
	.side {
		padding: 10px;
		position: sticky;
		top: 64px;
	}
	.vhead {
		margin: 2px 4px 10px;
	}
	.clickable {
		cursor: pointer;
	}
	tr.sel td {
		background: var(--high-soft);
	}
	.small {
		font-size: 0.82rem;
	}
	.strong {
		font-weight: 650;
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
