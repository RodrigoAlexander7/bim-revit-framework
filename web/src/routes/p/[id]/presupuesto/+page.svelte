<script lang="ts">
	import type { BudgetLine } from '$lib/api/types';
	import Confidence from '$lib/components/Confidence.svelte';
	import Empty from '$lib/components/Empty.svelte';
	import { qty, soles, toNumber } from '$lib/format';
	import { categoryLabel } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';

	const store = useProject();
	let search = $state('');
	let open = $state<Set<string>>(new Set());
	let origin = $state<'todas' | 'modeled' | 'ghost'>('todas');

	interface Group {
		code: string;
		name: string;
		unit: string;
		price: string;
		origin: Set<string>;
		lines: BudgetLine[];
		quantity: number;
		subtotal: number;
		source: string;
		norm: string | null | undefined;
	}

	// Agrupa para mostrar; los subtotales por partida son sumas de líneas ya calculadas por el motor.
	const groups = $derived.by(() => {
		const map = new Map<string, Group>();
		for (const l of store.budget?.lines ?? []) {
			if (origin !== 'todas' && l.origin !== origin) continue;
			const g = map.get(l.code) ?? {
				code: l.code, name: l.name, unit: l.unit, price: l.unit_price_pen, origin: new Set<string>(),
				lines: [], quantity: 0, subtotal: 0, source: l.apu_source, norm: l.norm_reference
			};
			g.origin.add(l.origin);
			g.lines.push(l);
			g.quantity += toNumber(l.quantity) ?? 0;
			g.subtotal += toNumber(l.subtotal_pen) ?? 0;
			map.set(l.code, g);
		}
		const q = search.toLowerCase();
		return [...map.values()]
			.filter((g) => !q || `${g.code} ${g.name} ${g.lines.map((l) => l.element_id).join(' ')}`.toLowerCase().includes(q))
			.sort((a, b) => a.code.localeCompare(b.code, 'es', { numeric: true }));
	});
	const ghostTotal = $derived((store.budget?.lines ?? []).filter((l) => l.origin === 'ghost').reduce((s, l) => s + (toNumber(l.subtotal_pen) ?? 0), 0));

	function toggle(code: string) {
		const next = new Set(open);
		next.has(code) ? next.delete(code) : next.add(code);
		open = next;
	}
</script>

{#if !store.budget}
	<Empty title="Sin presupuesto" text="Sincroniza un modelo para que el motor determinista calcule el presupuesto." />
{:else}
	<div class="row bar">
		<div>
			<h2>Presupuesto {store.version} · <span class="num">{soles(store.budget.total_cost_pen)}</span></h2>
			<p class="muted">
				Cada línea es <span class="mono">cantidad × precio unitario</span> con su fórmula, su APU y el ElementId de origen.
				Partidas fantasma inferidas: <b>{soles(ghostTotal)}</b>.
			</p>
		</div>
		<span class="spacer"></span>
		<select bind:value={origin} aria-label="Origen">
			<option value="todas">Todas las partidas</option>
			<option value="modeled">Modeladas en 3D</option>
			<option value="ghost">Partidas fantasma</option>
		</select>
		<input type="search" placeholder="Código, partida o ElementId…" bind:value={search} />
	</div>

	<div class="card table-wrap">
		<table>
			<thead>
				<tr>
					<th>Código</th><th>Partida</th><th class="num">Metrado</th><th class="num">P. unitario</th><th class="num">Parcial</th><th>Origen</th>
				</tr>
			</thead>
			<tbody>
				{#each groups as g (g.code)}
					<tr class="group" onclick={() => toggle(g.code)}>
						<td class="mono">{open.has(g.code) ? '▾' : '▸'} {g.code}</td>
						<td>{g.name}<div class="faint small">{g.lines.length} elemento(s){g.norm ? ` · ${g.norm}` : ''}</div></td>
						<td class="num">{qty(g.quantity, g.unit)}</td>
						<td class="num">{soles(g.price)}</td>
						<td class="num strong">{soles(g.subtotal)}</td>
						<td>
							{#if g.origin.has('modeled')}<span class="chip">Modelado</span>{/if}
							{#if g.origin.has('ghost')}<span class="chip ai">Fantasma</span>{/if}
						</td>
					</tr>
					{#if open.has(g.code)}
						{#each g.lines as l}
							<tr class="detail">
								<td></td>
								<td>
									<button class="link mono" onclick={() => store.highlight([l.element_id])}>#{l.element_id}</button>
									<span class="mono faint">{l.formula}</span>
									{#if l.assumption}<div class="faint small">Supuesto: {l.assumption}</div>{/if}
									{#if l.assignment !== 'rule'}<div class="faint small">Asignada por IA{l.assignment === 'ai_review' ? ' (requiere revisión)' : ''}</div>{/if}
								</td>
								<td class="num">{qty(l.quantity, l.unit)}</td>
								<td class="num faint">{l.apu_source}</td>
								<td class="num">{soles(l.subtotal_pen)}</td>
								<td></td>
							</tr>
						{/each}
					{/if}
				{/each}
			</tbody>
		</table>
	</div>

	{#if store.budget.unassigned.length}
		<section class="card card-pad unassigned">
			<h3>Elementos sin partida ({store.budget.unassigned.length})</h3>
			<p class="muted">No se cobran hasta que el ingeniero decida: el motor no adivina.</p>
			<table>
				<tbody>
					{#each store.budget.unassigned as u}
						<tr>
							<td><button class="link mono" onclick={() => store.highlight([u.element_id])}>#{u.element_id}</button></td>
							<td>{categoryLabel(u.category)} · {u.family_name}</td>
							<td class="muted">{u.reason}</td>
							<td>{#if u.classification}<Confidence value={u.classification.confidence} review={u.classification.requires_engineer_review} />{/if}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</section>
	{/if}
{/if}

<style>
	.bar {
		margin-bottom: 14px;
		align-items: flex-end;
	}
	.bar p {
		margin: 4px 0 0;
	}
	.bar input {
		width: 260px;
	}
	.table-wrap {
		overflow: auto;
		max-height: calc(100vh - 260px);
	}
	.group {
		cursor: pointer;
	}
	.group td {
		font-weight: 500;
	}
	.strong {
		font-weight: 650;
	}
	.detail td {
		background: var(--surface-2);
		font-size: 0.88rem;
		border-bottom-color: transparent;
	}
	.small {
		font-size: 0.8rem;
	}
	.link {
		border: 0;
		background: none;
		padding: 0;
		color: var(--brand-2);
		cursor: pointer;
		margin-right: 8px;
	}
	.link:hover {
		text-decoration: underline;
	}
	.unassigned {
		margin-top: 16px;
	}
</style>
