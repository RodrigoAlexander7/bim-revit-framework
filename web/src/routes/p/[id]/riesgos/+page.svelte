<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { MarketSnapshot, NormChunk, RiskReport } from '$lib/api/types';
	import AIText from '$lib/components/AIText.svelte';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { signedSoles, soles, toNumber } from '$lib/format';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText, toast } from '$lib/stores/toast.svelte';

	const store = useProject();
	let region = $state('arequipa');
	let risk = $state<RiskReport | null>(null);
	let market = $state<MarketSnapshot | null>(null);
	let loadingRisk = $state(false);

	// Buscador RAG Norma Técnica R.D. 073-2010
	let normaInfo = $state<{ available: boolean; total_chunks: number; total_pages: number; source: string } | null>(null);
	let query = $state('encofrado columnas concreto');
	let hits = $state<NormChunk[]>([]);
	let searching = $state(false);

	const maxBin = $derived(Math.max(...(risk?.histogram.map((b) => b.count) ?? [1]), 1));
	const maxTornado = $derived(
		Math.max(
			...(risk?.drivers.map((d) =>
				Math.max(Math.abs(toNumber(d.low_impact_pen) ?? 0), Math.abs(toNumber(d.high_impact_pen) ?? 0))
			) ?? [1]),
			1
		)
	);

	async function loadRisk() {
		if (!store.hasModel) {
			risk = null;
			return;
		}
		loadingRisk = true;
		try {
			risk = await api.risk(store.id, {
				version: store.version,
				region,
				gg_pct: store.ggPct,
				utility_pct: store.utilityPct,
				igv_pct: store.igvPct
			});
		} catch (e) {
			toast(errorText(e), 'error');
		} finally {
			loadingRisk = false;
		}
	}

	async function searchNorma(e?: Event) {
		e?.preventDefault();
		if (!query.trim()) return;
		searching = true;
		try {
			hits = await api.normaSearch(query.trim(), 5);
		} catch (err) {
			toast(errorText(err), 'error');
		} finally {
			searching = false;
		}
	}

	onMount(async () => {
		const [m, n] = await Promise.all([
			api.market().catch(() => null),
			api.normaStatus().catch(() => null)
		]);
		market = m;
		normaInfo = n;
		if (n?.available) searchNorma();
	});

	$effect(() => {
		void store.revision;
		void region;
		void store.ggPct;
		void store.utilityPct;
		void store.igvPct;
		loadRisk();
	});
</script>

<div class="grid">
	<!-- Cabecera de Mercado BCRP y Región INEI -->
	<section class="card card-pad row market-bar">
		<div>
			<h2>Evaluación de Riesgos (Monte Carlo) y Mercado BCRP</h2>
			<p class="muted small">
				Simulación determinista (1,000 iteraciones, semilla fija) sobre volatilidad de insumos + tipo de cambio oficial + área geográfica INEI.
			</p>
		</div>
		<span class="spacer"></span>
		{#if market}
			<span class="chip" class:ok={market.live} title={market.source}>
				USD/PEN: <b>S/ {market.usd_pen_rate.toFixed(3)}</b> · {market.live ? 'En vivo' : 'Ref. local'}
			</span>
		{/if}
		<label class="reg-sel">
			<span>Ubicación</span>
			<select bind:value={region}>
				<option value="arequipa">Arequipa (Área INEI 6 · 1.00×)</option>
				<option value="lima">Lima (Área INEI 2 · 0.98×)</option>
				<option value="cusco">Cusco (Área INEI 4 · 1.04×)</option>
				<option value="trujillo">Trujillo (Área INEI 1 · 0.99×)</option>
			</select>
		</label>
	</section>

	{#if !store.hasModel}
		<Empty
			icon="trending-up"
			title="Sin modelo 3D para simular riesgos"
			text="Sincroniza v1 desde Revit o sube v1.json en Centro de datos para correr Monte Carlo (P50 / P80 / P95). Abajo ya puedes consultar el RAG de la Norma Técnica de Metrados y referencias de mercado."
		>
			<a class="btn primary" href="/p/{store.id}/datos">
				<Icon name="database" size={15} /> Ir a Centro de datos
			</a>
		</Empty>
	{:else if risk}
		<div class="kpis">
			<Kpi label="Presupuesto base ({risk.region_label})" value={soles(risk.base_total_pen)} hint="Factor regional {risk.region_factor.toFixed(2)}× · con GG+U+IGV" />
			<Kpi label="P50 (Escenario esperado)" value={soles(risk.p50_total_pen)} hint="50 % de probabilidad de no superar este monto" />
			<Kpi
				label="P80 (Contingencia sugerida)"
				value={soles(risk.p80_total_pen)}
				hint="Reserva recomendada: {signedSoles(risk.recommended_contingency_pen)} (+{risk.recommended_contingency_pct.toFixed(1)} %)"
				tone="ai"
			/>
			<Kpi label="P95 (Escenario crítico)" value={soles(risk.p95_total_pen)} hint="Alza simultánea de acero, acabados y tipo de cambio" tone="high" />
		</div>

		{#if risk.ai_brief}
			<AIText title="Dictamen de mitigación de riesgos" report={risk.ai_brief} loading={loadingRisk} onrefresh={loadRisk} />
		{/if}

		<div class="two-col">
			<!-- Histograma Monte Carlo -->
			<section class="card card-pad">
				<div class="section-title">
					<h3>Distribución Monte Carlo ({risk.iterations} simulaciones)</h3>
					<span class="faint small">semilla = {risk.seed} (reproducible)</span>
				</div>
				<svg viewBox="0 0 560 190" class="chart-svg" role="img" aria-label="Histograma Monte Carlo">
					{#each risk.histogram as b, i}
						{@const n = risk.histogram.length}
						{@const step = 520 / n}
						{@const h = (b.count / maxBin) * 140}
						<rect
							x={20 + i * step + 3}
							y={160 - h}
							width={Math.max(step - 6, 8)}
							height={h}
							rx="3"
							fill="#ddd6fe"
							stroke="#6d28d9"
							stroke-width="1"
						>
							<title>{soles(b.min_pen)} – {soles(b.max_pen)}: {b.count} casos</title>
						</rect>
					{/each}
					<text x="20" y="180" class="ax">{soles(risk.histogram[0]?.min_pen)}</text>
					<text x="540" y="180" text-anchor="end" class="ax">{soles(risk.histogram.at(-1)?.max_pen)}</text>
				</svg>
				<details class="assump">
					<summary>Supuestos del modelo matemático ({risk.assumptions.length})</summary>
					<ul>{#each risk.assumptions as a}<li>{a}</li>{/each}</ul>
				</details>
			</section>

			<!-- Gráfico Tornado de drivers -->
			<section class="card card-pad">
				<div class="section-title">
					<h3>Sensibilidad por familia de insumos (Tornado)</h3>
					<span class="faint small">ordenado por contribución a la varianza</span>
				</div>
				<div class="tornado">
					{#each risk.drivers as d}
						{@const hi = Math.abs(toNumber(d.high_impact_pen) ?? 0)}
						{@const lo = Math.abs(toNumber(d.low_impact_pen) ?? 0)}
						<div class="trow">
							<div class="row tight">
								<strong>{d.driver}</strong>
								{#if d.usd_sensitive}<span class="chip low">USD</span>{/if}
								<span class="spacer"></span>
								<span class="mono faint">±{d.volatility_pct}% · {d.variance_share_pct.toFixed(0)}% del riesgo</span>
							</div>
							<div class="tbars">
								<span class="tlo num">{signedSoles(d.low_impact_pen)}</span>
								<div class="ttrack">
									<div class="tneg" style="width: {(lo / maxTornado) * 50}%"></div>
									<div class="tpos" style="width: {(hi / maxTornado) * 50}%"></div>
								</div>
								<span class="thi num">{signedSoles(d.high_impact_pen)}</span>
							</div>
						</div>
					{/each}
				</div>
			</section>
		</div>
	{/if}

	<!-- RAG Normativo real sobre data/NORMA TÉCNICA - METRADOS PARA OBRAS DE EDIFICACION.pdf + Mercado -->
	<div class="two-col">
		<section class="card card-pad">
			<div class="section-title">
				<Icon name="book-open" size={16} />
				<h3>RAG Normativo · Norma Técnica de Metrados (R.D. 073-2010/VIVIENDA)</h3>
				{#if normaInfo?.available}
					<span class="chip ok">{normaInfo.total_pages} págs · {normaInfo.total_chunks} fragmentos</span>
				{:else}
					<span class="chip medium">PDF no encontrado</span>
				{/if}
			</div>
			<form class="row search-form" onsubmit={searchNorma}>
				<input
					type="search"
					bind:value={query}
					placeholder="Ej. encofrado de columnas, descuento de vanos, tarrajeo, acero…"
					class="grow"
				/>
				<button class="btn primary" type="submit" disabled={searching}>
					{searching ? 'Buscando…' : 'Consultar norma'}
				</button>
			</form>
			<div class="hits">
				{#each hits as h (h.chunk_id)}
					<article class="hit">
						<div class="row">
							<span class="chip low mono">{h.section}</span>
							<strong>{h.title}</strong>
							<span class="spacer"></span>
							<span class="faint small">Pág. {h.page} · {Math.round(h.score * 100)}%</span>
						</div>
						<p class="muted small">{h.excerpt}</p>
					</article>
				{:else}
					<p class="muted small">Escribe una consulta para recuperar artículos textuales de la norma.</p>
				{/each}
			</div>
		</section>

		{#if market}
			<section class="card card-pad">
				<div class="section-title">
					<h3>Referencias de mercado y proveedores B2B</h3>
					<span class="chip">{market.live ? 'BCRP / FX en vivo' : 'Caché local'}</span>
				</div>
				<div class="scroll-x">
					<table>
						<thead><tr><th>Insumo referencial</th><th>Und.</th><th class="num">Rango ref.</th><th>Fuente</th></tr></thead>
						<tbody>
							{#each market.material_benchmarks as b}
								<tr>
									<td>{b.material}</td>
									<td class="mono">{b.unit}</td>
									<td class="num">{b.range_pen}</td>
									<td class="faint small">{b.source}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
				<p class="muted small note-box">{market.supplier_note}</p>
			</section>
		{/if}
	</div>
</div>

<style>
	.market-bar p {
		margin: 3px 0 0;
	}
	.small {
		font-size: 0.8rem;
	}
	.reg-sel {
		display: inline-flex;
		align-items: center;
		gap: 6px;
	}
	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
		gap: 14px;
	}
	.two-col {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
		gap: 16px;
		align-items: start;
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
	.assump {
		margin-top: 10px;
		font-size: 0.82rem;
	}
	.assump summary {
		cursor: pointer;
		color: var(--text-2);
		font-weight: 550;
	}
	.assump ul {
		margin: 6px 0 0;
		padding-left: 18px;
		color: var(--text-2);
	}
	.tornado {
		display: grid;
		gap: 10px;
	}
	.trow {
		display: grid;
		gap: 4px;
		font-size: 0.84rem;
	}
	.tight {
		gap: 6px;
	}
	.tbars {
		display: grid;
		grid-template-columns: 90px 1fr 90px;
		gap: 8px;
		align-items: center;
		font-size: 0.78rem;
	}
	.tlo {
		color: var(--ok);
	}
	.thi {
		color: var(--high);
	}
	.ttrack {
		position: relative;
		height: 12px;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: 999px;
		display: flex;
		align-items: center;
		justify-content: center;
	}
	.tneg {
		position: absolute;
		right: 50%;
		top: 1px;
		bottom: 1px;
		background: #22c55e;
		border-radius: 999px 0 0 999px;
	}
	.tpos {
		position: absolute;
		left: 50%;
		top: 1px;
		bottom: 1px;
		background: #ef4444;
		border-radius: 0 999px 999px 0;
	}
	.search-form {
		margin-bottom: 12px;
	}
	.grow {
		flex: 1;
	}
	.hits {
		display: grid;
		gap: 8px;
	}
	.hit {
		padding: 10px 12px;
		border-radius: var(--radius-sm);
		background: var(--surface-2);
		border: 1px solid var(--border);
		display: grid;
		gap: 5px;
	}
	.hit p {
		margin: 0;
		line-height: 1.48;
	}
	.note-box {
		margin: 12px 0 0;
		padding: 10px 12px;
		border-radius: var(--radius-sm);
		background: var(--surface-2);
		border: 1px solid var(--border);
	}
</style>
