<script lang="ts">
	/** Zona de carga reutilizable: arrastrar y soltar o elegir archivo. */
	import type { Snippet } from 'svelte';
	import Icon from './Icon.svelte';

	interface Props {
		label?: string;
		accept: string;
		busy?: boolean;
		compact?: boolean;
		onfile: (file: File) => void;
		children?: Snippet;
	}
	let { label = 'Elegir archivo', accept, busy = false, compact = false, onfile, children }: Props = $props();
	let over = $state(false);
	let input: HTMLInputElement;

	function take(files: FileList | null | undefined) {
		const f = files?.[0];
		if (f) onfile(f);
		if (input) input.value = '';
	}
</script>

<div class="pick" class:over aria-busy={busy}>
	{#if children}<div class="extra">{@render children()}</div>{/if}
	<div
		class="drop"
		class:compact
		role="button"
		tabindex="0"
		ondragover={(e) => {
			e.preventDefault();
			over = true;
		}}
		ondragleave={() => (over = false)}
		ondrop={(e) => {
			e.preventDefault();
			over = false;
			take(e.dataTransfer?.files);
		}}
		onclick={() => input.click()}
		onkeydown={(e) => (e.key === 'Enter' || e.key === ' ') && input.click()}
	>
		{#if busy}
			<span class="spinner" aria-hidden="true"></span>
			<span>Procesando archivo…</span>
		{:else}
			<Icon name="upload" size={compact ? 14 : 16} />
			<span><strong>{label}</strong> <span class="faint">o arrastra aquí · {accept}</span></span>
		{/if}
	</div>
	<input bind:this={input} type="file" {accept} hidden onchange={(e) => take(e.currentTarget.files)} />
</div>

<style>
	.pick {
		display: grid;
		gap: 10px;
	}
	.drop {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 8px;
		border: 1.5px dashed var(--border-strong);
		border-radius: var(--radius-sm);
		padding: 14px 16px;
		text-align: center;
		cursor: pointer;
		background: var(--surface-2);
		color: var(--text-2);
		font-size: 0.85rem;
		transition:
			border-color 0.15s ease,
			background 0.15s ease,
			color 0.15s ease;
	}
	.drop.compact {
		padding: 9px 12px;
		font-size: 0.82rem;
	}
	.drop strong {
		color: var(--text);
	}
	.over .drop,
	.drop:hover {
		border-color: var(--accent);
		background: var(--accent-soft);
		color: var(--brand);
	}
	.extra {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
		gap: 10px;
	}
	.spinner {
		display: inline-block;
		width: 13px;
		height: 13px;
		border: 2px solid var(--border-strong);
		border-top-color: var(--accent);
		border-radius: 50%;
		animation: spin 0.75s linear infinite;
	}
	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}
</style>
