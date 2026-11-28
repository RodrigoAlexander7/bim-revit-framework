<script lang="ts">
	import { api } from '$lib/api/client';
	import type { BudgetLine } from '$lib/api/types';
	import Confidence from '$lib/components/Confidence.svelte';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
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
	const pie = $derived(store.budgetPie);
	const expOpts = $derived({
		version: store.version,
		gg_pct: store.ggPct,
		utility_pct: store.utilityPct,
		igv_pct: store.igvPct
	});

	function toggle(code: string) {
		const next = new Set(open);
		next.has(code) ? next.delete(code) : next.add(code);
		open = next;
	}

	function exportCsv() {
		if (!store.budget) return;
		const esc = (v: unknown) => `"${String(v ?? '').replaceAll('"', '""')}"`;
		const header = ['Codigo', 'Partida', 'Unidad', 'Metrado', 'Precio_Unitario_PEN', 'Parcial_PEN', 'ElementId', 'Origen', 'Formula', 'Fuente_APU'];
		const rows = store.budget.lines.map((l) =>
			[l.code, l.name, l.unit, l.quantity, l.unit_price_pen, l.subtotal_pen, l.element_id, l.origin, l.formula, l.apu_source].map(esc).join(',')
		);
		const blob = new Blob(['\uFEFF' + [header.join(','), ...rows].join('\n')], { type: 'text/csv;charset=utf-8' });
		const a = document.createElement('a');
		a.href = URL.createObjectURL(blob);
		a.download = `${store.id}_presupuesto_${store.version ?? 'v1'}.csv`;
		a.click();
		URL.revokeObjectURL(a.href);
	}
</script>

{#if !store.budget}
	<Empty
		icon="calculator"
		title="Sin presupuesto 5D todavía"
		text="Sincroniza un modelo 3D desde Revit o sube v1.json en Centro de datos para calcular el presupuesto determinista."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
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
		<a class="btn small" href={api.downloadUrl.expedienteXlsx(store.id, expOpts)} download title="Descargar Expediente Técnico completo en Excel con fórmulas">
			<Icon name="file-spreadsheet" size={14} /> Expediente (.xlsx)
		</a>
		<a class="btn small primary" href={api.downloadUrl.expedientePdf(store.id, expOpts)} download title="Generar informe oficial PDF con Typst">
			<Icon name="file-text" size={14} /> PDF (Typst)
		</a>
		<button class="btn small" onclick={exportCsv}>
			<Icon name="download" size={14} /> CSV
		</button>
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

	<!-- Pie de Presupuesto de Expediente Técnico (R.D. 073-2010/VIVIENDA) -->
	<section class="card card-pad pie-card">
		<div class="section-title">
			<h3>Pie de Presupuesto (Expediente Técnico · R.D. 073-2010/VIVIENDA)</h3>
			<span class="spacer"></span>
			<div class="row pie-inputs">
				<label class="inline-lbl">GG (%) <input type="number" min="0" max="30" step="0.5" bind:value={store.ggPct} /></label>
				<label class="inline-lbl">Utilidad (%) <input type="number" min="0" max="25" step="0.5" bind:value={store.utilityPct} /></label>
				<label class="inline-lbl">IGV (%) <input type="number" min="0" max="25" step="0.5" bind:value={store.igvPct} /></label>
			</div>
		</div>
		<div class="pie-grid">
			<div class="pie-row"><span>Costo Directo (CD)</span><strong class="num">{soles(pie.cd)}</strong></div>
			<div class="pie-row"><span>Gastos Generales ({store.ggPct} %)</span><span class="num">{soles(pie.gg)}</span></div>
			<div class="pie-row"><span>Utilidad ({store.utilityPct} %)</span><span class="num">{soles(pie.util)}</span></div>
			<div class="pie-row sub"><span>Sub Total (CD + GG + U)</span><strong class="num">{soles(pie.subtotal)}</strong></div>
			<div class="pie-row"><span>IGV ({store.igvPct} %)</span><span class="num">{soles(pie.igv)}</span></div>
			<div class="pie-row total"><span>PRESUPUESTO TOTAL DE OBRA</span><strong class="num">{soles(pie.total)}</strong></div>
		</div>
	</section>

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
	.pie-card {
		margin-top: 16px;
	}
	.pie-inputs {
		gap: 10px;
	}
	.inline-lbl {
		grid-auto-flow: column;
		align-items: center;
		gap: 6px;
	}
	.inline-lbl input {
		width: 64px;
		height: 28px;
		text-align: right;
	}
	.pie-grid {
		display: grid;
		gap: 6px;
		max-width: 520px;
		margin-left: auto;
	}
	.pie-row {
		display: flex;
		justify-content: space-between;
		padding: 5px 10px;
		border-bottom: 1px solid var(--border);
	}
	.pie-row.sub {
		background: var(--surface-2);
	}
	.pie-row.total {
		background: var(--brand);
		color: #fff;
		border-radius: var(--radius-sm);
		border-bottom: 0;
		font-size: 1rem;
		padding: 9px 12px;
		margin-top: 4px;
	}
</style>
