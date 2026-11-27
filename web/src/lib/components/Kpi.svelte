<script lang="ts">
	interface Props {
		label: string;
		value: string;
		hint?: string;
		tone?: 'default' | 'up' | 'down' | 'high' | 'ok' | 'ai';
	}
	let { label, value, hint, tone = 'default' }: Props = $props();
</script>

<div class="kpi card {tone}">
	<span class="label">{label}</span>
	<strong class="value num">{value}</strong>
	{#if hint}<span class="hint">{hint}</span>{/if}
</div>

<style>
	.kpi {
		display: grid;
		gap: 2px;
		padding: 14px 16px;
		min-width: 0;
	}
	.label {
		font-size: 0.78rem;
		text-transform: uppercase;
		letter-spacing: 0.04em;
		color: var(--text-3);
		font-weight: 600;
	}
	.value {
		font-size: 1.5rem;
		text-align: left;
		font-weight: 680;
		letter-spacing: -0.02em;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.hint {
		font-size: 0.82rem;
		color: var(--text-2);
	}
	.up .value {
		color: var(--high);
	}
	.down .value,
	.ok .value {
		color: var(--ok);
	}
	.high .value {
		color: var(--high);
	}
	.ai .value {
		color: var(--ai);
	}
</style>
