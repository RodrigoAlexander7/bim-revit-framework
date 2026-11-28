<script lang="ts">
	import type { Snippet } from 'svelte';
	import Icon, { type IconName } from './Icon.svelte';

	interface Props {
		title: string;
		text?: string;
		icon?: IconName;
		children?: Snippet;
	}
	let { title, text, icon = 'layers', children }: Props = $props();
</script>

<div class="empty card">
	<div class="icon-wrap" aria-hidden="true">
		<Icon name={icon} size={22} />
	</div>
	<h3>{title}</h3>
	{#if text}<p class="muted">{text}</p>{/if}
	{#if children}<div class="row center">{@render children()}</div>{/if}
</div>

<style>
	.empty {
		text-align: center;
		padding: 40px 24px;
		display: grid;
		gap: 10px;
		justify-items: center;
	}
	.icon-wrap {
		width: 44px;
		height: 44px;
		border-radius: 12px;
		display: grid;
		place-items: center;
		background: var(--accent-soft);
		color: var(--accent);
		border: 1px solid var(--accent-border);
	}
	p {
		margin: 0;
		max-width: 520px;
		font-size: 0.9rem;
	}
	.center {
		justify-content: center;
		margin-top: 6px;
	}
</style>
