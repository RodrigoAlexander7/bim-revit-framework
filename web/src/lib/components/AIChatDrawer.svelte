<script lang="ts">
	/** Panel lateral deslizable de consultas contextuales sobre el proyecto (Gemini o determinista). */
	import { api } from '$lib/api/client';
	import type { ChatAnswer, NormChunk } from '$lib/api/types';
	import Icon from '$lib/components/Icon.svelte';
	import { useProject } from '$lib/stores/project.svelte';
	import { errorText } from '$lib/stores/toast.svelte';

	interface Props {
		open: boolean;
		onclose: () => void;
	}
	let { open, onclose }: Props = $props();
	const store = useProject();

	interface Msg {
		id: number;
		role: 'user' | 'assistant';
		text: string;
		source?: 'ai' | 'deterministic';
		model?: string | null;
		verified?: boolean;
		note?: string | null;
		citations?: NormChunk[];
	}

	let messages = $state<Msg[]>([]);
	let input = $state('');
	let loading = $state(false);
	let seq = 0;

	const suggestions = $derived.by(() => {
		if (!store.hasModel) {
			return [
				'¿Qué archivos faltan cargar en este proyecto?',
				'¿Cuántas líneas tiene mi Excel preliminar?',
				'¿Qué APUs están cargados en el catálogo?'
			];
		}
		const base = [
			'¿Cuáles son las alertas más críticas y su impacto?',
			'Resume las partidas más costosas del presupuesto'
		];
		if (store.versions.length >= 2) base.push('¿Por qué varió el presupuesto entre versiones?');
		else if (store.pendingReviewCount > 0) base.push('¿Qué líneas del Excel preliminar requieren revisión?');
		else base.push('¿Qué archivos están cargados en el proyecto?');
		return base;
	});

	async function send(text?: string) {
		const q = (text ?? input).trim();
		if (!q || loading) return;
		input = '';
		messages = [...messages, { id: ++seq, role: 'user', text: q }];
		loading = true;
		try {
			const res: ChatAnswer = await api.chat(store.id, q, store.version);
			messages = [
				...messages,
				{
					id: ++seq,
					role: 'assistant',
					text: res.answer,
					source: res.source,
					model: res.model,
					verified: res.verified,
					note: res.note,
					citations: res.norm_citations ?? []
				}
			];
		} catch (e) {
			messages = [
				...messages,
				{
					id: ++seq,
					role: 'assistant',
					text: `No pude consultar el proyecto: ${errorText(e)}`,
					source: 'deterministic',
					verified: false
				}
			];
		} finally {
			loading = false;
		}
	}

	function onKeydown(e: KeyboardEvent) {
		if (open && e.key === 'Escape') onclose();
	}
</script>

<svelte:window onkeydown={onKeydown} />

{#if open}
	<div class="backdrop" role="presentation" onclick={onclose}></div>
	<div class="drawer" role="dialog" aria-modal="true" aria-label="Asistente IA del proyecto">
		<header class="dhead">
			<div class="dtitle">
				<span class="ai-ico"><Icon name="sparkles" size={16} /></span>
				<div>
					<h3>Asistente KipuBIM</h3>
					<span class="sub">
						{#if store.aiEnabled}
							Gemini activo · {store.aiModel}
						{:else}
							Modo determinista local
						{/if}
					</span>
				</div>
			</div>
			<button class="icon-btn" onclick={onclose} aria-label="Cerrar asistente">
				<Icon name="x" size={18} />
			</button>
		</header>

		{#if !store.aiEnabled}
			<div class="ai-hint">
				<Icon name="info" size={15} />
				<span>
					Responde con datos reales del motor. Para respuestas con lenguaje natural de Gemini, agrega
					<code class="mono">GEMINI_API_KEY</code> en <code class="mono">backend/.env</code>.
				</span>
			</div>
		{/if}

		<div class="body">
			{#if messages.length === 0}
				<div class="welcome">
					<p class="muted">
						Pregunta sobre el presupuesto, alertas de auditoría, diferencias entre versiones o archivos cargados en
						<b>{store.summary?.name ?? store.id}</b>.
					</p>
					<div class="prompts">
						<span class="plabel">Consultas rápidas</span>
						{#each suggestions as s}
							<button class="prompt-btn" onclick={() => send(s)}>
								<span>{s}</span>
								<Icon name="chevron-right" size={14} />
							</button>
						{/each}
					</div>
				</div>
			{:else}
				<div class="thread">
					{#each messages as m (m.id)}
						<div class="msg {m.role}">
							<div class="bubble">{m.text}</div>
							{#if m.role === 'assistant'}
								<div class="meta">
									{#if m.source === 'ai'}
										<span class="chip ai">
											<Icon name="sparkles" size={11} />
											Gemini{m.verified ? ' · verificado' : ''}
										</span>
									{:else}
										<span class="chip">Motor local</span>
									{/if}
									{#if m.note}<span class="faint note">{m.note}</span>{/if}
								</div>
								{#if m.citations?.length}
									<div class="cites">
										{#each m.citations as c}
											<details class="cite">
												<summary>
													<Icon name="book-open" size={11} />
													<b>{c.section}</b> · Pág. {c.page} — {c.title}
												</summary>
												<p>{c.excerpt}</p>
											</details>
										{/each}
									</div>
								{/if}
							{/if}
						</div>
					{/each}
					{#if loading}
						<div class="msg assistant">
							<div class="bubble thinking">Analizando datos del proyecto…</div>
						</div>
					{/if}
				</div>
			{/if}
		</div>

		{#if messages.length > 0}
			<div class="quick-bar">
				{#each suggestions.slice(0, 2) as s}
					<button class="quick-chip" onclick={() => send(s)} disabled={loading}>{s}</button>
				{/each}
			</div>
		{/if}

		<form
			class="composer"
			onsubmit={(e) => {
				e.preventDefault();
				send();
			}}
		>
			<input
				type="text"
				bind:value={input}
				placeholder="Escribe tu consulta sobre este proyecto…"
				maxlength="500"
				disabled={loading}
			/>
			<button class="btn primary" type="submit" disabled={!input.trim() || loading}>Enviar</button>
		</form>
	</div>
{/if}

<style>
	.backdrop {
		position: fixed;
		inset: 0;
		background: rgb(15 23 42 / 35%);
		z-index: 50;
		backdrop-filter: blur(1px);
	}
	.drawer {
		position: fixed;
		top: 0;
		right: 0;
		bottom: 0;
		width: min(420px, 100vw);
		background: var(--surface);
		border-left: 1px solid var(--border);
		box-shadow: var(--shadow-lg);
		z-index: 55;
		display: flex;
		flex-direction: column;
	}
	.dhead {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 14px 16px;
		border-bottom: 1px solid var(--border);
		background: var(--surface-2);
	}
	.dtitle {
		display: flex;
		align-items: center;
		gap: 10px;
	}
	.ai-ico {
		width: 32px;
		height: 32px;
		border-radius: 8px;
		display: grid;
		place-items: center;
		background: var(--ai-soft);
		color: var(--ai);
		border: 1px solid var(--ai-border);
	}
	.sub {
		display: block;
		font-size: 0.76rem;
		color: var(--text-3);
	}
	.icon-btn {
		width: 32px;
		height: 32px;
		border-radius: var(--radius-sm);
		border: 1px solid transparent;
		background: transparent;
		color: var(--text-2);
		display: grid;
		place-items: center;
		cursor: pointer;
	}
	.icon-btn:hover {
		background: var(--surface-3);
		color: var(--text);
	}
	.ai-hint {
		display: flex;
		gap: 8px;
		align-items: flex-start;
		padding: 10px 14px;
		background: var(--low-soft);
		border-bottom: 1px solid var(--low-border);
		color: #1e40af;
		font-size: 0.78rem;
		line-height: 1.4;
	}
	.body {
		flex: 1;
		overflow-y: auto;
		padding: 16px;
	}
	.welcome p {
		margin: 0 0 16px;
		font-size: 0.88rem;
	}
	.prompts {
		display: grid;
		gap: 8px;
	}
	.plabel {
		font-size: 0.74rem;
		font-weight: 650;
		text-transform: uppercase;
		letter-spacing: 0.04em;
		color: var(--text-3);
	}
	.prompt-btn {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		text-align: left;
		padding: 10px 12px;
		border-radius: var(--radius-sm);
		border: 1px solid var(--border);
		background: var(--surface-2);
		color: var(--text);
		font: inherit;
		font-size: 0.84rem;
		cursor: pointer;
		transition: border-color 0.15s, background 0.15s;
	}
	.prompt-btn:hover {
		border-color: var(--accent);
		background: var(--accent-soft);
	}
	.thread {
		display: grid;
		gap: 14px;
	}
	.msg {
		display: grid;
		gap: 5px;
	}
	.msg.user {
		justify-items: end;
	}
	.bubble {
		padding: 10px 13px;
		border-radius: 10px;
		font-size: 0.88rem;
		line-height: 1.5;
		white-space: pre-wrap;
		max-width: 92%;
	}
	.msg.user .bubble {
		background: var(--brand);
		color: #fff;
		border-bottom-right-radius: 3px;
	}
	.msg.assistant .bubble {
		background: var(--surface-2);
		border: 1px solid var(--border);
		color: var(--text);
		border-bottom-left-radius: 3px;
	}
	.thinking {
		color: var(--text-3);
		font-style: italic;
	}
	.meta {
		display: flex;
		align-items: center;
		gap: 6px;
		flex-wrap: wrap;
	}
	.note {
		font-size: 0.72rem;
	}
	.cites {
		display: grid;
		gap: 4px;
		margin-top: 2px;
	}
	.cite {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: 6px;
		padding: 5px 8px;
		font-size: 0.75rem;
	}
	.cite summary {
		display: flex;
		align-items: center;
		gap: 5px;
		cursor: pointer;
		color: var(--brand-2);
	}
	.cite p {
		margin: 5px 0 0;
		color: var(--text-2);
		line-height: 1.45;
	}
	.quick-bar {
		display: flex;
		gap: 6px;
		padding: 8px 14px 0;
		overflow-x: auto;
	}
	.quick-chip {
		font: inherit;
		font-size: 0.74rem;
		padding: 4px 10px;
		border-radius: 999px;
		border: 1px solid var(--border);
		background: var(--surface-2);
		color: var(--text-2);
		white-space: nowrap;
		cursor: pointer;
	}
	.quick-chip:hover:not(:disabled) {
		border-color: var(--accent);
		color: var(--text);
	}
	.composer {
		display: flex;
		gap: 8px;
		padding: 12px 14px;
		border-top: 1px solid var(--border);
		background: var(--surface);
	}
	.composer input {
		flex: 1;
	}
</style>
