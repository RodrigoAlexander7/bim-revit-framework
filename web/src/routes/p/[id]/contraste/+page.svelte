<script lang="ts">
	import { api, ApiError } from '$lib/api/client';
	import type { ContrastTable, PreliminaryLine } from '$lib/api/types';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { pct, qty, soles } from '$lib/format';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText } from '$lib/stores/toast.svelte';

	const store = useProject();
	let tolerance = $state(2);
	let table = $state<ContrastTable | null>(null);
	let controlLines = $state<PreliminaryLine[] | null>(null);
	let missing = $state(false);
	let error = $state<string | null>(null);

	$effect(() => {
		void store.revision;
		const tol = tolerance;
		if (!store.hasModel) {
			table = null;
			if (store.hasControl) {
				api.control(store.id).then((l) => (controlLines = l)).catch(() => (controlLines = null));
			} else {
				controlLines = null;
			}
			return;
		}
		controlLines = null;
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

	function exportCsv() {
		if (!table) return;
		const esc = (v: unknown) => `"${String(v ?? '').replaceAll('"', '""')}"`;
		const header = [
			'Codigo',
			'Partida',
			'Unidad',
			'Metrado_KipuBIM',
			'Metrado_Control',
			'Diff_Metrado_Pct',
			'Parcial_KipuBIM',
			'Parcial_Control',
			'Diff_Parcial_Pct',
			'En_Tolerancia'
		];
		const rows = table.rows.map((r) =>
			[
				r.code,
				r.name,
				r.unit,
				r.kipubim_quantity,
				r.control_quantity ?? '',
				r.quantity_diff_pct ?? '',
				r.kipubim_subtotal_pen,
				r.control_subtotal_pen ?? '',
				r.subtotal_diff_pct ?? '',
				r.within_tolerance === true ? 'SI' : r.within_tolerance === false ? 'NO' : 'SIN_CONTROL'
			]
				.map(esc)
				.join(',')
		);
		const blob = new Blob(['\uFEFF' + [header.join(','), ...rows].join('\n')], { type: 'text/csv;charset=utf-8' });
		const a = document.createElement('a');
		a.href = URL.createObjectURL(blob);
		a.download = `${store.id}_contraste_s10_${store.version ?? 'v1'}.csv`;
		a.click();
		URL.revokeObjectURL(a.href);
	}
</script>

{#if !store.hasModel && !store.hasControl}
	<Empty
		icon="scale"
		title="Sin datos para contrastar"
		text="Sincroniza un modelo 3D y sube tu presupuesto de control (S10/Excel) en Centro de datos para ver la tabla de contraste."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
{:else if !store.hasModel && controlLines}
	<div class="grid">
		<div class="banner warn">
			<Icon name="alert" size={18} />
			<span>
				<b>Tienes {controlLines.length} partidas del presupuesto de control cargadas.</b> Sincroniza el modelo 3D (Revit o JSON) en Centro de datos para calcular la tabla comparativa KipuBIM vs. S10.
			</span>
			<span class="spacer"></span>
			<a class="btn small primary" href="/p/{store.id}/datos">Cargar modelo 3D →</a>
		</div>

		<section class="card card-pad">
			<div class="section-title">
				<h3>Presupuesto de control cargado ({controlLines.length} filas)</h3>
				<span class="spacer"></span>
				{#if store.inputs?.control.has_file}
					<a class="btn small" href={api.downloadUrl.control(store.id)} download>
						<Icon name="download" size={14} /> Descargar Excel
					</a>
				{/if}
			</div>
			<div class="scroll-x">
				<table>
					<thead>
						<tr>
							<th>Fila</th>
							<th>Descripción en Excel/S10</th>
							<th class="num">Metrado</th>
							<th class="num">P. Unitario</th>
							<th>Partida mapeada</th>
						</tr>
					</thead>
					<tbody>
						{#each controlLines as l}
							<tr>
								<td class="mono">{l.row}</td>
								<td>{l.description_raw}</td>
								<td class="num">{qty(l.quantity, l.unit_raw ?? '')}</td>
								<td class="num">{l.unit_price_pen ? soles(l.unit_price_pen) : '—'}</td>
								<td>
									{#if l.classification.code}
										<span class="mono">{l.classification.code}</span> · {l.classification.name}
									{:else}
										<span class="faint">Sin coincidencia</span>
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</section>
	</div>
{:else if missing}
	<Empty
		icon="scale"
		title="Falta el presupuesto de control"
		text="Sube el presupuesto manual de control (S10/Excel) en Centro de datos para contrastar contra el presupuesto BIM."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
{:else if error}
	<p class="error">{error}</p>
{:else if table}
	<div class="row bar">
		<div>
			<h2>Tabla de contraste KipuBIM vs. control (S10/Excel)</h2>
			<p class="muted">Comparación partida por partida de metrados y montos con tolerancia explícita.</p>
		</div>
		<span class="spacer"></span>
		<button class="btn small" onclick={exportCsv}>
			<Icon name="download" size={14} /> Exportar CSV
		</button>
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
					<th>Partida</th>
					<th class="num">Metrado KipuBIM</th>
					<th class="num">Metrado control</th>
					<th class="num">Δ metrado</th>
					<th class="num">Parcial KipuBIM</th>
					<th class="num">Parcial control</th>
					<th class="num">Δ</th>
					<th>Estado</th>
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
							{#if r.within_tolerance === true}
								<span class="chip ok"><Icon name="check" size={11} /> OK</span>
							{:else if r.within_tolerance === false}
								<span class="chip high">fuera</span>
							{:else}
								<span class="chip">sin control</span>
							{/if}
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
