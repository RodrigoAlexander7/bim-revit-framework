<script lang="ts">
	import Empty from '$lib/components/Empty.svelte';
	import { qty, soles, toNumber } from '$lib/format';
	import { categoryLabel, GEOMETRY_LABEL } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';
	import { CAD_COLOR, CATEGORY_COLOR } from '$lib/viewer/scene';
	import Viewer3D from '$lib/viewer/Viewer3D.svelte';

	const store = useProject();
	let hiddenCats = $state<Set<string>>(new Set());
	let showCad = $state(true);
	let level = $state('todos');

	const bim = $derived(store.model?.elements ?? []);
	const cad = $derived(store.cad?.elements ?? []);
	const all = $derived([...bim, ...cad]);
	const categories = $derived([...new Set(bim.map((e) => e.category))].sort());
	const levels = $derived([...new Set(all.map((e) => e.level).filter(Boolean) as string[])].sort());
	const hidden = $derived(
		new Set(
			all
				.filter(
					(e) =>
						(e.source_type === 'cad_2d' ? !showCad : hiddenCats.has(e.category)) ||
						(level !== 'todos' && e.level !== level)
				)
				.map((e) => e.element_id)
		)
	);
	const picked = $derived(all.find((e) => e.element_id === store.selection[0]) ?? null);
	const cost = $derived(
		picked
			? (store.budget?.lines ?? [])
					.filter((l) => l.element_id === picked.element_id)
					.reduce((s, l) => s + (toNumber(l.subtotal_pen) ?? 0), 0)
			: 0
	);
	const pickedLines = $derived(picked ? (store.budget?.lines ?? []).filter((l) => l.element_id === picked.element_id) : []);

	function toggle(cat: string) {
		const next = new Set(hiddenCats);
		next.has(cat) ? next.delete(cat) : next.add(cat);
		hiddenCats = next;
	}
</script>

{#if !store.hasModel && !cad.length}
	<Empty title="Sin modelo" text="Sincroniza desde Revit o carga un JSON/DXF en la pestaña Datos." />
{:else}
	<div class="layout">
		<aside class="card card-pad panel">
			<h3>Capas</h3>
			{#each categories as c}
				<label class="check">
					<input type="checkbox" checked={!hiddenCats.has(c)} onchange={() => toggle(c)} />
					<i style:background={CATEGORY_COLOR[c] ?? '#94a3b8'}></i>{categoryLabel(c)}
					<span class="faint">{bim.filter((e) => e.category === c).length}</span>
				</label>
			{/each}
			{#if cad.length}
				<label class="check">
					<input type="checkbox" bind:checked={showCad} />
					<i style:background={CAD_COLOR}></i>Plano 2D (DXF)
					<span class="faint">{cad.length}</span>
				</label>
			{/if}
			<label>Nivel
				<select bind:value={level}>
					<option value="todos">Todos</option>
					{#each levels as l}<option>{l}</option>{/each}
				</select>
			</label>

			{#if picked}
				<div class="inspect">
					<h3>#{picked.element_id}</h3>
					<p class="muted">{categoryLabel(picked.category)} · {picked.family_name}{picked.type_name ? ` : ${picked.type_name}` : ''}</p>
					<dl>
						<dt>Nivel</dt><dd>{picked.level ?? '—'}</dd>
						{#if picked.material}<dt>Material</dt><dd>{picked.material}</dd>{/if}
						<dt>Origen</dt><dd>{picked.source_type === 'cad_2d' ? `Plano DXF (capa ${picked.parameters.layer ?? '—'})` : 'Modelo Revit'}</dd>
						{#each Object.entries(GEOMETRY_LABEL) as [k, [label, unit]]}
							{@const v = picked.geometry[k as keyof typeof picked.geometry]}
							{#if typeof v === 'number'}<dt>{label}</dt><dd class="num">{qty(v, unit)}</dd>{/if}
						{/each}
					</dl>
					{#if pickedLines.length}
						<h4>Costo trazable: {soles(cost)}</h4>
						<ul class="lines">
							{#each pickedLines as l}<li><span class="mono">{l.code}</span> {l.name}: {soles(l.subtotal_pen)}</li>{/each}
						</ul>
					{/if}
					<button class="btn small primary" onclick={() => store.highlight([picked.element_id])}>◎ Resaltar en Revit / AutoCAD</button>
				</div>
			{:else}
				<p class="faint hint">Haz clic en un elemento para ver su geometría y su costo.</p>
			{/if}
		</aside>
		<section class="card viewer">
			<Viewer3D elements={all} {hidden} selected={store.selection} onselect={(id) => (store.selection = id ? [id] : [])} height="calc(100vh - 210px)" />
		</section>
	</div>
{/if}

<style>
	.layout {
		display: grid;
		grid-template-columns: 300px minmax(0, 1fr);
		gap: 16px;
		align-items: start;
	}
	.panel {
		display: grid;
		gap: 8px;
		position: sticky;
		top: 64px;
		max-height: calc(100vh - 210px);
		overflow: auto;
	}
	.check {
		display: flex;
		align-items: center;
		gap: 8px;
		font-weight: 500;
		color: var(--text);
	}
	.check input {
		height: auto;
	}
	.check i {
		width: 12px;
		height: 12px;
		border-radius: 3px;
	}
	.check .faint {
		margin-left: auto;
	}
	.viewer {
		padding: 10px;
	}
	.inspect {
		border-top: 1px solid var(--border);
		padding-top: 10px;
		display: grid;
		gap: 6px;
	}
	.inspect p {
		margin: 0;
	}
	dl {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 2px 12px;
		margin: 4px 0;
		font-size: 0.88rem;
	}
	dt {
		color: var(--text-3);
	}
	dd {
		margin: 0;
		text-align: left;
	}
	.lines {
		margin: 0;
		padding-left: 16px;
		font-size: 0.85rem;
	}
	.hint {
		font-size: 0.85rem;
	}
	@media (max-width: 900px) {
		.layout {
			grid-template-columns: 1fr;
		}
		.panel {
			position: static;
			max-height: none;
		}
	}
</style>
