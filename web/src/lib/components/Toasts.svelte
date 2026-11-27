<script lang="ts">
	import { dismiss, toasts } from '../stores/toast.svelte';
</script>

<div class="toasts" role="status" aria-live="polite">
	{#each toasts as t (t.id)}
		<button class="toast {t.tone}" onclick={() => dismiss(t.id)}>
			<span class="dot" aria-hidden="true"></span>{t.text}
		</button>
	{/each}
</div>

<style>
	.toasts {
		position: fixed;
		right: 18px;
		bottom: 18px;
		display: grid;
		gap: 8px;
		z-index: 50;
		max-width: min(420px, calc(100vw - 36px));
	}
	.toast {
		display: flex;
		gap: 10px;
		align-items: center;
		text-align: left;
		padding: 10px 14px;
		border-radius: var(--radius);
		border: 1px solid var(--border);
		background: var(--surface);
		box-shadow: var(--shadow-lg);
		font: inherit;
		color: var(--text);
		cursor: pointer;
	}
	.dot {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: var(--low);
		flex: none;
	}
	.ok .dot {
		background: var(--ok);
	}
	.error .dot {
		background: var(--high);
	}
	.error {
		border-color: var(--high-soft);
	}
</style>
