<script lang="ts">
	import type { Alert } from '../api/types';
	import { soles } from '../format';
	import { ALERT_LABEL, SEVERITY_LABEL } from '../labels';
	import Confidence from './Confidence.svelte';

	interface Props {
		alert: Alert;
		active?: boolean;
		onfocus?: (a: Alert) => void;
	}
	let { alert, active = false, onfocus }: Props = $props();
	const ids = $derived([...new Set([...(alert.element_ids ?? []), ...(alert.element_id ? [alert.element_id] : [])])]);
</script>

<article class="alert {alert.severity}" class:active>
	<header class="row">
		<span class="chip {alert.severity}">{SEVERITY_LABEL[alert.severity]}</span>
		<strong>{ALERT_LABEL[alert.type]}</strong>
		<span class="faint mono">{alert.id}</span>
		<span class="spacer"></span>
		{#if alert.estimated_impact_pen}
			<span class="impact num" title="Impacto estimado por el motor determinista">{soles(alert.estimated_impact_pen)}</span>
		{/if}
	</header>
	<p class="msg">{alert.message}</p>
	<footer class="row">
		{#if alert.part_code}<span class="chip mono">{alert.part_code}</span>{/if}
		{#if alert.norm_reference}<span class="faint norm">📖 {alert.norm_reference}</span>{/if}
		{#if alert.ai_confidence !== null && alert.ai_confidence !== undefined}
			<Confidence value={alert.ai_confidence} review={alert.requires_engineer_review} />
		{:else if alert.requires_engineer_review}
			<span class="chip medium">Revisión del ingeniero</span>
		{/if}
		<span class="spacer"></span>
		{#if ids.length && onfocus}
			<button class="btn small" onclick={() => onfocus(alert)} title="Enfocar en el visor y resaltar en Revit/AutoCAD">
				◎ Ver {ids.length > 1 ? `${ids.length} elementos` : `#${ids[0]}`}
			</button>
		{/if}
	</footer>
</article>

<style>
	.alert {
		border: 1px solid var(--border);
		border-left: 4px solid var(--low);
		border-radius: var(--radius-sm);
		padding: 10px 12px;
		background: var(--surface);
		display: grid;
		gap: 6px;
	}
	.alert.high {
		border-left-color: var(--high);
	}
	.alert.medium {
		border-left-color: var(--medium);
	}
	.alert.active {
		box-shadow: 0 0 0 2px var(--high-soft);
		border-color: var(--high);
	}
	.msg {
		margin: 0;
		color: var(--text);
		overflow-wrap: anywhere;
	}
	.impact {
		font-weight: 650;
	}
	.norm {
		font-size: 0.8rem;
	}
</style>
