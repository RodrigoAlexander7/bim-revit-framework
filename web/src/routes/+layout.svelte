<script lang="ts">
	import '../app.css';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { Health } from '$lib/api/types';
	import Icon from '$lib/components/Icon.svelte';
	import Toasts from '$lib/components/Toasts.svelte';

	let { children } = $props();
	let health = $state<Health | null>(null);
	let offline = $state(false);
	const inProject = $derived(page.url.pathname.startsWith('/p/'));

	onMount(() => {
		const ping = () =>
			api
				.health()
				.then((h) => ((health = h), (offline = false)))
				.catch(() => (offline = true));
		ping();
		const t = setInterval(ping, 15000);
		return () => clearInterval(t);
	});
</script>

<header class="top">
	<a class="brand" href="/">
		<img src="/favicon.svg" alt="" width="24" height="24" />
		<span>KipuBIM <b>5D</b></span>
	</a>
	<span class="divider"></span>
	<a class="nav-link" href="/" class:active={!inProject}>
		<Icon name="folder" size={14} />
		<span>Proyectos</span>
	</a>
	<span class="spacer"></span>
	{#if offline}
		<span class="status bad">
			<Icon name="alert" size={13} />
			Sin conexión con el servidor
		</span>
	{:else if health}
		<span class="status" title="Partidas cargadas en el catálogo activo">
			<Icon name="database" size={13} />
			{health.apus} APUs · {health.team_data ? 'Libro del equipo' : 'Catálogo base'}
		</span>
		<span
			class="status"
			class:ai={health.ai.enabled}
			title={health.ai.enabled ? `Modelo Gemini activo: ${health.ai.model}` : 'Configura GEMINI_API_KEY en backend/.env para activar IA generativa'}
		>
			<Icon name="sparkles" size={13} />
			{health.ai.enabled ? `IA: ${health.ai.model}` : 'IA en modo plantilla'}
		</span>
	{/if}
</header>

<main class:workspace={inProject}>
	{@render children()}
</main>

{#if !inProject}
	<footer class="foot faint">
		KipuBIM 5D — Auditoría presupuestal BIM 5D. Prototipo académico de apoyo técnico; los resultados requieren verificación profesional.
	</footer>
{/if}

<Toasts />

<style>
	.top {
		display: flex;
		align-items: center;
		gap: 12px;
		height: 52px;
		padding: 0 20px;
		background: #091d27;
		border-bottom: 1px solid rgb(255 255 255 / 8%);
		color: #e2e8f0;
		position: sticky;
		top: 0;
		z-index: 30;
	}
	.brand {
		display: flex;
		gap: 8px;
		align-items: center;
		color: #fff;
		font-size: 1rem;
		font-weight: 650;
		text-decoration: none;
		letter-spacing: -0.01em;
	}
	.brand:hover {
		text-decoration: none;
	}
	.brand b {
		color: #2dd4bf;
	}
	.divider {
		width: 1px;
		height: 18px;
		background: rgb(255 255 255 / 16%);
	}
	.nav-link {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		padding: 5px 10px;
		border-radius: 6px;
		color: #cbd5e1;
		font-size: 0.84rem;
		font-weight: 550;
		text-decoration: none;
		transition: background 0.15s, color 0.15s;
	}
	.nav-link:hover,
	.nav-link.active {
		background: rgb(255 255 255 / 10%);
		color: #fff;
		text-decoration: none;
	}
	.spacer {
		flex: 1;
	}
	.status {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-size: 0.77rem;
		font-weight: 550;
		padding: 4px 10px;
		border-radius: 999px;
		background: rgb(255 255 255 / 8%);
		border: 1px solid rgb(255 255 255 / 10%);
		color: #cbd5e1;
		white-space: nowrap;
	}
	.status.ai {
		background: rgb(124 58 237 / 28%);
		border-color: rgb(167 139 250 / 35%);
		color: #ede9fe;
	}
	.status.bad {
		background: rgb(220 38 38 / 38%);
		border-color: rgb(248 113 113 / 40%);
		color: #fff;
	}
	main {
		max-width: 1320px;
		margin: 0 auto;
		padding: 24px 20px;
		min-height: calc(100vh - 110px);
	}
	main.workspace {
		max-width: none;
		margin: 0;
		padding: 0;
		min-height: calc(100vh - 52px);
	}
	.foot {
		text-align: center;
		font-size: 0.76rem;
		padding: 14px 20px 24px;
	}
	@media (max-width: 720px) {
		.status:first-of-type {
			display: none;
		}
		main {
			padding: 14px;
		}
	}
</style>
