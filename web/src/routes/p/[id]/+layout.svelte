<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onDestroy, onMount } from 'svelte';
	import AIChatDrawer from '$lib/components/AIChatDrawer.svelte';
	import Icon, { type IconName } from '$lib/components/Icon.svelte';
	import { ProjectStore, setProject, type ViewRole } from '$lib/stores/project.svelte';
	import { toast } from '$lib/stores/toast.svelte';

	let { children } = $props();
	const store = setProject(new ProjectStore(page.params.id!));

	let chatOpen = $state(false);
	let mobileMenu = $state(false);

	const ROLES: { id: ViewRole; label: string; hint: string }[] = [
		{ id: 'todos', label: 'Todos', hint: 'Vista completa del proyecto' },
		{ id: 'tecnico', label: 'Técnico', hint: 'Arquitectura e Ingeniería (BIM/CAD + Auditoría)' },
		{ id: 'costos', label: 'Costos', hint: 'Presupuesto 5D, Expediente, Fases y S10' },
		{ id: 'gerencia', label: 'Gerencia', hint: 'Resumen, Flujo de Caja, Riesgos y Escenarios' }
	];

	interface NavItem {
		href: string;
		label: string;
		icon: IconName;
		roles: ViewRole[];
		needsModel?: boolean;
		badge?: () => { text: string; tone?: 'ok' | 'warn' | 'high' | 'neutral' } | null;
	}

	const sections: { title: string; items: NavItem[] }[] = [
		{
			title: 'Entrada y Visor',
			items: [
				{
					href: '/datos',
					label: 'Centro de datos',
					icon: 'database',
					roles: ['todos', 'tecnico', 'costos'],
					badge: () => ({
						text: `${store.readinessCount}/4`,
						tone: store.readinessCount === 4 ? 'ok' : store.hasModel ? 'neutral' : 'warn'
					})
				},
				{
					href: '/modelo',
					label: 'Modelo 3D / 2D',
					icon: 'box',
					roles: ['todos', 'tecnico'],
					badge: () => {
						const n = (store.model?.elements.length ?? 0) + (store.cad?.elements.length ?? 0);
						return n > 0 ? { text: String(n), tone: 'neutral' } : null;
					}
				}
			]
		},
		{
			title: 'Auditoría y Presupuesto',
			items: [
				{
					href: '',
					label: 'Resumen ejecutivo',
					icon: 'layout-dashboard',
					roles: ['todos', 'gerencia', 'costos', 'tecnico'],
					needsModel: true
				},
				{
					href: '/auditoria',
					label: 'Auditoría y alertas',
					icon: 'shield',
					roles: ['todos', 'tecnico', 'costos'],
					badge: () => {
						const n = store.alertCount || store.pendingReviewCount;
						if (!n) return null;
						return { text: String(n), tone: store.alertCount > 0 ? 'high' : 'warn' };
					}
				},
				{
					href: '/presupuesto',
					label: 'Presupuesto 5D',
					icon: 'calculator',
					roles: ['todos', 'costos', 'gerencia'],
					needsModel: true
				},
				{
					href: '/fases',
					label: 'Fases y Cronograma',
					icon: 'calendar',
					roles: ['todos', 'costos', 'gerencia', 'tecnico'],
					needsModel: true
				}
			]
		},
		{
			title: 'Control, Riesgos y Norma',
			items: [
				{
					href: '/cambios',
					label: 'Cambios v1 → v2',
					icon: 'diff',
					roles: ['todos', 'tecnico', 'costos', 'gerencia'],
					needsModel: true,
					badge: () => (store.versions.length >= 2 ? { text: `${store.versions.length}v`, tone: 'ok' } : null)
				},
				{
					href: '/escenarios',
					label: 'Escenarios What-If',
					icon: 'sliders',
					roles: ['todos', 'costos', 'gerencia'],
					needsModel: true
				},
				{
					href: '/riesgos',
					label: 'Riesgos y Norma',
					icon: 'trending-up',
					roles: ['todos', 'gerencia', 'costos', 'tecnico']
				},
				{
					href: '/contraste',
					label: 'Contraste S10',
					icon: 'scale',
					roles: ['todos', 'costos']
				}
			]
		}
	];

	const base = $derived(`/p/${store.id}`);
	const current = $derived(page.url.pathname.replace(base, '').replace(/\/$/, ''));
	const visibleSections = $derived(
		sections
			.map((s) => ({
				...s,
				items: s.items.filter((i) => i.roles.includes(store.role) || current === i.href)
			}))
			.filter((s) => s.items.length > 0)
	);
	const activeTitle = $derived(
		sections.flatMap((s) => s.items).find((i) => i.href === current)?.label ?? 'Proyecto'
	);
	const roleInfo = $derived(ROLES.find((r) => r.id === store.role) ?? ROLES[0]);

	onMount(() => {
		store.load();
		store.startLive();
	});
	onDestroy(() => store.stop());

	$effect(() => {
		if (page.params.id && page.params.id !== store.id) location.reload();
	});

	function selectRole(next: ViewRole) {
		store.setRole(next);
		if (next === 'gerencia' && current !== '') {
			goto(base);
		}
	}

	function copyId() {
		navigator.clipboard?.writeText(store.id).then(() => toast('Identificador de proyecto copiado.', 'ok'));
	}
</script>

<svelte:head><title>{activeTitle} · {store.summary?.name ?? store.id} · KipuBIM 5D</title></svelte:head>

<div class="shell">
	<aside class="sidebar" class:open={mobileMenu} aria-label="Menú del proyecto">
		<div class="side-top">
			<a href="/" class="back-link">
				<Icon name="arrow-left" size={14} />
				<span>Todos los proyectos</span>
			</a>
			<div class="proj-card">
				<div class="proj-name" title={store.summary?.name ?? store.id}>{store.summary?.name ?? store.id}</div>
				<button class="id-copy mono" onclick={copyId} title="Copiar identificador para Revit/AutoCAD">
					<span>{store.id}</span>
					<Icon name="copy" size={12} />
				</button>
			</div>

			<!-- Selector de Vista por Rol -->
			<div class="role-box">
				<div class="role-head">
					<Icon name="users" size={12} />
					<span>Vista por perfil</span>
				</div>
				<div class="role-pills" role="group" aria-label="Vista por perfil">
					{#each ROLES as r}
						<button
							type="button"
							class="rpill"
							class:on={store.role === r.id}
							title={r.hint}
							onclick={() => selectRole(r.id)}
						>
							{r.label}
						</button>
					{/each}
				</div>
			</div>
		</div>

		<nav class="side-nav">
			{#each visibleSections as sec}
				<div class="nav-group">
					<span class="group-title">{sec.title}</span>
					{#each sec.items as item}
						{@const isActive = current === item.href}
						{@const b = item.badge?.()}
						<a
							href="{base}{item.href}"
							class="side-item"
							class:active={isActive}
							class:dim={item.needsModel && !store.hasModel}
							aria-current={isActive ? 'page' : undefined}
							onclick={() => (mobileMenu = false)}
						>
							<Icon name={item.icon} size={16} />
							<span class="label">{item.label}</span>
							{#if b}
								<span class="sbadge {b.tone ?? 'neutral'}">{b.text}</span>
							{:else if item.needsModel && !store.hasModel}
								<span class="lock" title="Requiere modelo 3D"><Icon name="lock" size={12} /></span>
							{/if}
						</a>
					{/each}
				</div>
			{/each}
		</nav>

		<div class="side-foot">
			<div class="readiness">
				<div class="rhead">
					<span>Estado de insumos</span>
					<b>{store.readinessCount}/4</b>
				</div>
				<div class="rbar"><div style="width: {(store.readinessCount / 4) * 100}%"></div></div>
				<a class="rlist" href="{base}/datos" onclick={() => (mobileMenu = false)}>
					<span class:ok={store.hasModel}>
						<Icon name={store.hasModel ? 'check-circle' : 'alert'} size={12} />
						Modelo 3D {store.hasModel ? `(${store.version})` : '(requerido)'}
					</span>
					<span class:ok={store.hasCad}>
						<Icon name={store.hasCad ? 'check-circle' : 'layers'} size={12} />
						DXF 2D {store.hasCad ? `(${store.summary?.cad_levels.length} niv.)` : 'pendiente'}
					</span>
					<span class:ok={store.hasPreliminary}>
						<Icon name={store.hasPreliminary ? 'check-circle' : 'file-spreadsheet'} size={12} />
						Preliminar {store.hasPreliminary ? `(${store.inputs?.preliminary.rows ?? '✓'})` : 'pendiente'}
					</span>
					<span class:ok={store.hasControl}>
						<Icon name={store.hasControl ? 'check-circle' : 'scale'} size={12} />
						Control S10 {store.hasControl ? `(${store.inputs?.control.rows ?? '✓'})` : 'pendiente'}
					</span>
				</a>
			</div>

			<div class="connectors">
				<span class="cpill" class:on={store.live === 'open'}><i></i>WS</span>
				<span class="cpill" class:on={store.revitOnline}><i></i>Revit</span>
				<span class="cpill" class:on={store.autocadOnline}><i></i>AutoCAD</span>
			</div>
		</div>
	</aside>

	{#if mobileMenu}
		<div class="m-backdrop" role="presentation" onclick={() => (mobileMenu = false)}></div>
	{/if}

	<div class="content-col">
		<div class="subbar">
			<div class="sub-left">
				<button class="menu-btn" onclick={() => (mobileMenu = !mobileMenu)} aria-label="Abrir menú">
					<Icon name="menu" size={18} />
				</button>
				<h1>{activeTitle}</h1>
				{#if store.role !== 'todos'}
					<span class="chip low" title={roleInfo.hint}>
						<Icon name="users" size={11} />
						Perfil: {roleInfo.label}
					</span>
				{/if}
				{#if !store.hasModel && current !== '/datos'}
					<a class="chip medium cta-chip" href="{base}/datos">
						<Icon name="upload" size={12} />
						Falta modelo 3D · Cargar ahora
					</a>
				{/if}
			</div>

			<div class="sub-right">
				{#if store.versions.length}
					<label class="ver-select">
						<span>Versión</span>
						<select value={store.version} onchange={(e) => store.setVersion(e.currentTarget.value)}>
							{#each store.versions as v}<option value={v}>{v}</option>{/each}
						</select>
					</label>
				{/if}
				{#if current !== '/datos'}
					<a class="btn small" href="{base}/datos">
						<Icon name="database" size={14} />
						Datos
					</a>
				{/if}
				<button class="btn small ai-btn" onclick={() => (chatOpen = true)}>
					<Icon name="sparkles" size={14} />
					Asistente IA + Norma
				</button>
			</div>
		</div>

		<div class="page-wrap">
			{#if store.error}
				<div class="card card-pad err-box">
					<Icon name="alert" size={18} />
					<span>{store.error}</span>
					<a class="btn small" href="/">Volver a proyectos</a>
				</div>
			{:else}
				{@render children()}
			{/if}
		</div>
	</div>
</div>

<AIChatDrawer open={chatOpen} onclose={() => (chatOpen = false)} />

<style>
	.shell {
		display: grid;
		grid-template-columns: 262px minmax(0, 1fr);
		min-height: calc(100vh - 52px);
	}

	.sidebar {
		background: #0d2430;
		color: #cbd5e1;
		border-right: 1px solid #163747;
		display: flex;
		flex-direction: column;
		position: sticky;
		top: 52px;
		height: calc(100vh - 52px);
		overflow-y: auto;
	}
	.side-top {
		padding: 14px 14px 12px;
		border-bottom: 1px solid rgb(255 255 255 / 8%);
		display: grid;
		gap: 10px;
	}
	.back-link {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-size: 0.78rem;
		color: #94a3b8;
		text-decoration: none;
	}
	.back-link:hover {
		color: #fff;
		text-decoration: none;
	}
	.proj-card {
		background: rgb(255 255 255 / 5%);
		border: 1px solid rgb(255 255 255 / 9%);
		border-radius: 8px;
		padding: 10px 11px;
		display: grid;
		gap: 5px;
	}
	.proj-name {
		color: #fff;
		font-weight: 650;
		font-size: 0.92rem;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.id-copy {
		display: inline-flex;
		align-items: center;
		justify-content: space-between;
		gap: 6px;
		padding: 3px 7px;
		border-radius: 5px;
		border: 1px solid rgb(255 255 255 / 10%);
		background: rgb(0 0 0 / 22%);
		color: #99f6e4;
		cursor: pointer;
		font-size: 0.74rem;
		text-align: left;
		transition: background 0.15s;
	}
	.id-copy:hover {
		background: rgb(0 0 0 / 38%);
	}
	.id-copy span {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.role-box {
		display: grid;
		gap: 5px;
	}
	.role-head {
		display: flex;
		align-items: center;
		gap: 5px;
		font-size: 0.68rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: #7e95a6;
	}
	.role-pills {
		display: grid;
		grid-template-columns: repeat(4, 1fr);
		gap: 3px;
		background: rgb(0 0 0 / 24%);
		padding: 3px;
		border-radius: 7px;
	}
	.rpill {
		font: inherit;
		font-size: 0.7rem;
		font-weight: 600;
		padding: 4px 2px;
		border-radius: 5px;
		border: 0;
		background: transparent;
		color: #94a3b8;
		cursor: pointer;
		transition: background 0.15s, color 0.15s;
	}
	.rpill:hover {
		color: #fff;
	}
	.rpill.on {
		background: #0d9488;
		color: #fff;
	}

	.side-nav {
		padding: 12px 10px;
		display: grid;
		gap: 14px;
		flex: 1;
		align-content: start;
	}
	.nav-group {
		display: grid;
		gap: 3px;
	}
	.group-title {
		font-size: 0.68rem;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		color: #64748b;
		padding: 0 10px 4px;
	}
	.side-item {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 8px 10px;
		border-radius: 7px;
		color: #cbd5e1;
		font-size: 0.84rem;
		font-weight: 500;
		text-decoration: none;
		transition: background 0.15s, color 0.15s;
	}
	.side-item:hover {
		background: rgb(255 255 255 / 7%);
		color: #fff;
		text-decoration: none;
	}
	.side-item.active {
		background: rgb(13 148 136 / 24%);
		color: #fff;
		font-weight: 600;
		box-shadow: inset 3px 0 0 #2dd4bf;
	}
	.side-item.dim {
		color: #7e95a6;
	}
	.side-item .label {
		flex: 1;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.lock {
		color: #64748b;
		display: inline-flex;
	}
	.sbadge {
		font-size: 0.7rem;
		font-weight: 650;
		padding: 1px 7px;
		border-radius: 999px;
		font-variant-numeric: tabular-nums;
	}
	.sbadge.neutral {
		background: rgb(255 255 255 / 11%);
		color: #e2e8f0;
	}
	.sbadge.ok {
		background: rgb(22 163 74 / 25%);
		color: #86efac;
	}
	.sbadge.warn {
		background: rgb(217 119 6 / 28%);
		color: #fde68a;
	}
	.sbadge.high {
		background: rgb(220 38 38 / 32%);
		color: #fca5a5;
	}

	.side-foot {
		padding: 12px 14px 14px;
		border-top: 1px solid rgb(255 255 255 / 8%);
		display: grid;
		gap: 10px;
		background: rgb(0 0 0 / 16%);
	}
	.readiness {
		display: grid;
		gap: 6px;
	}
	.rhead {
		display: flex;
		justify-content: space-between;
		font-size: 0.74rem;
		color: #94a3b8;
	}
	.rhead b {
		color: #fff;
	}
	.rbar {
		height: 5px;
		border-radius: 999px;
		background: rgb(255 255 255 / 10%);
		overflow: hidden;
	}
	.rbar div {
		height: 100%;
		background: linear-gradient(90deg, #14b8a6, #2dd4bf);
		transition: width 0.25s ease;
	}
	.rlist {
		display: grid;
		gap: 4px;
		margin-top: 2px;
		text-decoration: none;
	}
	.rlist:hover {
		text-decoration: none;
	}
	.rlist span {
		display: flex;
		align-items: center;
		gap: 6px;
		font-size: 0.74rem;
		color: #94a3b8;
	}
	.rlist span.ok {
		color: #86efac;
	}
	.connectors {
		display: flex;
		gap: 6px;
		flex-wrap: wrap;
	}
	.cpill {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		font-size: 0.7rem;
		font-weight: 600;
		padding: 2px 8px;
		border-radius: 999px;
		background: rgb(255 255 255 / 6%);
		color: #64748b;
	}
	.cpill i {
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: #475569;
	}
	.cpill.on {
		color: #86efac;
		background: rgb(22 163 74 / 16%);
	}
	.cpill.on i {
		background: #22c55e;
		box-shadow: 0 0 0 2px rgb(34 197 94 / 25%);
	}

	.content-col {
		display: flex;
		flex-direction: column;
		min-width: 0;
	}
	.subbar {
		position: sticky;
		top: 52px;
		z-index: 20;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		flex-wrap: wrap;
		padding: 10px 24px;
		background: var(--surface);
		border-bottom: 1px solid var(--border);
	}
	.sub-left,
	.sub-right {
		display: flex;
		align-items: center;
		gap: 10px;
		flex-wrap: wrap;
	}
	.subbar h1 {
		font-size: 1.15rem;
	}
	.cta-chip {
		text-decoration: none;
		cursor: pointer;
	}
	.cta-chip:hover {
		text-decoration: none;
		filter: brightness(0.96);
	}
	.ver-select {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		font-size: 0.8rem;
	}
	.ver-select select {
		height: 28px;
		font-size: 0.82rem;
		padding: 0 8px;
	}
	.ai-btn {
		background: var(--ai-soft);
		border-color: var(--ai-border);
		color: var(--ai);
	}
	.ai-btn:hover {
		background: #ede9fe;
		border-color: var(--ai);
	}
	.menu-btn {
		display: none;
		width: 34px;
		height: 34px;
		border-radius: var(--radius-sm);
		border: 1px solid var(--border-strong);
		background: var(--surface);
		color: var(--text);
		place-items: center;
		cursor: pointer;
	}
	.page-wrap {
		padding: 20px 24px 32px;
		max-width: 1380px;
		width: 100%;
	}
	.err-box {
		display: flex;
		align-items: center;
		gap: 10px;
		color: var(--high);
	}
	.m-backdrop {
		display: none;
	}

	@media (max-width: 960px) {
		.shell {
			grid-template-columns: 1fr;
		}
		.menu-btn {
			display: grid;
		}
		.sidebar {
			position: fixed;
			top: 52px;
			left: 0;
			bottom: 0;
			width: 274px;
			z-index: 45;
			transform: translateX(-100%);
			transition: transform 0.2s ease;
		}
		.sidebar.open {
			transform: translateX(0);
		}
		.m-backdrop {
			display: block;
			position: fixed;
			inset: 52px 0 0 0;
			background: rgb(15 23 42 / 45%);
			z-index: 40;
		}
		.subbar {
			padding: 10px 14px;
		}
		.page-wrap {
			padding: 14px;
		}
	}
</style>
