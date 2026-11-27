<script lang="ts">
	/** Zona de carga: arrastrar y soltar o elegir archivo. */
	import type { Snippet } from 'svelte';

	interface Props {
		title: string;
		description: string;
		accept: string;
		busy?: boolean;
		onfile: (file: File) => void;
		children?: Snippet;
	}
	let { title, description, accept, busy = false, onfile, children }: Props = $props();
	let over = $state(false);
	let input: HTMLInputElement;

	function take(files: FileList | null | undefined) {
		const f = files?.[0];
		if (f) onfile(f);
		if (input) input.value = '';
	}
</script>

<section class="card card-pad pick" class:over aria-busy={busy}>
	<h3>{title}</h3>
	<p class="muted desc">{description}</p>
	{#if children}<div class="extra">{@render children()}</div>{/if}
	<div
		class="drop"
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
			<span class="spinner" aria-hidden="true"></span> Procesando…
		{:else}
			<strong>Elegir archivo</strong> <span class="faint">o arrastrarlo aquí · {accept}</span>
		{/if}
	</div>
	<input bind:this={input} type="file" {accept} hidden onchange={(e) => take(e.currentTarget.files)} />
</section>

<style>
	.pick {
		display: grid;
		gap: 10px;
		align-content: start;
	}
	.desc {
		margin: 0;
		font-size: 0.88rem;
	}
	.drop {
		border: 1.5px dashed var(--border-strong);
		border-radius: var(--radius-sm);
		padding: 16px;
		text-align: center;
		cursor: pointer;
		background: var(--surface-2);
	}
	.over .drop,
	.drop:hover {
		border-color: var(--accent);
		background: var(--accent-soft);
	}
	.extra {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
		gap: 10px;
	}
	.spinner {
		display: inline-block;
		width: 12px;
		height: 12px;
		border: 2px solid var(--border-strong);
		border-top-color: var(--accent);
		border-radius: 50%;
		animation: spin 0.8s linear infinite;
		vertical-align: -2px;
	}
	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}
</style>
