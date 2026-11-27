<script lang="ts">
	import { page } from '$app/state';
	import { onDestroy, onMount } from 'svelte';
	import { ProjectStore, setProject } from '$lib/stores/project.svelte';

	let { children } = $props();
	const store = setProject(new ProjectStore(page.params.id!));

	const tabs = [
		{ href: '', label: 'Resumen' },
		{ href: '/auditoria', label: 'Auditoría' },
		{ href: '/presupuesto', label: 'Presupuesto' },
		{ href: '/cambios', label: 'Cambios v1 → v2' },
		{ href: '/escenarios', label: 'Escenarios' },
		{ href: '/contraste', label: 'Contraste S10' },
		{ href: '/modelo', label: 'Modelo 3D' },
		{ href: '/datos', label: 'Datos' }
	];
	const base = $derived(`/p/${store.id}`);
	const current = $derived(page.url.pathname.replace(base, '').replace(/\/$/, ''));

	onMount(() => {
		store.load();
		store.startLive();
	});
	onDestroy(() => store.stop());

	$effect(() => {
		// Navegar directo de un proyecto a otro: el estado es por proyecto, se recarga entero.
		if (page.params.id && page.params.id !== store.id) location.reload();
	});
</script>

<svelte:head><title>{store.summary?.name ?? store.id} · KipuBIM 5D</title></svelte:head>

<div class="project-head">
	<div class="title">
		<a href="/" class="faint back">← Proyectos</a>
		<h1>{store.summary?.name ?? store.id}</h1>
		<span class="mono faint">{store.id}</span>
	</div>
	<span class="spacer"></span>
	<div class="row live">
		<span class="pill" class:on={store.live === 'open'} title="Actualización en vivo de esta página">
			<i></i>{store.live === 'open' ? 'En vivo' : store.live === 'connecting' ? 'Conectando…' : 'Reconectando…'}
		</span>
		<span class="pill" class:on={store.revitOnline} title="Plugin de Revit conectado a este proyecto">
			<i></i>Revit
		</span>
		<span class="pill" class:on={store.autocadOnline} title="Plugin de AutoCAD conectado a este proyecto">
			<i></i>AutoCAD
		</span>
	</div>
	{#if store.versions.length}
		<label class="version">
			Versión
			<select value={store.version} onchange={(e) => store.setVersion(e.currentTarget.value)}>
				{#each store.versions as v}<option value={v}>{v}</option>{/each}
			</select>
		</label>
	{/if}
</div>

<nav class="tabs" aria-label="Secciones del proyecto">
	{#each tabs as t}
		<a href="{base}{t.href}" class:active={current === t.href} aria-current={current === t.href ? 'page' : undefined}>{t.label}</a>
	{/each}
</nav>

{#if store.error}
	<div class="card card-pad error">{store.error} <a href="/">Volver a proyectos</a></div>
{:else}
	{@render children()}
{/if}

<style>
	.project-head {
		display: flex;
		align-items: flex-end;
		gap: 16px;
		flex-wrap: wrap;
		margin-bottom: 14px;
	}
	.title {
		display: grid;
		gap: 2px;
	}
	.back {
		font-size: 0.82rem;
	}
	.spacer {
		flex: 1;
	}
	.live {
		gap: 6px;
	}
	.pill {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-size: 0.78rem;
		font-weight: 600;
		padding: 3px 10px;
		border-radius: 999px;
		background: var(--surface);
		border: 1px solid var(--border);
		color: var(--text-3);
	}
	.pill i {
		width: 7px;
		height: 7px;
		border-radius: 50%;
		background: var(--border-strong);
	}
	.pill.on {
		color: var(--ok);
		border-color: var(--ok-soft);
	}
	.pill.on i {
		background: var(--ok);
		box-shadow: 0 0 0 3px var(--ok-soft);
	}
	.version {
		grid-auto-flow: column;
		align-items: center;
		gap: 8px;
	}
	.tabs {
		display: flex;
		gap: 2px;
		border-bottom: 1px solid var(--border);
		margin-bottom: 18px;
		overflow-x: auto;
	}
	.tabs a {
		padding: 10px 14px;
		color: var(--text-2);
		font-weight: 550;
		border-bottom: 2px solid transparent;
		white-space: nowrap;
		text-decoration: none;
	}
	.tabs a:hover {
		color: var(--text);
	}
	.tabs a.active {
		color: var(--brand);
		border-bottom-color: var(--accent);
	}
	.error {
		border-color: var(--high-soft);
		color: var(--high);
	}
</style>
