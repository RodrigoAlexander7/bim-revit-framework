<script lang="ts">
	import { api } from '$lib/api/client';
	import type {
		AIText as AITextT,
		ExamResult,
		MarketSnapshot,
		NoBimEstimate,
		PhasesReport,
		RiskReport
	} from '$lib/api/types';
	import AIText from '$lib/components/AIText.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import { pct, signedSoles, soles } from '$lib/format';
	import { ALERT_FAMILY, FAMILY_LABEL } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';
	import Viewer3D from '$lib/viewer/Viewer3D.svelte';

	interface Props {
		report: AITextT | null;
		reportLoading: boolean;
		exam: ExamResult | null;
		noBim: NoBimEstimate | null;
		onrefreshReport: () => void;
	}

	let { report, reportLoading, exam, noBim, onrefreshReport }: Props = $props();

	const store = useProject();

	let phases = $state<PhasesReport | null>(null);
	let risk = $state<RiskReport | null>(null);
	let market = $state<MarketSnapshot | null>(null);
	let loadingExtras = $state(false);
	let show3D = $state(false);
	let donutMode = $state<'phases' | 'pie'>('phases');
	let hoveredSlice = $state<number | null>(null);
	let hoveredWeek = $state<number | null>(null);

	$effect(() => {
		void store.revision;
		const v = store.version;
		if (!store.hasModel || !v) return;
		loadingExtras = true;
		Promise.all([
			api
				.phases(store.id, {
					version: v,
					gg_pct: store.ggPct,
					utility_pct: store.utilityPct,
					igv_pct: store.igvPct
				})
				.catch(() => null),
			api
				.risk(store.id, {
					version: v,
					region: 'arequipa',
					iterations: 1000,
					gg_pct: store.ggPct,
					utility_pct: store.utilityPct,
					igv_pct: store.igvPct
				})
				.catch(() => null),
			api.market().catch(() => null)
		])
			.then(([p, r, m]) => {
				phases = p;
				risk = r;
				market = m;
			})
			.finally(() => {
				loadingExtras = false;
			});
	});

	const alerts = $derived(store.audit?.alerts ?? []);
	const highAlerts = $derived(alerts.filter((a) => a.severity === 'high'));
	const pie = $derived(store.budgetPie);
	const usdRate = $derived(risk?.usd_pen_rate ?? market?.usd_pen_rate ?? 3.75);
	const totalUsd = $derived(usdRate > 0 ? pie.total / usdRate : 0);

	// Semáforo ejecutivo
	const healthStatus = $derived.by(() => {
		if (highAlerts.length === 0) {
			return {
				tone: 'ok' as const,
				badge: 'LISTO PARA APROBACIÓN',
				headline: 'Sin observaciones críticas de auditoría',
				detail: 'Presupuesto trazado al modelo 3D y listo para emisión de expediente.'
			};
		}
		if (highAlerts.length <= 2) {
			return {
				tone: 'warn' as const,
				badge: 'APROBACIÓN CONDICIONADA',
				headline: `${highAlerts.length} observaciones críticas por validar`,
				detail: `Impacto potencial interceptado de ${soles(noBim?.detected_impact_pen ?? 0)} antes de licitar.`
			};
		}
		return {
			tone: 'high' as const,
			badge: 'REQUIERE CORRECCIÓN PREVIA',
			headline: `${highAlerts.length} riesgos críticos detectados antes de obra`,
			detail: `Se interceptó ${soles(noBim?.detected_impact_pen ?? 0)} en desvíos, duplicidades u omisiones.`
		};
	});

	// Datos del Donut
	interface DonutSlice {
		label: string;
		value: number;
		color: string;
		sub: string;
	}

	const PHASE_PALETTE = ['#0f766e', '#0284c7', '#d97706', '#7c3aed', '#475569'];
	const PIE_PALETTE = ['#0f766e', '#0284c7', '#d97706', '#64748b'];

	const donutSlices = $derived.by<DonutSlice[]>(() => {
		if (donutMode === 'phases' && phases && phases.phases.length > 0) {
			return phases.phases
				.filter((p) => Number(p.totals.total_pen) > 0)
				.map((p, idx) => ({
					label: p.name,
					value: Number(p.totals.total_pen),
					color: p.color || PHASE_PALETTE[idx % PHASE_PALETTE.length],
					sub: `Sem ${p.start_week}–${p.start_week + p.duration_weeks - 1} · ${p.part_count} partidas`
				}));
		}
		return [
			{ label: 'Costo Directo', value: pie.cd, color: PIE_PALETTE[0], sub: 'Ejecución física' },
			{ label: `Gastos Generales (${store.ggPct}%)`, value: pie.gg, color: PIE_PALETTE[1], sub: 'Dirección y obra' },
			{ label: `Utilidad (${store.utilityPct}%)`, value: pie.util, color: PIE_PALETTE[2], sub: 'Margen contratista' },
			{ label: `IGV (${store.igvPct}%)`, value: pie.igv, color: PIE_PALETTE[3], sub: 'Impuesto de ley' }
		].filter((s) => s.value > 0);
	});

	const donutTotal = $derived(donutSlices.reduce((acc, s) => acc + s.value, 0));

	const donutArcs = $derived.by(() => {
		const r = 68;
		const c = 2 * Math.PI * r;
		let offset = 0;
		return donutSlices.map((s) => {
			const frac = donutTotal > 0 ? s.value / donutTotal : 0;
			const len = frac * c;
			const arc = {
				...s,
				frac,
				pctVal: frac * 100,
				dashArray: `${Math.max(len - 1.5, 0)} ${c}`,
				dashOffset: -offset
			};
			offset += len;
			return arc;
		});
	});

	const activeSlice = $derived(hoveredSlice !== null ? donutArcs[hoveredSlice] ?? null : null);

	// Pareto Top 6 partidas (agrupadas por código desde store.budget.lines)
	const pareto = $derived.by(() => {
		const byCode = new Map<string, { code: string; name: string; unit: string; subtotal: number }>();
		for (const l of store.budget?.lines ?? []) {
			const prev = byCode.get(l.code);
			const sub = Number(l.subtotal_pen);
			if (prev) prev.subtotal += sub;
			else byCode.set(l.code, { code: l.code, name: l.name, unit: l.unit, subtotal: sub });
		}
		const sorted = [...byCode.values()].sort((a, b) => b.subtotal - a.subtotal);
		const totalCd = sorted.reduce((acc, x) => acc + x.subtotal, 0) || 1;
		const top = sorted.slice(0, 6);
		let acc = 0;
		const items = top.map((it) => {
			acc += it.subtotal;
			return {
				...it,
				sharePct: (it.subtotal / totalCd) * 100,
				cumPct: (acc / totalCd) * 100
			};
		});
		const topSharePct = items.length ? items[items.length - 1].cumPct : 0;
		const maxVal = items[0]?.subtotal || 1;
		return { items, totalCount: sorted.length, topSharePct, maxVal };
	});

	// Curva S y caja semanal
	const cashflow = $derived(phases?.cashflow ?? []);
	const peakWeek = $derived.by(() => {
		if (!cashflow.length) return null;
		return cashflow.reduce((best, w) => (Number(w.weekly_total_pen) > Number(best.weekly_total_pen) ? w : best), cashflow[0]);
	});

	const sCurveSvg = $derived.by(() => {
		const W = 520;
		const H = 185;
		const padL = 16;
		const padR = 16;
		const padT = 18;
		const padB = 26;
		const plotW = W - padL - padR;
		const plotH = H - padT - padB;
		const n = cashflow.length;
		if (!n) return null;

		const maxWeekly = Math.max(...cashflow.map((c) => Number(c.weekly_total_pen)), 1);
		const maxCum = Math.max(...cashflow.map((c) => Number(c.cumulative_total_pen)), 1);
		const slotW = plotW / n;
		const barW = Math.max(6, Math.min(26, slotW * 0.56));

		const pts = cashflow.map((c, i) => {
			const cx = padL + slotW * i + slotW / 2;
			const barH = (Number(c.weekly_total_pen) / maxWeekly) * (plotH * 0.72);
			const barY = padT + plotH - barH;
			const cumY = padT + plotH - (Number(c.cumulative_total_pen) / maxCum) * plotH;
			return { ...c, idx: i, cx, barX: cx - barW / 2, barW, barH, barY, cumY };
		});

		const linePath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.cx.toFixed(1)} ${p.cumY.toFixed(1)}`).join(' ');
		const areaPath =
			pts.length > 0
				? `${linePath} L ${pts[pts.length - 1].cx.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${pts[0].cx.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`
				: '';

		return { W, H, padT, padB, plotH, pts, linePath, areaPath };
	});

	// Termómetro Monte Carlo
	const riskGauge = $derived.by(() => {
		if (!risk) return null;
		const base = Number(risk.base_total_pen);
		const p50 = Number(risk.p50_total_pen);
		const p80 = Number(risk.p80_total_pen);
		const p95 = Number(risk.p95_total_pen);
		const minV = Math.min(base, p50) * 0.96;
		const maxV = Math.max(p95, p80, base) * 1.02;
		const span = Math.max(maxV - minV, 1);
		const pos = (v: number) => Math.max(2, Math.min(98, ((v - minV) / span) * 100));
		return {
			base,
			p50,
			p80,
			p95,
			basePos: pos(base),
			p50Pos: pos(p50),
			p80Pos: pos(p80),
			p95Pos: pos(p95)
		};
	});

	const families = $derived(
		(['duplicidad', 'desfase', 'fantasma'] as const).map((f) => ({
			key: f,
			label: FAMILY_LABEL[f],
			count: alerts.filter((a) => ALERT_FAMILY[a.type] === f).length
		}))
	);

	const elements = $derived([...(store.model?.elements ?? []), ...(store.cad?.elements ?? [])]);

	const pdfHref = $derived(
		api.downloadUrl.expedientePdf(store.id, {
			version: store.version,
			region: 'arequipa',
			gg_pct: store.ggPct,
			utility_pct: store.utilityPct,
			igv_pct: store.igvPct
		})
	);
	const xlsxHref = $derived(
		api.downloadUrl.expedienteXlsx(store.id, {
			version: store.version,
			region: 'arequipa',
			gg_pct: store.ggPct,
			utility_pct: store.utilityPct,
			igv_pct: store.igvPct
		})
	);

	function usd(amount: number): string {
		return new Intl.NumberFormat('en-US', {
			style: 'currency',
			currency: 'USD',
			maximumFractionDigits: 0
		}).format(amount);
	}

	function compactSoles(amount: number): string {
		if (amount >= 1_000_000) return `S/ ${(amount / 1_000_000).toFixed(2)}M`;
		if (amount >= 1_000) return `S/ ${(amount / 1_000).toFixed(1)}k`;
		return `S/ ${amount.toFixed(0)}`;
	}
</script>

<div class="exec-wrap">
	<!-- 1. HERO SEMÁFORO DE DECISIÓN EJECUTIVA -->
	<section class="hero-board tone-{healthStatus.tone}">
		<div class="hero-left">
			<div class="status-row">
				<span class="traffic-pill tone-{healthStatus.tone}">
					<i></i>
					{healthStatus.badge}
				</span>
				<span class="ver-tag">Versión {store.version}</span>
				{#if market || risk}
					<span class="fx-pill" title="Tipo de cambio oficial consultado para sensibilidad">
						USD/PEN {usdRate.toFixed(3)} · {market?.live ? 'BCRP en vivo' : 'Ref. BCRP'}
					</span>
				{/if}
			</div>
			<h2>{healthStatus.headline}</h2>
			<p class="hero-sub">{healthStatus.detail}</p>
		</div>

		<div class="hero-actions">
			<a class="hbtn primary" href={pdfHref} target="_blank" rel="noopener">
				<Icon name="file-text" size={15} />
				Expediente PDF
			</a>
			<a class="hbtn" href={xlsxHref} target="_blank" rel="noopener">
				<Icon name="file-spreadsheet" size={15} />
				Expediente Excel
			</a>
			<button type="button" class="hbtn ghost" onclick={() => (show3D = !show3D)}>
				<Icon name="box" size={15} />
				{show3D ? 'Ocultar 3D' : 'Ver modelo 3D'}
			</button>
		</div>
	</section>

	{#if show3D}
		<section class="card viewer-drawer">
			<div class="row vhead">
				<h3>Vista 3D ejecutiva · {store.version}</h3>
				<span class="faint">{store.model?.elements.length ?? 0} elementos 3D · {store.cad?.elements.length ?? 0} plano 2D</span>
				<span class="spacer"></span>
				<a class="btn small" href="/p/{store.id}/modelo">Abrir visor completo →</a>
			</div>
			<Viewer3D {elements} selected={store.selection} onselect={(id) => store.highlight(id ? [id] : [])} height="380px" />
		</section>
	{/if}

	<!-- 2. TARJETAS KPI EJECUTIVAS DE ALTO IMPACTO -->
	<section class="exec-kpis">
		<div class="ekpi accent">
			<div class="ekpi-top">
				<span>Inversión Total (c/ IGV)</span>
				<Icon name="calculator" size={16} />
			</div>
			<div class="ekpi-val num">{soles(pie.total)}</div>
			<div class="ekpi-sub">
				<span>≈ {usd(totalUsd)} USD</span>
				{#if store.audit?.delta_vs_previous_pen}
					<b class:up={Number(store.audit.delta_vs_previous_pen) > 0} class:down={Number(store.audit.delta_vs_previous_pen) < 0}>
						{signedSoles(store.audit.delta_vs_previous_pen)} ({pct(store.audit.delta_pct, true)})
					</b>
				{/if}
			</div>
			<div class="micro-stack" title="Costo Directo · GG · Utilidad · IGV">
				<span style="width: {(pie.cd / (pie.total || 1)) * 100}%; background: #0f766e"></span>
				<span style="width: {(pie.gg / (pie.total || 1)) * 100}%; background: #0284c7"></span>
				<span style="width: {(pie.util / (pie.total || 1)) * 100}%; background: #d97706"></span>
				<span style="width: {(pie.igv / (pie.total || 1)) * 100}%; background: #94a3b8"></span>
			</div>
		</div>

		<div class="ekpi risk">
			<div class="ekpi-top">
				<span>Contingencia Recomendada (P80)</span>
				<Icon name="trending-up" size={16} />
			</div>
			<div class="ekpi-val num">
				{#if risk}
					+{soles(risk.recommended_contingency_pen)}
				{:else}
					{loadingExtras ? 'Simulando…' : '—'}
				{/if}
			</div>
			<div class="ekpi-sub">
				{#if risk}
					<span>+{risk.recommended_contingency_pct.toFixed(1)}% sobre base · P80 {compactSoles(Number(risk.p80_total_pen))}</span>
				{:else}
					<span>Monte Carlo 1,000 escenarios</span>
				{/if}
			</div>
		</div>

		<div class="ekpi ok">
			<div class="ekpi-top">
				<span>Ahorro / Riesgo Evitado (BIM)</span>
				<Icon name="shield" size={16} />
			</div>
			<div class="ekpi-val num">{soles(noBim?.savings_pen ?? noBim?.detected_impact_pen ?? 0)}</div>
			<div class="ekpi-sub">
				<span>{alerts.length} hallazgos ({highAlerts.length} críticos) detectados en diseño</span>
			</div>
		</div>

		<div class="ekpi schedule">
			<div class="ekpi-top">
				<span>Horizonte y Pico de Caja</span>
				<Icon name="calendar" size={16} />
			</div>
			<div class="ekpi-val num">
				{#if phases}
					{phases.total_weeks} semanas
				{:else}
					{loadingExtras ? 'Cargando…' : '—'}
				{/if}
			</div>
			<div class="ekpi-sub">
				{#if peakWeek}
					<span>Pico sem. {peakWeek.week}: {soles(peakWeek.weekly_total_pen)}</span>
				{:else}
					<span>{phases?.phases.length ?? 4} fases de compra</span>
				{/if}
			</div>
		</div>
	</section>

	<!-- 3. FILA VISUAL 1: DONUT COMPOSICIÓN + PARETO 80/20 -->
	<section class="vis-grid">
		<article class="card card-pad">
			<div class="card-head">
				<div>
					<h3>Composición de la Inversión</h3>
					<p class="muted tiny">Distribución visual del presupuesto total con IGV</p>
				</div>
				<div class="seg" role="group" aria-label="Modo de gráfico">
					<button type="button" class:on={donutMode === 'phases'} onclick={() => (donutMode = 'phases')}>Por fase</button>
					<button type="button" class:on={donutMode === 'pie'} onclick={() => (donutMode = 'pie')}>Estructura Pie</button>
				</div>
			</div>

			<div class="donut-layout">
				<div class="donut-box">
					<svg viewBox="0 0 180 180" class="donut-svg" role="img" aria-label="Gráfico de composición presupuestal">
						<circle cx="90" cy="90" r="68" fill="none" stroke="#eef2f6" stroke-width="22" />
						{#each donutArcs as arc, i}
							<circle
								cx="90"
								cy="90"
								r="68"
								fill="none"
								stroke={arc.color}
								stroke-width={hoveredSlice === i ? 26 : 22}
								stroke-dasharray={arc.dashArray}
								stroke-dashoffset={arc.dashOffset}
								transform="rotate(-90 90 90)"
								class="donut-seg"
								role="presentation"
								onmouseenter={() => (hoveredSlice = i)}
								onmouseleave={() => (hoveredSlice = null)}
							/>
						{/each}
					</svg>
					<div class="donut-center">
						{#if activeSlice}
							<span class="dc-pct">{activeSlice.pctVal.toFixed(1)}%</span>
							<strong class="dc-val num">{compactSoles(activeSlice.value)}</strong>
							<span class="dc-lbl">{activeSlice.label}</span>
						{:else}
							<span class="dc-pct">100%</span>
							<strong class="dc-val num">{compactSoles(donutTotal)}</strong>
							<span class="dc-lbl">{donutMode === 'phases' ? 'Total obra' : 'Presupuesto'}</span>
						{/if}
					</div>
				</div>

				<ul class="donut-legend">
					{#each donutArcs as arc, i}
						<li
							class:active={hoveredSlice === i}
							onmouseenter={() => (hoveredSlice = i)}
							onmouseleave={() => (hoveredSlice = null)}
						>
							<span class="dot" style="background: {arc.color}"></span>
							<div class="leg-info">
								<strong>{arc.label}</strong>
								<span>{arc.sub}</span>
							</div>
							<div class="leg-nums">
								<b class="num">{soles(arc.value)}</b>
								<span>{arc.pctVal.toFixed(1)}%</span>
							</div>
						</li>
					{/each}
				</ul>
			</div>
		</article>

		<article class="card card-pad">
			<div class="card-head">
				<div>
					<h3>Pareto 80/20 · Partidas que mueven el costo</h3>
					<p class="muted tiny">
						Las top {pareto.items.length} de {pareto.totalCount} partidas concentran el
						<b>{pareto.topSharePct.toFixed(1)}%</b> del Costo Directo
					</p>
				</div>
				<a class="link-sm" href="/p/{store.id}/presupuesto">Presupuesto completo →</a>
			</div>

			<div class="pareto-list">
				{#each pareto.items as item, idx}
					<div class="p-row">
						<div class="p-meta">
							<span class="p-rank">{idx + 1}</span>
							<span class="mono p-code">{item.code}</span>
							<span class="p-name" title={item.name}>{item.name}</span>
							<b class="num p-money">{soles(item.subtotal)}</b>
						</div>
						<div class="p-track">
							<div
								class="p-bar"
								style="width: {(item.subtotal / pareto.maxVal) * 100}%; background: {idx < 2 ? '#0f766e' : idx < 4 ? '#0284c7' : '#64748b'}"
							></div>
							<span class="p-pct num">{item.sharePct.toFixed(1)}%</span>
						</div>
					</div>
				{/each}
			</div>
		</article>
	</section>

	<!-- 4. FILA VISUAL 2: CURVA S DE CAJA + TERMÓMETRO MONTE CARLO -->
	<section class="vis-grid">
		<article class="card card-pad">
			<div class="card-head">
				<div>
					<h3>Curva S y Desembolso de Caja por Semana</h3>
					<p class="muted tiny">Flujo de capital requerido por avance constructivo (4D → 5D)</p>
				</div>
				<a class="link-sm" href="/p/{store.id}/fases">Editar Gantt →</a>
			</div>

			{#if sCurveSvg}
				{@const activeW = hoveredWeek !== null ? sCurveSvg.pts[hoveredWeek] : null}
				<div class="scurve-tooltip">
					{#if activeW}
						<span><b>Semana {activeW.week}:</b> {soles(activeW.weekly_total_pen)} semanal</span>
						<span class="sep">·</span>
						<span><b>Acumulado:</b> {soles(activeW.cumulative_total_pen)} ({activeW.cumulative_pct.toFixed(1)}%)</span>
					{:else}
						<span class="muted">Pasa el cursor sobre las semanas para inspeccionar el flujo acumulado.</span>
					{/if}
				</div>

				<svg viewBox="0 0 {sCurveSvg.W} {sCurveSvg.H}" class="scurve-svg" role="img" aria-label="Curva S de flujo de caja">
					<defs>
						<linearGradient id="execAreaGrad" x1="0" y1="0" x2="0" y2="1">
							<stop offset="0%" stop-color="#0d9488" stop-opacity="0.28" />
							<stop offset="100%" stop-color="#0d9488" stop-opacity="0.02" />
						</linearGradient>
					</defs>

					<!-- Líneas horizontales guía -->
					{#each [0, 0.5, 1] as g}
						{@const y = sCurveSvg.padT + sCurveSvg.plotH * (1 - g)}
						<line x1="16" y1={y} x2={sCurveSvg.W - 16} y2={y} stroke="#e2e8f0" stroke-dasharray="3 3" />
					{/each}

					<!-- Área bajo Curva S -->
					<path d={sCurveSvg.areaPath} fill="url(#execAreaGrad)" />

					<!-- Barras semanales -->
					{#each sCurveSvg.pts as p}
						<rect
							x={p.barX}
							y={p.barY}
							width={p.barW}
							height={p.barH}
							rx="3"
							fill={hoveredWeek === p.idx ? '#0284c7' : '#bae6fd'}
							role="presentation"
							onmouseenter={() => (hoveredWeek = p.idx)}
							onmouseleave={() => (hoveredWeek = null)}
						/>
					{/each}

					<!-- Línea Curva S -->
					<path d={sCurveSvg.linePath} fill="none" stroke="#0f766e" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />

					<!-- Puntos + etiquetas X -->
					{#each sCurveSvg.pts as p}
						<circle
							cx={p.cx}
							cy={p.cumY}
							r={hoveredWeek === p.idx ? 5.5 : 3.2}
							fill={hoveredWeek === p.idx ? '#0f766e' : '#fff'}
							stroke="#0f766e"
							stroke-width="2"
							role="presentation"
							onmouseenter={() => (hoveredWeek = p.idx)}
							onmouseleave={() => (hoveredWeek = null)}
						/>
						{#if sCurveSvg.pts.length <= 16 || p.idx % 2 === 0 || p.idx === sCurveSvg.pts.length - 1}
							<text x={p.cx} y={sCurveSvg.H - 7} text-anchor="middle" class="svg-lbl">S{p.week}</text>
						{/if}
					{/each}
				</svg>

				{#if phases?.phases.length}
					<div class="phase-strip">
						{#each phases.phases as ph}
							<div class="pchip" style="border-left-color: {ph.color}">
								<span class="pchip-name">{ph.name}</span>
								<b class="num">{compactSoles(Number(ph.totals.total_pen))}</b>
								<small>Sem {ph.start_week}–{ph.start_week + ph.duration_weeks - 1}</small>
							</div>
						{/each}
					</div>
				{/if}
			{:else}
				<p class="muted">Calculando flujo de caja por fases…</p>
			{/if}
		</article>

		<article class="card card-pad">
			<div class="card-head">
				<div>
					<h3>Termómetro de Riesgo Financiero (Monte Carlo)</h3>
					<p class="muted tiny">
						{#if risk}
							{risk.iterations.toLocaleString('es-PE')} iteraciones · Región {risk.region_label} (×{risk.region_factor.toFixed(2)})
						{:else}
							Evaluando sensibilidad de costos y tipo de cambio…
						{/if}
					</p>
				</div>
				<a class="link-sm" href="/p/{store.id}/riesgos">Simulador y Norma →</a>
			</div>

			{#if risk && riskGauge}
				<div class="gauge-wrap">
					<div class="gauge-track">
						<div class="gauge-zone ok" style="left: 0%; width: {riskGauge.p50Pos}%"></div>
						<div class="gauge-zone warn" style="left: {riskGauge.p50Pos}%; width: {Math.max(riskGauge.p80Pos - riskGauge.p50Pos, 2)}%"></div>
						<div class="gauge-zone high" style="left: {riskGauge.p80Pos}%; width: {Math.max(100 - riskGauge.p80Pos, 2)}%"></div>

						<div class="g-pin base" style="left: {riskGauge.basePos}%" title="Presupuesto Base">
							<span class="g-dot"></span>
							<span class="g-tag">Base</span>
						</div>
						<div class="g-pin p80" style="left: {riskGauge.p80Pos}%" title="P80 recomendado">
							<span class="g-dot"></span>
							<span class="g-tag">P80</span>
						</div>
						<div class="g-pin p95" style="left: {riskGauge.p95Pos}%" title="P95 estrés">
							<span class="g-dot"></span>
							<span class="g-tag">P95</span>
						</div>
					</div>

					<div class="percentiles">
						<div class="pbox">
							<span>Esperado (P50)</span>
							<b class="num">{soles(risk.p50_total_pen)}</b>
						</div>
						<div class="pbox highlight">
							<span>Aprobación Segura (P80)</span>
							<b class="num">{soles(risk.p80_total_pen)}</b>
						</div>
						<div class="pbox stress">
							<span>Escenario Estrés (P95)</span>
							<b class="num">{soles(risk.p95_total_pen)}</b>
						</div>
					</div>
				</div>

				<div class="drivers-box">
					<h4>Top factores que explican la variabilidad</h4>
					{#each risk.drivers.slice(0, 3) as d}
						<div class="drv-row">
							<div class="drv-head">
								<span>
									{d.driver}
									{#if d.usd_sensitive}<em class="usd-tag">USD</em>{/if}
								</span>
								<b class="num">{d.variance_share_pct.toFixed(0)}% del riesgo</b>
							</div>
							<div class="drv-bar-bg">
								<div class="drv-bar-fill" style="width: {Math.min(100, d.variance_share_pct)}%"></div>
							</div>
						</div>
					{/each}
				</div>
			{:else}
				<p class="muted">Simulando distribución de contingencia…</p>
			{/if}
		</article>
	</section>

	<!-- 5. FILA FINAL: RESUMEN IA + SEMÁFORO DE AUDITORÍA COMPACTO -->
	<section class="vis-grid bottom-grid">
		<AIText title="Síntesis ejecutiva IA (verificada)" {report} loading={reportLoading} onrefresh={onrefreshReport} />

		<article class="card card-pad control-card">
			<div class="card-head">
				<div>
					<h3>Control de Auditoría y Calidad BIM</h3>
					<p class="muted tiny">Resumen de brechas interceptadas antes de obra</p>
				</div>
				<a class="link-sm" href="/p/{store.id}/auditoria">Detalle →</a>
			</div>

			<div class="fam-grid">
				{#each families as f}
					<a class="fam-pill" class:clean={f.count === 0} href="/p/{store.id}/auditoria?f={f.key}">
						<strong class="num">{f.count}</strong>
						<span>{f.label}</span>
					</a>
				{/each}
			</div>

			{#if exam && exam.total > 0}
				<div class="exam-banner" class:ok={exam.detected === exam.total}>
					<Icon name="check-circle" size={16} />
					<span>Autoevaluación de control: <b>{exam.detected}/{exam.total}</b> errores sembrados detectados automáticamente.</span>
				</div>
			{/if}

			<div class="quick-links">
				<a class="btn small" href="/p/{store.id}/cambios">
					<Icon name="diff" size={14} /> Impacto v1 → v2
				</a>
				<a class="btn small" href="/p/{store.id}/escenarios">
					<Icon name="sliders" size={14} /> Simulador What-If
				</a>
				<a class="btn small" href="/p/{store.id}/presupuesto">
					<Icon name="calculator" size={14} /> Pie y Partidas
				</a>
			</div>
		</article>
	</section>
</div>

<style>
	.exec-wrap {
		display: grid;
		gap: 16px;
	}

	/* 1. Hero Banner */
	.hero-board {
		background: linear-gradient(125deg, #0d2430 0%, #123849 58%, #0f4c5c 100%);
		color: #f8fafc;
		border-radius: 14px;
		padding: 20px 22px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 18px;
		flex-wrap: wrap;
		box-shadow: 0 10px 28px rgb(13 36 48 / 16%);
	}
	.hero-left {
		display: grid;
		gap: 6px;
		max-width: 720px;
	}
	.status-row {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-wrap: wrap;
	}
	.traffic-pill {
		display: inline-flex;
		align-items: center;
		gap: 7px;
		font-size: 0.72rem;
		font-weight: 750;
		letter-spacing: 0.06em;
		padding: 4px 10px;
		border-radius: 999px;
	}
	.traffic-pill i {
		width: 8px;
		height: 8px;
		border-radius: 50%;
	}
	.traffic-pill.tone-ok {
		background: rgb(22 163 74 / 22%);
		color: #86efac;
	}
	.traffic-pill.tone-ok i {
		background: #22c55e;
		box-shadow: 0 0 0 3px rgb(34 197 94 / 28%);
	}
	.traffic-pill.tone-warn {
		background: rgb(217 119 6 / 26%);
		color: #fde68a;
	}
	.traffic-pill.tone-warn i {
		background: #f59e0b;
		box-shadow: 0 0 0 3px rgb(245 158 11 / 28%);
	}
	.traffic-pill.tone-high {
		background: rgb(220 38 38 / 28%);
		color: #fecaca;
	}
	.traffic-pill.tone-high i {
		background: #ef4444;
		box-shadow: 0 0 0 3px rgb(239 68 68 / 28%);
	}
	.ver-tag,
	.fx-pill {
		font-size: 0.74rem;
		font-weight: 600;
		padding: 3px 9px;
		border-radius: 999px;
		background: rgb(255 255 255 / 10%);
		color: #cbd5e1;
	}
	.fx-pill {
		color: #99f6e4;
	}
	.hero-board h2 {
		font-size: 1.32rem;
		font-weight: 700;
		color: #fff;
		margin: 0;
		line-height: 1.25;
	}
	.hero-sub {
		margin: 0;
		color: #cbd5e1;
		font-size: 0.88rem;
	}
	.hero-actions {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-wrap: wrap;
	}
	.hbtn {
		display: inline-flex;
		align-items: center;
		gap: 7px;
		padding: 9px 14px;
		border-radius: 8px;
		font: inherit;
		font-size: 0.82rem;
		font-weight: 650;
		text-decoration: none;
		cursor: pointer;
		border: 1px solid rgb(255 255 255 / 18%);
		background: rgb(255 255 255 / 10%);
		color: #fff;
		transition: background 0.15s, transform 0.12s;
	}
	.hbtn:hover {
		background: rgb(255 255 255 / 18%);
		text-decoration: none;
	}
	.hbtn.primary {
		background: #0d9488;
		border-color: #14b8a6;
		color: #fff;
	}
	.hbtn.primary:hover {
		background: #0f766e;
	}
	.hbtn.ghost {
		background: transparent;
		color: #cbd5e1;
	}

	.viewer-drawer {
		padding: 12px;
	}
	.vhead {
		margin: 0 4px 10px;
	}

	/* 2. KPI Cards */
	.exec-kpis {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 14px;
	}
	.ekpi {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: 12px;
		padding: 15px 16px;
		display: grid;
		gap: 6px;
		border-top: 3px solid var(--accent);
	}
	.ekpi.risk {
		border-top-color: #d97706;
	}
	.ekpi.ok {
		border-top-color: #16a34a;
	}
	.ekpi.schedule {
		border-top-color: #0284c7;
	}
	.ekpi-top {
		display: flex;
		align-items: center;
		justify-content: space-between;
		font-size: 0.76rem;
		font-weight: 650;
		text-transform: uppercase;
		letter-spacing: 0.04em;
		color: var(--muted);
	}
	.ekpi-val {
		font-size: 1.52rem;
		font-weight: 760;
		color: var(--text);
		text-align: left;
		line-height: 1.15;
	}
	.ekpi-sub {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		flex-wrap: wrap;
		font-size: 0.78rem;
		color: var(--muted);
	}
	.ekpi-sub b.up {
		color: var(--high);
	}
	.ekpi-sub b.down {
		color: var(--ok);
	}
	.micro-stack {
		display: flex;
		height: 6px;
		border-radius: 999px;
		overflow: hidden;
		gap: 2px;
		margin-top: 2px;
	}

	/* 3. Visual Grids */
	.vis-grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 16px;
		align-items: stretch;
	}
	.card-head {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: 12px;
		margin-bottom: 14px;
	}
	.card-head h3 {
		font-size: 0.98rem;
		margin: 0;
	}
	.tiny {
		font-size: 0.78rem;
		margin: 2px 0 0;
	}
	.link-sm {
		font-size: 0.8rem;
		font-weight: 600;
		white-space: nowrap;
	}
	.seg {
		display: inline-flex;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 7px;
		padding: 2px;
	}
	.seg button {
		border: 0;
		background: transparent;
		font: inherit;
		font-size: 0.74rem;
		font-weight: 600;
		padding: 4px 9px;
		border-radius: 5px;
		color: var(--muted);
		cursor: pointer;
	}
	.seg button.on {
		background: var(--surface);
		color: var(--text);
		box-shadow: 0 1px 2px rgb(15 23 42 / 8%);
	}

	/* Donut */
	.donut-layout {
		display: grid;
		grid-template-columns: 175px minmax(0, 1fr);
		gap: 18px;
		align-items: center;
	}
	.donut-box {
		position: relative;
		width: 175px;
		height: 175px;
		margin: 0 auto;
	}
	.donut-svg {
		width: 100%;
		height: 100%;
	}
	.donut-seg {
		cursor: pointer;
		transition: stroke-width 0.15s ease;
	}
	.donut-center {
		position: absolute;
		inset: 0;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		text-align: center;
		padding: 24px;
		pointer-events: none;
	}
	.dc-pct {
		font-size: 0.72rem;
		font-weight: 700;
		color: var(--accent);
	}
	.dc-val {
		font-size: 1.02rem;
		font-weight: 760;
		color: var(--text);
		line-height: 1.2;
	}
	.dc-lbl {
		font-size: 0.7rem;
		color: var(--muted);
		max-width: 100%;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.donut-legend {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: 7px;
	}
	.donut-legend li {
		display: grid;
		grid-template-columns: 10px minmax(0, 1fr) auto;
		gap: 9px;
		align-items: center;
		padding: 6px 8px;
		border-radius: 8px;
		transition: background 0.12s;
	}
	.donut-legend li.active,
	.donut-legend li:hover {
		background: var(--surface-2);
	}
	.dot {
		width: 10px;
		height: 10px;
		border-radius: 3px;
	}
	.leg-info {
		display: grid;
		min-width: 0;
	}
	.leg-info strong {
		font-size: 0.82rem;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.leg-info span {
		font-size: 0.72rem;
		color: var(--muted);
	}
	.leg-nums {
		text-align: right;
		display: grid;
	}
	.leg-nums b {
		font-size: 0.82rem;
	}
	.leg-nums span {
		font-size: 0.72rem;
		color: var(--muted);
	}

	/* Pareto */
	.pareto-list {
		display: grid;
		gap: 10px;
	}
	.p-row {
		display: grid;
		gap: 4px;
	}
	.p-meta {
		display: grid;
		grid-template-columns: 20px auto minmax(0, 1fr) auto;
		align-items: center;
		gap: 7px;
		font-size: 0.8rem;
	}
	.p-rank {
		width: 18px;
		height: 18px;
		border-radius: 50%;
		background: var(--surface-2);
		color: var(--muted);
		font-size: 0.7rem;
		font-weight: 700;
		display: grid;
		place-items: center;
	}
	.p-code {
		font-size: 0.74rem;
		color: var(--accent);
		font-weight: 650;
	}
	.p-name {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		color: var(--text);
	}
	.p-money {
		font-size: 0.82rem;
	}
	.p-track {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 44px;
		align-items: center;
		gap: 8px;
	}
	.p-bar {
		height: 8px;
		border-radius: 999px;
		transition: width 0.25s ease;
	}
	.p-pct {
		font-size: 0.74rem;
		color: var(--muted);
	}

	/* Curva S */
	.scurve-tooltip {
		font-size: 0.78rem;
		padding: 6px 10px;
		border-radius: 7px;
		background: var(--surface-2);
		margin-bottom: 8px;
		display: flex;
		gap: 6px;
		flex-wrap: wrap;
	}
	.scurve-tooltip .sep {
		color: var(--muted);
	}
	.scurve-svg {
		width: 100%;
		height: auto;
		display: block;
	}
	.svg-lbl {
		font-size: 10px;
		fill: #64748b;
		font-family: inherit;
	}
	.phase-strip {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(115px, 1fr));
		gap: 8px;
		margin-top: 10px;
	}
	.pchip {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-left: 3px solid var(--accent);
		border-radius: 7px;
		padding: 7px 9px;
		display: grid;
		gap: 1px;
	}
	.pchip-name {
		font-size: 0.72rem;
		color: var(--muted);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.pchip b {
		font-size: 0.86rem;
		text-align: left;
	}
	.pchip small {
		font-size: 0.68rem;
		color: var(--muted);
	}

	/* Termómetro Riesgo */
	.gauge-wrap {
		display: grid;
		gap: 16px;
		margin-bottom: 14px;
	}
	.gauge-track {
		position: relative;
		height: 14px;
		border-radius: 999px;
		background: #e2e8f0;
		margin: 22px 6px 6px;
	}
	.gauge-zone {
		position: absolute;
		top: 0;
		bottom: 0;
	}
	.gauge-zone.ok {
		background: #86efac;
		border-radius: 999px 0 0 999px;
	}
	.gauge-zone.warn {
		background: #fcd34d;
	}
	.gauge-zone.high {
		background: #fca5a5;
		border-radius: 0 999px 999px 0;
	}
	.g-pin {
		position: absolute;
		top: 50%;
		transform: translate(-50%, -50%);
		display: flex;
		flex-direction: column;
		align-items: center;
	}
	.g-dot {
		width: 14px;
		height: 14px;
		border-radius: 50%;
		border: 2.5px solid #fff;
		box-shadow: 0 1px 4px rgb(15 23 42 / 30%);
	}
	.g-pin.base .g-dot {
		background: #0f766e;
	}
	.g-pin.p80 .g-dot {
		background: #d97706;
	}
	.g-pin.p95 .g-dot {
		background: #dc2626;
	}
	.g-tag {
		position: absolute;
		top: -22px;
		font-size: 0.68rem;
		font-weight: 750;
		color: var(--text);
		white-space: nowrap;
	}
	.percentiles {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 8px;
	}
	.pbox {
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 8px;
		padding: 9px 10px;
		display: grid;
		gap: 2px;
	}
	.pbox span {
		font-size: 0.7rem;
		color: var(--muted);
	}
	.pbox b {
		font-size: 0.9rem;
		text-align: left;
	}
	.pbox.highlight {
		background: #fffbeb;
		border-color: #fde68a;
	}
	.pbox.highlight b {
		color: #b45309;
	}
	.pbox.stress {
		background: #fef2f2;
		border-color: #fecaca;
	}
	.pbox.stress b {
		color: #b91c1c;
	}

	.drivers-box {
		display: grid;
		gap: 8px;
		padding-top: 10px;
		border-top: 1px solid var(--border);
	}
	.drivers-box h4 {
		margin: 0;
		font-size: 0.78rem;
		text-transform: uppercase;
		letter-spacing: 0.04em;
		color: var(--muted);
	}
	.drv-row {
		display: grid;
		gap: 4px;
	}
	.drv-head {
		display: flex;
		justify-content: space-between;
		font-size: 0.8rem;
	}
	.usd-tag {
		font-style: normal;
		font-size: 0.66rem;
		font-weight: 700;
		padding: 1px 5px;
		border-radius: 4px;
		background: #e0f2fe;
		color: #0369a1;
		margin-left: 5px;
	}
	.drv-bar-bg {
		height: 7px;
		border-radius: 999px;
		background: var(--surface-2);
		overflow: hidden;
	}
	.drv-bar-fill {
		height: 100%;
		border-radius: 999px;
		background: linear-gradient(90deg, #f59e0b, #dc2626);
	}

	/* Control card */
	.control-card {
		display: grid;
		gap: 12px;
		align-content: start;
	}
	.fam-grid {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 10px;
	}
	.fam-pill {
		display: grid;
		gap: 2px;
		padding: 12px;
		border-radius: 9px;
		background: #fef2f2;
		border: 1px solid #fecaca;
		color: var(--text);
		text-decoration: none;
	}
	.fam-pill.clean {
		background: #f0fdf4;
		border-color: #bbf7d0;
	}
	.fam-pill strong {
		font-size: 1.5rem;
		text-align: left;
	}
	.fam-pill span {
		font-size: 0.76rem;
		color: var(--muted);
	}
	.exam-banner {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 9px 12px;
		border-radius: 8px;
		background: #fffbeb;
		border: 1px solid #fde68a;
		font-size: 0.82rem;
	}
	.exam-banner.ok {
		background: #f0fdf4;
		border-color: #bbf7d0;
		color: #166534;
	}
	.quick-links {
		display: flex;
		gap: 8px;
		flex-wrap: wrap;
	}

	@media (max-width: 1180px) {
		.exec-kpis {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.vis-grid {
			grid-template-columns: 1fr;
		}
	}
	@media (max-width: 640px) {
		.exec-kpis {
			grid-template-columns: 1fr;
		}
		.donut-layout {
			grid-template-columns: 1fr;
		}
		.percentiles {
			grid-template-columns: 1fr;
		}
	}
</style>
