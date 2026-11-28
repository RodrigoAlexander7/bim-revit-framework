<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { APU, NoBimEstimate, PriceComponent, Scenario, ScenarioResult, TeamData } from '$lib/api/types';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Kpi from '$lib/components/Kpi.svelte';
	import { pct, qty, signedSoles, soles, trend } from '$lib/format';
	import { COMPONENT_LABEL } from '$lib/labels';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText } from '$lib/stores/toast.svelte';

	const store = useProject();
	let catalog = $state<APU[]>([]);
	let team = $state<TeamData | null>(null);
	let teamResults = $state<ScenarioResult[]>([]);
	let crew = $state(8);

	// Simulador en vivo
	let kind = $state<'price_change' | 'alternative'>('price_change');
	let part = $state('TODAS');
	let component = $state<PriceComponent>('materiales_pen');
	let change = $state(10);
	let alternative = $state('');
	let live = $state<ScenarioResult | null>(null);
	let liveError = $state<string | null>(null);
	let timer: ReturnType<typeof setTimeout> | undefined;

	// Costo de no usar BIM
	let factor = $state<number | null>(null);
	let noBim = $state<NoBimEstimate | null>(null);

	const partUnit = $derived(catalog.find((a) => a.code === part)?.unit);
	const alternatives = $derived(catalog.filter((a) => a.code !== part && a.unit === partUnit));
	const factorOptions = $derived((team?.no_bim_assumptions ?? []).filter((a) => a.value >= 1));

	onMount(async () => {
		[catalog, team] = await Promise.all([api.catalog(), api.teamData()]);
		factor ??= factorOptions[0]?.value ?? null;
	});

	$effect(() => {
		void store.revision;
		void crew;
		if (!store.hasModel) return;
		api.scenarios(store.id, store.version, crew).then((r) => (teamResults = r)).catch(() => (teamResults = []));
	});

	$effect(() => {
		// Reevalúa con un pequeño retardo mientras se mueve el deslizador.
		const scenario: Scenario = {
			id: 'SIM',
			name: 'Simulación',
			kind,
			part_code: part,
			component: kind === 'price_change' ? component : null,
			change_pct: kind === 'price_change' ? change : null,
			alternative_code: kind === 'alternative' ? alternative || null : null,
			assumption: 'Simulación interactiva en la Web App',
			source: 'Usuario'
		};
		void store.revision;
		void crew;
		clearTimeout(timer);
		if (!store.hasModel || (kind === 'alternative' && (!alternative || part === 'TODAS'))) {
			live = null;
			return;
		}
		timer = setTimeout(async () => {
			try {
				live = await api.evaluateScenario(store.id, scenario, store.version, crew);
				liveError = null;
			} catch (e) {
				live = null;
				liveError = errorText(e);
			}
		}, 180);
	});

	$effect(() => {
		void store.revision;
		if (!store.hasModel) return;
		api.noBim(store.id, store.version, factor).then((n) => (noBim = n)).catch(() => (noBim = null));
	});
</script>

{#if !store.hasModel}
	<Empty
		icon="sliders"
		title="Sin presupuesto para simular escenarios"
		text="Los escenarios what-if y el cálculo de costo de no usar BIM se aplican sobre el presupuesto del modelo 3D."
	>
		<a class="btn primary" href="/p/{store.id}/datos">
			<Icon name="database" size={15} /> Ir a Centro de datos
		</a>
	</Empty>
{:else}
	<div class="layout">
		<section class="card card-pad sim">
			<div class="section-title"><h2>Simulador what-if</h2><span class="faint">el motor recalcula con los APUs; la IA no interviene</span></div>
			<div class="form">
				<label>Tipo
					<select bind:value={kind}>
						<option value="price_change">Variación de precio de insumos</option>
						<option value="alternative">Alternativa constructiva</option>
					</select>
				</label>
				<label>Partida
					<select bind:value={part}>
						{#if kind === 'price_change'}<option value="TODAS">TODAS las partidas</option>{/if}
						{#each catalog as a}<option value={a.code}>{a.code} · {a.name}</option>{/each}
					</select>
				</label>
				{#if kind === 'price_change'}
					<label>Componente
						<select bind:value={component}>
							{#each Object.entries(COMPONENT_LABEL) as [k, l]}<option value={k}>{l}</option>{/each}
						</select>
					</label>
					<label>Variación: <b class="num">{change > 0 ? '+' : ''}{change} %</b>
						<input type="range" min="-30" max="50" step="1" bind:value={change} />
					</label>
				{:else}
					<label>Reemplazar por (misma unidad: {partUnit ?? '—'})
						<select bind:value={alternative}>
							<option value="">— elegir —</option>
							{#each alternatives as a}<option value={a.code}>{a.code} · {a.name}</option>{/each}
						</select>
					</label>
				{/if}
				<label>Cuadrilla (personas) <input type="number" min="1" max="200" bind:value={crew} /></label>
			</div>

			{#if liveError}<p class="error">{liveError}</p>{/if}
			{#if live}
				<div class="kpis">
					<Kpi label="Costo" value={soles(live.total_after_pen)} hint="antes {soles(live.total_before_pen)}" />
					<Kpi label="Impacto" value={signedSoles(live.delta_pen)} hint={pct(live.delta_pct, true)} tone={trend(live.delta_pen) === 'up' ? 'up' : trend(live.delta_pen) === 'down' ? 'down' : 'default'} />
					<Kpi label="Horas-hombre" value={qty(live.labor_hours_after)} hint="antes {qty(live.labor_hours_before)}" />
					<Kpi label="Plazo (días-cuadrilla)" value={qty(live.crew_days_after)} hint="antes {qty(live.crew_days_before)}" />
				</div>
				{#each live.warnings as w}<p class="warn">⚠️ {w}</p>{/each}
				{#if live.lines.length}
					<table>
						<thead><tr><th>Partida</th><th class="num">Metrado</th><th class="num">P.U. antes → después</th><th class="num">Merma (cant.)</th><th class="num">Δ</th></tr></thead>
						<tbody>
							{#each live.lines.slice(0, 12) as l}
								<tr>
									<td><span class="mono">{l.code}</span> {l.name}{#if l.replaced_by}<div class="faint small">→ {l.replaced_by}</div>{/if}</td>
									<td class="num">{qty(l.quantity, l.unit)}</td>
									<td class="num">{soles(l.unit_price_before_pen)} → {soles(l.unit_price_after_pen)}</td>
									<td class="num">{qty(l.waste_quantity_before)} → {qty(l.waste_quantity_after)}</td>
									<td class="num">{signedSoles(l.delta_pen)}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
				<details class="assumptions"><summary>Supuestos</summary><ul>{#each live.assumptions as a}<li>{a}</li>{/each}</ul></details>
			{/if}
		</section>

		<div class="grid">
			<section class="card card-pad">
				<div class="section-title"><h3>Costo de no usar BIM</h3></div>
				<label>Factor de recargo por corregir en obra (adenda)
					{#if factorOptions.length}
						<select bind:value={factor}>
							{#each factorOptions as o}<option value={o.value}>{o.value} × — {o.name} ({o.source})</option>{/each}
						</select>
					{:else}
						<input type="number" step="0.1" min="1" placeholder="Ej. 1.5 (supuesto del equipo)" bind:value={factor} />
					{/if}
				</label>
				{#if noBim}
					<div class="kpis two">
						<Kpi label="Detectado en escritorio" value={soles(noBim.detected_impact_pen)} hint="{noBim.alerts_counted} alertas con impacto" />
						<Kpi label="Ahorro frente a adendas" value={noBim.savings_pen ? soles(noBim.savings_pen) : '—'} hint={noBim.cost_in_field_pen ? `costaría ${soles(noBim.cost_in_field_pen)} en obra` : 'elige un factor'} tone="ok" />
					</div>
					<ul class="faint small">{#each noBim.assumptions as a}<li>{a}</li>{/each}</ul>
				{/if}
			</section>

			<section class="card card-pad">
				<div class="section-title"><h3>Escenarios del equipo</h3><span class="faint">pestaña «Escenarios» del libro</span></div>
				{#each teamResults as r (r.scenario.id)}
					<div class="scenario">
						<div class="row">
							<strong>{r.scenario.name}</strong><span class="chip mono">{r.scenario.id}</span>
							<span class="spacer"></span>
							<b class="num" class:up={trend(r.delta_pen) === 'up'} class:down={trend(r.delta_pen) === 'down'}>{signedSoles(r.delta_pen)}</b>
							<span class="faint">{pct(r.delta_pct, true)}</span>
						</div>
						<div class="faint small">{r.scenario.assumption} · Fuente: {r.scenario.source}</div>
						<div class="small">HH {qty(r.labor_hours_before)} → {qty(r.labor_hours_after)} · días {qty(r.crew_days_before)} → {qty(r.crew_days_after)}</div>
					</div>
				{:else}
					<p class="muted">Sin escenarios cargados. Sube el libro del equipo en la pestaña Datos.</p>
				{/each}
			</section>
		</div>
	</div>
{/if}

<style>
	.layout {
		display: grid;
		grid-template-columns: minmax(0, 1.25fr) minmax(320px, 1fr);
		gap: 16px;
		align-items: start;
	}
	.sim {
		display: grid;
		gap: 14px;
	}
	.form {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
		gap: 12px;
	}
	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
		gap: 10px;
	}
	.kpis.two {
		margin-top: 12px;
	}
	.scenario {
		padding: 10px 0;
		border-bottom: 1px solid var(--border);
		display: grid;
		gap: 2px;
	}
	.scenario:last-child {
		border-bottom: 0;
	}
	.up {
		color: var(--high);
	}
	.down {
		color: var(--ok);
	}
	.small {
		font-size: 0.82rem;
	}
	.warn {
		margin: 0;
		color: #8a4b00;
	}
	.error {
		color: var(--high);
		margin: 0;
	}
	.assumptions summary {
		cursor: pointer;
		color: var(--text-2);
	}
	@media (max-width: 1100px) {
		.layout {
			grid-template-columns: 1fr;
		}
	}
</style>
