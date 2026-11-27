<script lang="ts">
	/** Barra de confianza medida (similitud × margen), con umbral visible. */
	import { confidence } from '../format';

	interface Props {
		value: number | null | undefined;
		review?: boolean;
	}
	let { value, review = false }: Props = $props();
	const v = $derived(Math.max(0, Math.min(1, value ?? 0)));
</script>

<span class="conf" title="Confianza medida del clasificador (no autodeclarada por un LLM)">
	<span class="bar" aria-hidden="true"><span class="fill" class:review style:width="{v * 100}%"></span></span>
	<span class="num">{confidence(value)}</span>
	{#if review}<span class="chip medium">Revisión del ingeniero</span>{/if}
</span>

<style>
	.conf {
		display: inline-flex;
		align-items: center;
		gap: 8px;
	}
	.bar {
		width: 64px;
		height: 6px;
		border-radius: 999px;
		background: var(--border);
		overflow: hidden;
	}
	.fill {
		display: block;
		height: 100%;
		background: var(--ok);
	}
	.fill.review {
		background: var(--medium);
	}
	.num {
		font-size: 0.85rem;
		min-width: 3ch;
	}
</style>
