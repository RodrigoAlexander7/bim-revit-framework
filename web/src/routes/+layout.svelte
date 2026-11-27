<script lang="ts">
	import '../app.css';
	import { onMount } from 'svelte';
	import { api } from '$lib/api/client';
	import type { Health } from '$lib/api/types';
	import Toasts from '$lib/components/Toasts.svelte';

	let { children } = $props();
	let health = $state<Health | null>(null);
	let offline = $state(false);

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
		<img src="/favicon.svg" alt="" width="26" height="26" />
		<span>KipuBIM <b>5D</b></span>
	</a>
	<span class="tag">Auditoría presupuestal BIM 5D</span>
	<span class="spacer"></span>
	{#if offline}
		<span class="status bad">● Sin conexión con el servidor</span>
	{:else if health}
		<span class="status" title="Partidas del catálogo cargado">{health.apus} APUs{health.team_data ? ' · datos del equipo' : ' · catálogo de ejemplo'}</span>
		<span class="status" class:ai={health.ai.enabled} title={health.ai.model ?? 'Sin GEMINI_API_KEY'}>
			{health.ai.enabled ? `✦ IA: ${health.ai.model}` : 'IA desactivada (plantillas)'}
		</span>
	{/if}
</header>

<main>
	{@render children()}
</main>

<footer class="foot faint">
	KipuBIM 5D — prototipo académico. Los resultados son apoyo al ingeniero y requieren la verificación de un profesional
	competente; no constituyen diseño apto para ejecución.
</footer>

<Toasts />

<style>
	.top {
		display: flex;
		align-items: center;
		gap: 14px;
		height: 52px;
		padding: 0 20px;
		background: var(--brand);
		color: #e2f3f6;
		position: sticky;
		top: 0;
		z-index: 20;
	}
	.brand {
		display: flex;
		gap: 8px;
		align-items: center;
		color: #fff;
		font-size: 1.05rem;
		font-weight: 600;
		text-decoration: none;
	}
	.brand b {
		color: #5eead4;
	}
	.tag {
		font-size: 0.82rem;
		opacity: 0.75;
	}
	.spacer {
		flex: 1;
	}
	.status {
		font-size: 0.8rem;
		padding: 2px 10px;
		border-radius: 999px;
		background: rgb(255 255 255 / 10%);
	}
	.status.ai {
		background: rgb(167 139 250 / 25%);
		color: #f3e8ff;
	}
	.status.bad {
		background: rgb(220 38 38 / 35%);
		color: #fff;
	}
	main {
		max-width: 1440px;
		margin: 0 auto;
		padding: 20px;
		min-height: calc(100vh - 120px);
	}
	.foot {
		text-align: center;
		font-size: 0.78rem;
		padding: 14px 20px 24px;
	}
	@media (max-width: 720px) {
		.tag {
			display: none;
		}
		main {
			padding: 12px;
		}
	}
</style>
