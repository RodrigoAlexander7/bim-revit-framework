<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { ProjectSummary } from '$lib/api/types';
	import Empty from '$lib/components/Empty.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import { dateTime, PROJECT_ID, slugify, soles } from '$lib/format';
	import { errorText, toast } from '$lib/stores/toast.svelte';

	let projects = $state<ProjectSummary[] | null>(null);
	let name = $state('');
	let id = $state('');
	let idTouched = $state(false);
	let creating = $state(false);
	let showForm = $state(false);
	let confirmDelete = $state<string | null>(null);
	let deleting = $state<string | null>(null);

	const effectiveId = $derived(idTouched ? id : slugify(name));
	const validId = $derived(PROJECT_ID.test(effectiveId));

	function readiness(p: ProjectSummary): number {
		return [p.versions.length > 0, p.cad_levels.length > 0, p.has_preliminary, p.has_control].filter(Boolean).length;
	}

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

	async function remove(projectId: string) {
		deleting = projectId;
		try {
			await api.deleteProject(projectId);
			toast('Proyecto eliminado.', 'ok');
			confirmDelete = null;
			await load();
		} catch (e) {
			toast(errorText(e), 'error');
		} finally {
			deleting = null;
		}
	}

	onMount(load);
</script>

<svelte:head><title>Proyectos · KipuBIM 5D</title></svelte:head>

<div class="head row">
	<div>
		<h1>Proyectos BIM 5D</h1>
		<p class="muted">Cada proyecto agrupa su modelo Revit/JSON, planos DXF 2D, presupuestos Excel y auditorías en vivo.</p>
	</div>
	<span class="spacer"></span>
	<button class="btn primary" onclick={() => (showForm = !showForm)}>
		<Icon name="plus" size={15} />
		Nuevo proyecto
	</button>
</div>

{#if showForm}
	<form class="card card-pad create" onsubmit={create}>
		<label>
			Nombre del proyecto
			<input bind:value={name} placeholder="Ej. Edificio multifamiliar Cayma" required maxlength="120" />
		</label>
		<label>
			Identificador (slug)
			<input
				value={effectiveId}
				oninput={(e) => ((id = e.currentTarget.value), (idTouched = true))}
				class:invalid={effectiveId && !validId}
				placeholder="edificio-cayma"
			/>
			<span class="faint hint">Se usa en Revit (Número de proyecto) y AutoCAD (KIPUPROYECTO).</span>
		</label>
		<div class="row">
			<button class="btn primary" disabled={!validId || !name.trim() || creating}>
				<Icon name="check" size={15} />
				Crear e ir a Centro de datos
			</button>
			<button class="btn ghost" type="button" onclick={() => (showForm = false)}>Cancelar</button>
		</div>
	</form>
{/if}

{#if projects === null}
	<p class="muted">Cargando proyectos…</p>
{:else if projects.length === 0}
	<Empty
		icon="folder"
		title="Todavía no hay proyectos"
		text="Crea un proyecto aquí o pulsa «Sincronizar» desde el plugin de Revit: KipuBIM crea el entorno automáticamente."
	>
		<button class="btn primary" onclick={() => (showForm = true)}>
			<Icon name="plus" size={15} />
			Crear primer proyecto
		</button>
	</Empty>
{:else}
	<div class="list">
		{#each projects as p (p.project_id)}
			{@const ready = readiness(p)}
			<article class="card project">
				<a class="proj-link" href="/p/{p.project_id}{p.versions.length ? '' : '/datos'}">
					<div class="row top-row">
						<h2>{p.name}</h2>
						<span class="spacer"></span>
						{#each p.versions as v}<span class="chip ok">{v}</span>{/each}
					</div>
					<span class="mono faint">{p.project_id}</span>

					<div class="total-wrap">
						{#if p.latest_total_pen}
							<span class="faint tlabel">Presupuesto auditado ({p.versions.at(-1)})</span>
							<div class="total num">{soles(p.latest_total_pen)}</div>
						{:else}
							<span class="chip medium">
								<Icon name="alert" size={12} />
								Pendiente de modelo 3D (Revit o JSON)
							</span>
						{/if}
					</div>

					<div class="progress-wrap">
						<div class="row phead">
							<span class="faint">Insumos cargados</span>
							<strong class="mono">{ready}/4</strong>
						</div>
						<div class="pbar"><div style="width: {(ready / 4) * 100}%"></div></div>
					</div>

					<div class="row badges">
						<span class="chip" class:ok={p.versions.length}>
							<Icon name={p.versions.length ? 'check' : 'box'} size={11} />
							3D {p.versions.length ? `${p.versions.length}v` : '—'}
						</span>
						<span class="chip" class:ok={p.cad_levels.length}>
							<Icon name={p.cad_levels.length ? 'check' : 'layers'} size={11} />
							DXF {p.cad_levels.length ? `${p.cad_levels.length} niv.` : '—'}
						</span>
						<span class="chip" class:ok={p.has_preliminary}>
							<Icon name={p.has_preliminary ? 'check' : 'file-spreadsheet'} size={11} />
							Preliminar
						</span>
						<span class="chip" class:ok={p.has_control}>
							<Icon name={p.has_control ? 'check' : 'scale'} size={11} />
							Control S10
						</span>
					</div>
				</a>

				<div class="card-foot row">
					<span class="faint updated">Actualizado {dateTime(p.updated_at)}</span>
					<span class="spacer"></span>
					<a class="btn small ghost" href="/p/{p.project_id}/datos">
						<Icon name="database" size={13} /> Datos
					</a>
					{#if confirmDelete === p.project_id}
						<button class="btn small danger" disabled={deleting === p.project_id} onclick={() => remove(p.project_id)}>
							Confirmar
						</button>
						<button class="btn small ghost" onclick={() => (confirmDelete = null)}>No</button>
					{:else}
						<button class="btn small ghost del" onclick={() => (confirmDelete = p.project_id)} title="Eliminar proyecto">
							<Icon name="trash" size={13} />
						</button>
					{/if}
				</div>
			</article>
		{/each}
	</div>
{/if}

<style>
	.head {
		margin-bottom: 20px;
		align-items: flex-end;
	}
	.head p {
		margin: 4px 0 0;
	}
	.create {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 14px;
		margin-bottom: 20px;
		align-items: start;
	}
	.create .row {
		grid-column: 1 / -1;
	}
	.hint {
		font-weight: 400;
		font-size: 0.76rem;
	}
	.invalid {
		border-color: var(--high);
	}
	.list {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
		gap: 16px;
	}
	.project {
		display: flex;
		flex-direction: column;
		overflow: hidden;
		transition:
			box-shadow 0.18s ease,
			border-color 0.18s ease;
	}
	.project:hover {
		border-color: var(--accent);
		box-shadow: var(--shadow-md);
	}
	.proj-link {
		padding: 18px 18px 14px;
		display: grid;
		gap: 10px;
		color: inherit;
		text-decoration: none;
		flex: 1;
	}
	.proj-link:hover {
		text-decoration: none;
	}
	.total-wrap {
		display: grid;
		gap: 3px;
		justify-items: start;
		margin: 2px 0;
	}
	.tlabel {
		font-size: 0.74rem;
		text-transform: uppercase;
		letter-spacing: 0.04em;
	}
	.total {
		text-align: left;
		font-size: 1.4rem;
		font-weight: 700;
		color: var(--brand);
	}
	.progress-wrap {
		display: grid;
		gap: 5px;
	}
	.phead {
		justify-content: space-between;
		font-size: 0.76rem;
	}
	.pbar {
		height: 5px;
		border-radius: 999px;
		background: var(--surface-3);
		overflow: hidden;
	}
	.pbar div {
		height: 100%;
		background: var(--accent);
	}
	.badges {
		gap: 6px;
	}
	.card-foot {
		padding: 9px 14px 9px 18px;
		background: var(--surface-2);
		border-top: 1px solid var(--border);
		gap: 6px;
	}
	.updated {
		font-size: 0.76rem;
	}
	.del:hover {
		color: var(--high);
	}
	@media (max-width: 720px) {
		.create {
			grid-template-columns: 1fr;
		}
		.list {
			grid-template-columns: 1fr;
		}
	}
</style>
