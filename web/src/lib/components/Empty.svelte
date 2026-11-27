<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		title: string;
		text?: string;
		children?: Snippet;
	}
	let { title, text, children }: Props = $props();
</script>

<div class="empty card">
	<div class="icon" aria-hidden="true">◇</div>
	<h3>{title}</h3>
	{#if text}<p class="muted">{text}</p>{/if}
	{#if children}<div class="row center">{@render children()}</div>{/if}
</div>

<style>
	.empty {
		text-align: center;
		padding: 36px 20px;
		display: grid;
		gap: 8px;
		justify-items: center;
	}
	.icon {
		font-size: 1.6rem;
		color: var(--accent);
	}
	p {
		margin: 0;
		max-width: 520px;
	}
	.center {
		justify-content: center;
	}
</style>
