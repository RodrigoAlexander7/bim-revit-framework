<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { ProjectSummary } from '$lib/api/types';
	import Empty from '$lib/components/Empty.svelte';
	import { dateTime, PROJECT_ID, slugify, soles } from '$lib/format';
	import { errorText, toast } from '$lib/stores/toast.svelte';

	let projects = $state<ProjectSummary[] | null>(null);
	let name = $state('');
	let id = $state('');
	let idTouched = $state(false);
	let creating = $state(false);
	let showForm = $state(false);

	const effectiveId = $derived(idTouched ? id : slugify(name));
	const validId = $derived(PROJECT_ID.test(effectiveId));

	async function load() {
		try {
			projects = await api.projects();
		} catch (e) {
			projects = [];
			toast(errorText(e), 'error');
		}
	}

	async function create(ev: SubmitEvent) {
		ev.preventDefault();
		if (!validId || !name.trim()) return;
		creating = true;
		try {
			const p = await api.createProject({ project_id: effectiveId, name: name.trim() });
			toast(`Proyecto «${p.name}» creado.`, 'ok');
			await goto(`/p/${p.project_id}/datos`);
		} catch (e) {
			toast(errorText(e), 'error');
		} finally {
			creating = false;
		}
	}

	onMount(load);
</script>

<svelte:head><title>Proyectos · KipuBIM 5D</title></svelte:head>

<div class="head row">
	<div>
		<h1>Proyectos</h1>
		<p class="muted">Cada proyecto es un entorno separado: su modelo Revit, sus planos DXF y sus presupuestos.</p>
	</div>
	<span class="spacer"></span>
	<button class="btn primary" onclick={() => (showForm = !showForm)}>＋ Nuevo proyecto</button>
</div>

{#if showForm}
	<form class="card card-pad create" onsubmit={create}>
		<label>
			Nombre
			<input bind:value={name} placeholder="Edificio multifamiliar Cayma" required maxlength="120" />
		</label>
		<label>
			Identificador
			<input
				value={effectiveId}
				oninput={(e) => ((id = e.currentTarget.value), (idTouched = true))}
				class:invalid={effectiveId && !validId}
				placeholder="edificio-cayma"
			/>
			<span class="faint hint">Va en Revit (Gestionar → Información de proyecto → Número de proyecto) y en AutoCAD.</span>
		</label>
		<div class="row">
			<button class="btn primary" disabled={!validId || !name.trim() || creating}>Crear y cargar datos</button>
			<button class="btn ghost" type="button" onclick={() => (showForm = false)}>Cancelar</button>
		</div>
	</form>
{/if}

{#if projects === null}
	<p class="muted">Cargando…</p>
{:else if projects.length === 0}
	<Empty
		title="Todavía no hay proyectos"
		text="Crea uno aquí o pulsa «Sincronizar con KipuBIM» en Revit: el plugin lo vincula al modelo."
	>
		<button class="btn primary" onclick={() => (showForm = true)}>＋ Nuevo proyecto</button>
	</Empty>
{:else}
	<div class="list">
		{#each projects as p (p.project_id)}
			<a class="card project" href="/p/{p.project_id}">
				<div class="row">
					<h2>{p.name}</h2>
					<span class="spacer"></span>
					{#each p.versions as v}<span class="chip">{v}</span>{/each}
				</div>
				<span class="mono faint">{p.project_id}</span>
				<div class="total num">{p.latest_total_pen ? soles(p.latest_total_pen) : 'Sin modelo sincronizado'}</div>
				<div class="row badges">
					<span class="chip" class:ok={p.versions.length}>Revit {p.versions.length ? '✓' : '—'}</span>
					<span class="chip" class:ok={p.cad_levels.length}>DXF {p.cad_levels.length ? `✓ ${p.cad_levels.length} nivel(es)` : '—'}</span>
					<span class="chip" class:ok={p.has_preliminary}>Excel preliminar {p.has_preliminary ? '✓' : '—'}</span>
					<span class="chip" class:ok={p.has_control}>Control {p.has_control ? '✓' : '—'}</span>
				</div>
				<span class="faint updated">Actualizado {dateTime(p.updated_at)}</span>
			</a>
		{/each}
	</div>
{/if}

<style>
	.head {
		margin-bottom: 18px;
		align-items: flex-end;
	}
	.head p {
		margin: 4px 0 0;
	}
	.create {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 14px;
		margin-bottom: 18px;
		align-items: start;
	}
	.create .row {
		grid-column: 1 / -1;
	}
	.hint {
		font-weight: 400;
		font-size: 0.78rem;
	}
	.invalid {
		border-color: var(--high);
	}
	.list {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
		gap: 16px;
	}
	.project {
		display: grid;
		gap: 6px;
		padding: 16px 18px;
		color: inherit;
		text-decoration: none;
		transition:
			box-shadow 0.15s,
			border-color 0.15s;
	}
	.project:hover {
		text-decoration: none;
		border-color: var(--accent);
		box-shadow: var(--shadow-lg);
	}
	.total {
		text-align: left;
		font-size: 1.35rem;
		font-weight: 680;
		margin-top: 4px;
	}
	.badges {
		gap: 6px;
	}
	.updated {
		font-size: 0.78rem;
	}
	@media (max-width: 720px) {
		.create {
			grid-template-columns: 1fr;
		}
	}
</style>
