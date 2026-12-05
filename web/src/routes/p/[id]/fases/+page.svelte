<script lang="ts">
	import { api } from '$lib/api/client';
	import type { PhaseScheduleItem, PhasesReport } from '$lib/api/types';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { qty, soles, toNumber } from '$lib/format';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText, toast } from '$lib/stores/toast.svelte';
	import Viewer3D from '$lib/viewer/Viewer3D.svelte';

	const store = useProject();
	let report = $state<PhasesReport | null>(null);
	let schedule = $state<PhaseScheduleItem[]>([]);
	let selectedPhase = $state<string | null>(null);
	let saving = $state(false);
	let uploading = $state(false);
	let dirty = $state(false);
	let fileInput: HTMLInputElement | undefined = $state();

	const elements = $derived([...(store.model?.elements ?? []), ...(store.cad?.elements ?? [])]);
	const activePhase = $derived(report?.phases.find((p) => p.phase_id === selectedPhase) ?? null);
	const selectedIds = $derived(activePhase ? activePhase.element_ids : []);

	const maxWeekly = $derived(
		Math.max(...(report?.cashflow.map((c) => toNumber(c.weekly_total_pen) ?? 0) ?? [1]), 1)
	);
	const peakWeek = $derived.by(() => {
		if (!report?.cashflow.length) return null;
		return report.cashflow.reduce((a, b) =>
			(toNumber(b.weekly_total_pen) ?? 0) > (toNumber(a.weekly_total_pen) ?? 0) ? b : a
		);
	});

	async function load() {
		if (!store.hasModel) {
			report = null;
			return;
		}
		try {
			const r = await api.phases(store.id, {
				version: store.version,
				gg_pct: store.ggPct,
				utility_pct: store.utilityPct,
				igv_pct: store.igvPct
			});
			report = r;
			schedule = r.phases.map((p) => ({
				phase_id: p.phase_id,
				name: p.name,
				start_week: p.start_week,
				duration_weeks: p.duration_weeks,
				color: p.color
			}));
			dirty = false;
		} catch (e) {
			toast(errorText(e), 'error');
		}
	}

	$effect(() => {
		void store.revision;
		void store.ggPct;
		void store.utilityPct;
		void store.igvPct;
		load();
	});

	function updateItem(idx: number, field: 'start_week' | 'duration_weeks', val: number) {
		const clamped = Math.max(1, Math.min(field === 'start_week' ? 100 : 52, Math.round(val || 1)));
		schedule = schedule.map((it, i) => (i === idx ? { ...it, [field]: clamped } : it));
		dirty = true;
	}

	async function save() {
		saving = true;
		try {
			report = await api.savePhases(store.id, schedule, {
				version: store.version,
				gg_pct: store.ggPct,
				utility_pct: store.utilityPct,
				igv_pct: store.igvPct
			});
			dirty = false;
			toast('Cronograma y flujo de caja actualizados.', 'ok');
		} catch (e) {
			toast(errorText(e), 'error');
		} finally {
			saving = false;
		}
	}

	async function onUpload(e: Event) {
		const f = (e.currentTarget as HTMLInputElement).files?.[0];
		if (!f) return;
		uploading = true;
		try {
			const r = await api.uploadPhases(store.id, f, { version: store.version });
			report = r;
			schedule = r.phases.map((p) => ({
				phase_id: p.phase_id,
				name: p.name,
				start_week: p.start_week,
				duration_weeks: p.duration_weeks,
				color: p.color
			}));
			dirty = false;
			toast('Cronograma importado desde archivo.', 'ok');
		} catch (err) {
			toast(errorText(err), 'error');
		} finally {
			uploading = false;
			if (fileInput) fileInput.value = '';
		}
	}

	const totalWeeks = $derived(
		Math.max(
			report?.total_weeks ?? 1,
			...schedule.map((s) => s.start_week + s.duration_weeks - 1),
			1
		)
	);
	const expOpts = $derived({
		version: store.version,
		gg_pct: store.ggPct,
		utility_pct: store.utilityPct,
		igv_pct: store.igvPct
	});
</script>

{#if !store.hasModel}
	<Empty
		icon="calendar"
		title="Sin modelo 3D para planificar fases"
		text="Sincroniza un modelo desde Revit o sube v1.json en Centro de datos para desglosar el presupuesto por fases constructivas y generar el Gantt + Flujo de Caja."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
{:else if report}
	<div class="grid">
		<!-- Barra de exportación del Expediente Técnico -->
		<section class="card card-pad top-bar row">
			<div>
				<h2>Presupuesto por Fases, Cronograma Gantt y Flujo de Caja (BIM 4D → 5D)</h2>
				<p class="muted small">
					Compra de materiales escalonada por etapa constructiva. Haz clic en una fase para ver sus partidas y aislarla en el modelo 3D.
				</p>
			</div>
			<span class="spacer"></span>
			<a class="btn small" href={api.downloadUrl.expedienteXlsx(store.id, expOpts)} download>
				<Icon name="file-spreadsheet" size={14} /> Expediente (.xlsx)
			</a>
			<a class="btn small primary" href={api.downloadUrl.expedientePdf(store.id, expOpts)} download>
				<Icon name="file-text" size={14} /> Informe PDF (Typst)
			</a>
		</section>

		<!-- KPIs ejecutivos -->
		<div class="kpis">
			<Kpi label="Presupuesto total (con IGV)" value={soles(report.totals.total_pen)} hint="CD {soles(report.totals.direct_cost_pen)} + GG {store.ggPct}% + U {store.utilityPct}% + IGV" />
			<Kpi label="Duración total" value="{report.total_weeks} semanas" hint="{report.phases.filter((p) => p.lines_count > 0).length} fases con metrado activo" />
			<Kpi
				label="Pico de caja semanal"
				value={peakWeek ? soles(peakWeek.weekly_total_pen) : '—'}
				hint={peakWeek ? `Semana ${peakWeek.week} (${peakWeek.active_phases.join(', ')})` : ''}
				tone="ai"
			/>
			<Kpi
				label="Fase seleccionada"
				value={activePhase ? soles(activePhase.totals.total_pen) : 'Todas las fases'}
				hint={activePhase ? `${activePhase.part_count} partidas · Sem. ${activePhase.start_week}–${activePhase.start_week + activePhase.duration_weeks - 1}` : 'Clic en una tarjeta abajo para filtrar'}
				tone="ok"
			/>
		</div>

		<!-- Tarjetas seleccionables por fase -->
		<div class="phase-cards">
			{#each report.phases as ph (ph.phase_id)}
				{@const isOn = selectedPhase === ph.phase_id}
				{@const share =
					(toNumber(report.totals.total_pen) ?? 0) > 0
						? ((toNumber(ph.totals.total_pen) ?? 0) / (toNumber(report.totals.total_pen) ?? 1)) * 100
						: 0}
				<button
					type="button"
					class="card phase-card"
					class:active={isOn}
					style="--pcol: {ph.color}"
					onclick={() => (selectedPhase = isOn ? null : ph.phase_id)}
				>
					<div class="row">
						<span class="pdot"></span>
						<strong>{ph.name}</strong>
						<span class="spacer"></span>
						<span class="chip">S{ph.start_week}–S{ph.start_week + ph.duration_weeks - 1}</span>
					</div>
					<div class="pval num">{soles(ph.totals.total_pen)}</div>
					<div class="pmeta row">
						<span class="faint">CD {soles(ph.totals.direct_cost_pen)}</span>
						<span class="spacer"></span>
						<span class="mono">{share.toFixed(1)} %</span>
					</div>
					<div class="pbar"><div style="width: {Math.min(100, share)}%"></div></div>
					<div class="faint small">{ph.part_count} partidas · {ph.element_ids.length} elem. 3D</div>
				</button>
			{/each}
		</div>

		<!-- Gantt interactivo + Visor 3D por fase -->
		<div class="two-col">
			<section class="card card-pad">
				<div class="section-title">
					<h3>Cronograma Gantt editable</h3>
					<span class="spacer"></span>
					<a class="btn small ghost" href={api.downloadUrl.phasesTemplate(store.id)} download>
						<Icon name="download" size={13} /> Plantilla
					</a>
					<button class="btn small" onclick={() => fileInput?.click()} disabled={uploading}>
						<Icon name="upload" size={13} /> {uploading ? 'Subiendo…' : 'Subir Excel / CSV / XML'}
					</button>
					<input bind:this={fileInput} type="file" accept=".xlsx,.csv,.xml" hidden onchange={onUpload} />
					<button class="btn small primary" onclick={save} disabled={!dirty || saving}>
						<Icon name="check" size={13} /> {saving ? 'Guardando…' : 'Aplicar cambios'}
					</button>
				</div>

				<div class="gantt">
					<div class="gantt-head">
						<span>Fase</span>
						<span>Inicio</span>
						<span>Dur.</span>
						<div class="weeks-axis" style="grid-template-columns: repeat({totalWeeks}, minmax(0, 1fr))">
							{#each Array.from({ length: totalWeeks }, (_, i) => i + 1) as w}
								<span>S{w}</span>
							{/each}
						</div>
					</div>
					{#each schedule as item, idx (item.phase_id)}
						<div class="gantt-row" class:sel={selectedPhase === item.phase_id}>
							<button
								type="button"
								class="gname"
								onclick={() => (selectedPhase = selectedPhase === item.phase_id ? null : item.phase_id)}
							>
								<i style="background: {item.color ?? '#0d9488'}"></i>
								<span>{item.name}</span>
							</button>
							<input
								type="number"
								min="1"
								max="100"
								value={item.start_week}
								onchange={(e) => updateItem(idx, 'start_week', Number(e.currentTarget.value))}
								aria-label="Semana inicio {item.name}"
							/>
							<input
								type="number"
								min="1"
								max="52"
								value={item.duration_weeks}
								onchange={(e) => updateItem(idx, 'duration_weeks', Number(e.currentTarget.value))}
								aria-label="Duración semanas {item.name}"
							/>
							<div class="track">
								<div
									class="bar"
									style="left: {((item.start_week - 1) / totalWeeks) * 100}%; width: {(item.duration_weeks / totalWeeks) * 100}%; background: {item.color ?? '#0d9488'}"
									title="{item.name}: Semana {item.start_week} a {item.start_week + item.duration_weeks - 1}"
								>
									S{item.start_week}–S{item.start_week + item.duration_weeks - 1}
								</div>
							</div>
						</div>
					{/each}
				</div>

				<!-- Curva S / Flujo de Caja Semanal SVG -->
				<div class="scurve">
					<div class="section-title" style="margin-top: 18px;">
						<h3>Flujo de caja semanal y Curva S acumulada</h3>
						<span class="faint small">Barras = desembolso semanal · Línea = % acumulado</span>
					</div>
					{#if report.cashflow.length}
						{@const W = 640}
						{@const H = 200}
						{@const padL = 12}
						{@const padR = 12}
						{@const padT = 16}
						{@const padB = 26}
						{@const cw = W - padL - padR}
						{@const ch = H - padT - padB}
						{@const n = report.cashflow.length}
						{@const step = cw / n}
						{@const pts = report.cashflow
							.map((c, i) => {
								const x = padL + i * step + step / 2;
								const y = padT + ch - (c.cumulative_pct / 100) * ch;
								return `${x.toFixed(1)},${y.toFixed(1)}`;
							})
							.join(' ')}
						<svg viewBox="0 0 {W} {H}" class="chart-svg" role="img" aria-label="Flujo de caja semanal y curva S">
							{#each report.cashflow as c, i}
								{@const val = toNumber(c.weekly_total_pen) ?? 0}
								{@const bh = (val / maxWeekly) * ch}
								{@const x = padL + i * step + step * 0.16}
								{@const bw = Math.max(step * 0.68, 6)}
								<rect
									x={x}
									y={padT + ch - bh}
									width={bw}
									height={bh}
									rx="3"
									fill="#99f6e4"
									stroke="#0d9488"
									stroke-width="1"
								>
									<title>Semana {c.week}: {soles(c.weekly_total_pen)} (Acum: {c.cumulative_pct.toFixed(1)}%)</title>
								</rect>
								<text x={padL + i * step + step / 2} y={H - 8} text-anchor="middle" class="ax">S{c.week}</text>
							{/each}
							<polyline fill="none" stroke="#0f2937" stroke-width="2.2" points={pts} />
							{#each report.cashflow as c, i}
								{@const x = padL + i * step + step / 2}
								{@const y = padT + ch - (c.cumulative_pct / 100) * ch}
								<circle cx={x} cy={y} r="3" fill="#0f2937">
									<title>Semana {c.week}: {soles(c.cumulative_total_pen)} ({c.cumulative_pct.toFixed(1)}%)</title>
								</circle>
							{/each}
						</svg>
					{/if}
				</div>
			</section>

			<!-- Visor 3D enfocado en la fase + compras de la fase -->
			<div class="grid">
				<section class="card viewer-box">
					<div class="row vhead">
						<h3>{activePhase ? activePhase.name : 'Modelo completo (todas las fases)'}</h3>
						<span class="spacer"></span>
						{#if activePhase}
							<button class="btn small ghost" onclick={() => (selectedPhase = null)}>Mostrar todo</button>
						{/if}
					</div>
					<Viewer3D {elements} selected={selectedIds} onselect={(id) => store.highlight(id ? [id] : [])} height="320px" />
				</section>

				<section class="card card-pad">
					<div class="section-title">
						<h3>{activePhase ? `Partidas y compras · ${activePhase.name}` : 'Detalle por fase'}</h3>
						{#if activePhase}<span class="chip ok">{soles(activePhase.totals.direct_cost_pen)} CD</span>{/if}
					</div>
					{#if activePhase}
						<div class="scroll-x">
							<table>
								<thead><tr><th>Partida</th><th class="num">Metrado</th><th class="num">Parcial CD</th></tr></thead>
								<tbody>
									{#each activePhase.top_items as it}
										<tr>
											<td><span class="mono">{it.code}</span> {it.name}</td>
											<td class="num">{qty(it.quantity, it.unit)}</td>
											<td class="num">{soles(it.subtotal_pen)}</td>
										</tr>
									{:else}
										<tr><td colspan="3" class="muted">Sin partidas asignadas a esta fase en el modelo actual.</td></tr>
									{/each}
								</tbody>
							</table>
						</div>
					{:else}
						<p class="muted small">
							Haz clic en cualquiera de las 4 fases constructivas para inspeccionar su lista de compras (partidas y metrados) y aislar sus elementos en el modelo 3D.
						</p>
					{/if}
				</section>
			</div>
		</div>
	</div>
{/if}

<style>
	.top-bar p {
		margin: 3px 0 0;
	}
	.small {
		font-size: 0.8rem;
	}
	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
		gap: 14px;
	}
	.phase-cards {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
		gap: 12px;
	}
	.phase-card {
		text-align: left;
		padding: 14px 16px;
		display: grid;
		gap: 6px;
		cursor: pointer;
		border-top: 3px solid var(--pcol);
		font: inherit;
		color: inherit;
		transition: box-shadow 0.15s, border-color 0.15s, transform 0.15s;
	}
	.phase-card:hover {
		box-shadow: var(--shadow-md);
	}
	.phase-card.active {
		border-color: var(--pcol);
		box-shadow: 0 0 0 2px color-mix(in srgb, var(--pcol) 28%, transparent);
		background: var(--surface-2);
	}
	.pdot {
		width: 9px;
		height: 9px;
		border-radius: 50%;
		background: var(--pcol);
	}
	.pval {
		text-align: left;
		font-size: 1.25rem;
		font-weight: 700;
	}
	.pmeta {
		font-size: 0.78rem;
	}
	.pbar {
		height: 5px;
		border-radius: 999px;
		background: var(--surface-3);
		overflow: hidden;
	}
	.pbar div {
		height: 100%;
		background: var(--pcol);
	}

	.two-col {
		display: grid;
		grid-template-columns: minmax(0, 1.3fr) minmax(320px, 0.9fr);
		gap: 16px;
		align-items: start;
	}
	.gantt {
		display: grid;
		gap: 8px;
	}
	.gantt-head,
	.gantt-row {
		display: grid;
		grid-template-columns: minmax(150px, 1.2fr) 62px 62px minmax(180px, 2fr);
		gap: 8px;
		align-items: center;
	}
	.gantt-head {
		font-size: 0.72rem;
		font-weight: 650;
		text-transform: uppercase;
		color: var(--text-3);
		padding-bottom: 4px;
		border-bottom: 1px solid var(--border);
	}
	.weeks-axis {
		display: grid;
		text-align: center;
		font-size: 0.68rem;
	}
	.gantt-row {
		padding: 4px 0;
		border-radius: 6px;
	}
	.gantt-row.sel {
		background: var(--accent-soft);
	}
	.gname {
		display: flex;
		align-items: center;
		gap: 7px;
		border: 0;
		background: transparent;
		font: inherit;
		font-size: 0.82rem;
		font-weight: 550;
		text-align: left;
		cursor: pointer;
		color: var(--text);
		padding: 2px 4px;
	}
	.gname i {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		flex-shrink: 0;
	}
	.gantt-row input {
		height: 28px;
		padding: 0 6px;
		font-size: 0.82rem;
		text-align: center;
	}
	.track {
		position: relative;
		height: 26px;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 6px;
		overflow: hidden;
	}
	.bar {
		position: absolute;
		top: 2px;
		bottom: 2px;
		border-radius: 4px;
		color: #fff;
		font-size: 0.7rem;
		font-weight: 650;
		display: grid;
		place-items: center;
		white-space: nowrap;
		overflow: hidden;
		transition: left 0.18s ease, width 0.18s ease;
	}
	.chart-svg {
		width: 100%;
		height: auto;
		display: block;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
	}
	.ax {
		font-size: 10px;
		fill: var(--text-3);
	}
	.viewer-box {
		padding: 10px;
	}
	.vhead {
		padding: 2px 6px 8px;
	}
	@media (max-width: 1120px) {
		.two-col {
			grid-template-columns: 1fr;
		}
	}
</style>
