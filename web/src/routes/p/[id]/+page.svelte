<script lang="ts">
	import { api } from '$lib/api/client';
	import type { AIText as AITextT, Alert, ExamResult, NoBimEstimate } from '$lib/api/types';
	import AIText from '$lib/components/AIText.svelte';
	import AlertItem from '$lib/components/AlertItem.svelte';
	import Empty from '$lib/components/Empty.svelte';
	import ExecutiveDashboard from '$lib/components/ExecutiveDashboard.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { pct, signedSoles, soles, trend } from '$lib/format';
	import { ALERT_FAMILY, FAMILY_LABEL } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';
	import Viewer3D from '$lib/viewer/Viewer3D.svelte';

	const store = useProject();
	let report = $state<AITextT | null>(null);
	let reportLoading = $state(false);
	let exam = $state<ExamResult | null>(null);
	let noBim = $state<NoBimEstimate | null>(null);

	const alerts = $derived(store.audit?.alerts ?? []);
	const high = $derived(alerts.filter((a) => a.severity === 'high').length);
	const review = $derived(alerts.filter((a) => a.requires_engineer_review).length);
	const families = $derived(
		(['duplicidad', 'desfase', 'fantasma'] as const).map((f) => ({
			key: f,
			label: FAMILY_LABEL[f],
			count: alerts.filter((a) => ALERT_FAMILY[a.type] === f).length
		}))
	);
	const elements = $derived([...(store.model?.elements ?? []), ...(store.cad?.elements ?? [])]);

	async function loadReport() {
		if (!store.hasModel) return;
		reportLoading = true;
		try {
			report = await api.auditReport(store.id, store.version);
		} catch {
			report = null;
		} finally {
			reportLoading = false;
		}
	}

	$effect(() => {
		void store.revision;
		if (!store.hasModel) return;
		loadReport();
		api.exam(store.id, store.version).then((e) => (exam = e)).catch(() => (exam = null));
		api.noBim(store.id, store.version).then((n) => (noBim = n)).catch(() => (noBim = null));
	});

	function focus(a: Alert) {
		store.highlight([...new Set([...(a.element_ids ?? []), ...(a.element_id ? [a.element_id] : [])])]);
	}
</script>

{#if store.loading}
	<p class="muted">Cargando proyecto…</p>
{:else if !store.hasModel}
	<Empty
		icon="layout-dashboard"
		title="Este proyecto todavía no tiene un modelo 3D"
		text="Sincroniza desde Revit (Número de proyecto «{store.id}») o sube v1.json en Centro de datos. Ya tienes {store.readinessCount}/4 insumos cargados."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
		{#if store.hasCad}
			<a class="btn" href="/p/{store.id}/modelo">
				<Icon name="box" size={15} /> Ver plano 2D en Visor
			</a>
		{/if}
		{#if store.hasPreliminary}
			<a class="btn" href="/p/{store.id}/auditoria">
				<Icon name="shield" size={15} /> Revisar Excel preliminar
			</a>
		{/if}
	</Empty>
{:else if store.role === 'gerencia'}
	<ExecutiveDashboard {report} {reportLoading} {exam} {noBim} onrefreshReport={loadReport} />
{:else}
	<div class="kpis">
		<Kpi
			label="Presupuesto total {store.version} (c/ IGV)"
			value={soles(store.budgetPie.total)}
			hint="CD {soles(store.audit?.total_cost_pen)} · GG {store.ggPct}% · U {store.utilityPct}% · IGV {store.igvPct}%"
		/>
		<Kpi
			label="Variación vs. anterior"
			value={store.audit?.delta_vs_previous_pen ? signedSoles(store.audit.delta_vs_previous_pen) : '—'}
			hint={store.audit?.delta_pct != null ? pct(store.audit.delta_pct, true) : 'Primera versión'}
			tone={trend(store.audit?.delta_vs_previous_pen) === 'up' ? 'up' : trend(store.audit?.delta_vs_previous_pen) === 'down' ? 'down' : 'default'}
		/>
		<Kpi label="Alertas" value={String(alerts.length)} hint="{high} de severidad alta · {review} para revisión" tone={high ? 'high' : 'default'} />
		<Kpi
			label="Impacto detectado"
			value={soles(noBim?.detected_impact_pen)}
			hint="omisiones y duplicidades antes de construir"
			tone="ok"
		/>
		{#if exam && exam.total}
			<Kpi label="Autoevaluación" value="{exam.detected}/{exam.total}" hint="errores sembrados detectados" tone={exam.detected === exam.total ? 'ok' : 'high'} />
		{/if}
	</div>

	<div class="grid main">
		<div class="grid">
			<AIText title="Resumen ejecutivo" {report} loading={reportLoading} onrefresh={loadReport} />

			<section class="card card-pad">
				<div class="section-title">
					<h3>Las 3 alertas críticas</h3>
					<span class="spacer"></span>
					<a href="/p/{store.id}/auditoria">Ver auditoría completa →</a>
				</div>
				<div class="families">
					{#each families as f}
						<a class="family" href="/p/{store.id}/auditoria?f={f.key}">
							<strong class="num">{f.count}</strong>
							<span>{f.label}</span>
						</a>
					{/each}
				</div>
			</section>

			<section class="grid">
				{#each alerts.filter((a) => a.severity === 'high').slice(0, 4) as a (a.id)}
					<AlertItem alert={a} onfocus={focus} active={store.selection.length > 0 && (a.element_ids.some((i) => store.selection.includes(i)) || store.selection.includes(a.element_id ?? ''))} />
				{/each}
			</section>
		</div>

		<section class="card viewer-card">
			<div class="row vhead">
				<h3>Modelo {store.version}</h3>
				<span class="faint">{store.model?.elements.length ?? 0} elementos 3D · {store.cad?.elements.length ?? 0} del plano 2D</span>
				<span class="spacer"></span>
				<a href="/p/{store.id}/modelo">Abrir visor →</a>
			</div>
			<Viewer3D {elements} selected={store.selection} onselect={(id) => store.highlight(id ? [id] : [])} height="460px" />
		</section>
	</div>
{/if}

<style>
	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
		gap: 14px;
		margin-bottom: 16px;
	}
	.main {
		grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
		align-items: start;
	}
	.families {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 10px;
	}
	.family {
		display: grid;
		gap: 2px;
		padding: 12px;
		border-radius: var(--radius-sm);
		background: var(--surface-2);
		border: 1px solid var(--border);
		color: var(--text);
		text-decoration: none;
	}
	.family:hover {
		border-color: var(--accent);
		text-decoration: none;
	}
	.family strong {
		font-size: 1.6rem;
		text-align: left;
	}
	.viewer-card {
		padding: 12px;
		position: sticky;
		top: 64px;
	}
	.vhead {
		margin: 0 4px 10px;
	}
	@media (max-width: 1100px) {
		.main {
			grid-template-columns: 1fr;
		}
		.viewer-card {
			position: static;
		}
	}
</style>
