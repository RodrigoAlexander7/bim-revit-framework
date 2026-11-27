<script lang="ts">
	/** Lista de errores (❌) y avisos (⚠️) de los validadores, tal cual los redacta el backend. */
	interface Props {
		title?: string;
		subtitle?: string | null;
		errors: string[];
		warnings: string[];
		okText?: string;
	}
	let { title, subtitle, errors, warnings, okText = 'Sin errores.' }: Props = $props();
</script>

<div class="msgs">
	{#if title}
		<div class="row"><strong>{title}</strong>{#if subtitle}<span class="faint">{subtitle}</span>{/if}</div>
	{/if}
	{#each errors as e}<p class="err">❌ {e}</p>{/each}
	{#each warnings as w}<p class="warn">⚠️ {w}</p>{/each}
	{#if !errors.length}<p class="ok">✅ {okText}</p>{/if}
</div>

<style>
	.msgs {
		display: grid;
		gap: 4px;
		padding: 10px 12px;
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
		background: var(--surface-2);
	}
	p {
		margin: 0;
		font-size: 0.88rem;
	}
	.err {
		color: var(--high);
	}
	.warn {
		color: #8a4b00;
	}
	.ok {
		color: var(--ok);
	}
</style>
