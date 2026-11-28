<script lang="ts">
	/** Texto ejecutivo: deja claro si lo redactó la IA (cifras verificadas) o una plantilla. */
	import type { AIText } from '../api/types';
	import Icon from './Icon.svelte';

	interface Props {
		title: string;
		report: AIText | null;
		loading?: boolean;
		onrefresh?: () => void;
	}
	let { title, report, loading = false, onrefresh }: Props = $props();
</script>

<section class="card card-pad ai-box" aria-busy={loading}>
	<div class="row head">
		<span class="ai-dot"><Icon name="sparkles" size={14} /></span>
		<h3>{title}</h3>
		{#if report}
			{#if report.source === 'ai'}
				<span class="chip ai" title={report.note ?? ''}>Redactado por IA · cifras verificadas</span>
			{:else}
				<span class="chip" title={report.note ?? ''}>Plantilla determinista</span>
			{/if}
		{/if}
		<span class="spacer"></span>
		{#if onrefresh}
			<button class="btn small ghost" onclick={onrefresh} disabled={loading}>
				<Icon name="refresh" size={13} /> Actualizar
			</button>
		{/if}
	</div>
	{#if loading && !report}
		<div class="skeleton"></div>
		<div class="skeleton short"></div>
	{:else if report}
		<p class="text">{report.text}</p>
		{#if report.note}
			<p class="note faint">{report.note}{report.model ? ` (${report.model})` : ''}</p>
		{/if}
	{/if}
</section>

<style>
	.ai-box {
		border-left: 3px solid var(--ai);
	}
	.ai-dot {
		color: var(--ai);
		display: inline-flex;
	}
	.head {
		margin-bottom: 8px;
	}
	.text {
		margin: 0;
		font-size: 0.94rem;
		line-height: 1.62;
	}
	.note {
		margin: 8px 0 0;
		font-size: 0.78rem;
	}
	.skeleton {
		height: 12px;
		border-radius: 6px;
		background: linear-gradient(90deg, #e2e8f0, #f8fafc, #e2e8f0);
		background-size: 200% 100%;
		animation: pulse 1.2s infinite linear;
		margin: 8px 0;
	}
	.skeleton.short {
		width: 60%;
	}
	@keyframes pulse {
		to {
			background-position: -200% 0;
		}
	}
</style>
