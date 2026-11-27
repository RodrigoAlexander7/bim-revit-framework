<script lang="ts">
	import { api, ApiError } from '$lib/api/client';
	import type { ContrastTable } from '$lib/api/types';
	import Empty from '$lib/components/Empty.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { pct, qty, soles } from '$lib/format';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText } from '$lib/stores/toast.svelte';

	const store = useProject();
	let tolerance = $state(2);
	let table = $state<ContrastTable | null>(null);
	let missing = $state(false);
	let error = $state<string | null>(null);

	$effect(() => {
		void store.revision;
		const tol = tolerance;
		if (!store.hasModel) return;
		api
			.contrast(store.id, store.version, tol)
			.then((t) => ((table = t), (missing = false), (error = null)))
			.catch((e) => {
				table = null;
				missing = e instanceof ApiError && e.status === 404;
				error = missing ? null : errorText(e);
			});
	});

	const okRows = $derived(table?.rows.filter((r) => r.within_tolerance).length ?? 0);
</script>

{#if !store.hasModel}
	<Empty title="Sin presupuesto" text="Sincroniza un modelo para compararlo con el presupuesto de control." />
{:else if missing}
	<Empty
		title="Falta el presupuesto de control"
		text="Christian lo llena en la pestaña «Presupuesto control» del libro del equipo (o sube un export de S10/Excel en Datos)."
	>
		<a class="btn primary" href="/p/{store.id}/datos">Ir a Datos</a>
	</Empty>
{:else if error}
	<p class="error">{error}</p>
{:else if table}
	<div class="row bar">
		<div>
			<h2>Tabla de contraste KipuBIM vs. control (S10/Excel)</h2>
			<p class="muted">Procedimiento de contraste exigido por las bases: mismos metrados y precios, comparados partida por partida.</p>
		</div>
		<span class="spacer"></span>
		<label class="tol">Tolerancia <input type="number" min="0" max="20" step="0.5" bind:value={tolerance} /> %</label>
	</div>

	<div class="kpis">
		<Kpi label="KipuBIM" value={soles(table.kipubim_total_pen)} />
		<Kpi label="Control" value={soles(table.control_total_pen)} />
		<Kpi label="Diferencia total" value={pct(table.total_diff_pct, true)} tone={Math.abs(table.total_diff_pct ?? 99) <= tolerance ? 'ok' : 'high'} />
		<Kpi label="Partidas dentro de tolerancia" value="{okRows}/{table.rows.length}" tone={okRows === table.rows.length ? 'ok' : 'high'} />
	</div>

	<div class="card wrap">
		<table>
			<thead>
				<tr>
					<th>Partida</th><th class="num">Metrado KipuBIM</th><th class="num">Metrado control</th><th class="num">Δ metrado</th>
					<th class="num">Parcial KipuBIM</th><th class="num">Parcial control</th><th class="num">Δ</th><th></th>
				</tr>
			</thead>
			<tbody>
				{#each table.rows as r (r.code)}
					<tr class:bad={r.within_tolerance === false}>
						<td><span class="mono">{r.code}</span> {r.name}</td>
						<td class="num">{qty(r.kipubim_quantity, r.unit)}</td>
						<td class="num">{qty(r.control_quantity, r.unit)}</td>
						<td class="num">{pct(r.quantity_diff_pct, true)}</td>
						<td class="num">{soles(r.kipubim_subtotal_pen)}</td>
						<td class="num">{soles(r.control_subtotal_pen)}</td>
						<td class="num">{pct(r.subtotal_diff_pct, true)}</td>
						<td>
							{#if r.within_tolerance === true}<span class="chip ok">✓</span>
							{:else if r.within_tolerance === false}<span class="chip high">fuera</span>
							{:else}<span class="chip">sin control</span>{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>

	<div class="grid two">
		<section class="card card-pad">
			<h3>Supuestos y límites de uso</h3>
			<ul>{#each table.assumptions as a}<li>{a}</li>{/each}</ul>
		</section>
		{#if table.unmatched_control_rows.length}
			<section class="card card-pad">
				<h3>Filas del control sin partida en el modelo ({table.unmatched_control_rows.length})</h3>
				<ul>{#each table.unmatched_control_rows as l}<li>Fila {l.row}: {l.description_raw}</li>{/each}</ul>
			</section>
		{/if}
	</div>
{/if}

<style>
	.bar {
		margin-bottom: 14px;
		align-items: flex-end;
	}
	.bar p {
		margin: 4px 0 0;
	}
	.tol {
		grid-auto-flow: column;
		align-items: center;
		gap: 6px;
	}
	.tol input {
		width: 70px;
	}
	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
		gap: 14px;
		margin-bottom: 16px;
	}
	.wrap {
		overflow: auto;
		margin-bottom: 16px;
	}
	tr.bad td {
		background: #fff7f7;
	}
	.two {
		grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
	}
	ul {
		margin: 8px 0 0;
		padding-left: 18px;
	}
	.error {
		color: var(--high);
	}
</style>
