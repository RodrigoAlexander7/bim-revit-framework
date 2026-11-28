<script lang="ts">
	/** Modal buscable para inspeccionar el contenido real de cualquier insumo cargado. */
	import type { APU, Element, PreliminaryLine } from '$lib/api/types';
	import Confidence from '$lib/components/Confidence.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import { qty, soles } from '$lib/format';
	import { categoryLabel, STATUS_LABEL } from '$lib/labels';

	export type PreviewPayload =
		| { kind: 'elements'; title: string; subtitle: string; downloadUrl?: string; items: Element[] }
		| { kind: 'lines'; title: string; subtitle: string; downloadUrl?: string; items: PreliminaryLine[] }
		| { kind: 'catalog'; title: string; subtitle: string; downloadUrl?: string; items: APU[] };

	interface Props {
		data: PreviewPayload | null;
		loading?: boolean;
		onclose: () => void;
	}
	let { data, loading = false, onclose }: Props = $props();
	let q = $state('');

	$effect(() => {
		if (data) q = '';
	});

	const term = $derived(q.trim().toLowerCase());

	const filteredElements = $derived(
		data?.kind === 'elements'
			? data.items.filter(
					(e) =>
						!term ||
						`${e.element_id} ${e.category} ${e.family_name} ${e.type_name} ${e.level ?? ''} ${e.material ?? ''}`
							.toLowerCase()
							.includes(term)
				)
			: []
	);

	const filteredLines = $derived(
		data?.kind === 'lines'
			? data.items.filter(
					(l) =>
						!term ||
						`${l.row} ${l.description_raw} ${l.classification.code ?? ''} ${l.classification.name ?? ''}`
							.toLowerCase()
							.includes(term)
				)
			: []
	);

	const filteredApus = $derived(
		data?.kind === 'catalog'
			? data.items.filter(
					(a) =>
						!term ||
						`${a.code} ${a.name} ${a.unit} ${a.source} ${a.norm_reference ?? ''}`.toLowerCase().includes(term)
				)
			: []
	);

	function onKeydown(e: KeyboardEvent) {
		if ((data || loading) && e.key === 'Escape') onclose();
	}
</script>

<svelte:window onkeydown={onKeydown} />

{#if data || loading}
	<div class="backdrop" role="presentation" onclick={onclose}></div>
	<div class="modal card" role="dialog" aria-modal="true" aria-label={data?.title ?? 'Vista previa'}>
		<header class="mhead">
			<div>
				<h2>{data?.title ?? 'Cargando vista previa…'}</h2>
				{#if data?.subtitle}<span class="faint sub">{data.subtitle}</span>{/if}
			</div>
			<div class="row">
				{#if data?.downloadUrl}
					<a class="btn small" href={data.downloadUrl} download>
						<Icon name="download" size={14} /> Descargar
					</a>
				{/if}
				<button class="btn small ghost" onclick={onclose} aria-label="Cerrar">
					<Icon name="x" size={16} />
				</button>
			</div>
		</header>

		{#if loading}
			<div class="mbody loading">Cargando registros del servidor…</div>
		{:else if data}
			<div class="mtools row">
				<input type="search" bind:value={q} placeholder="Filtrar registros…" class="search" />
				<span class="spacer"></span>
				<span class="faint count">
					{#if data.kind === 'elements'}
						{filteredElements.length} de {data.items.length} elementos
					{:else if data.kind === 'lines'}
						{filteredLines.length} de {data.items.length} filas
					{:else}
						{filteredApus.length} de {data.items.length} APUs
					{/if}
				</span>
			</div>

			<div class="mbody scroll-x">
				{#if data.kind === 'elements'}
					<table>
						<thead>
							<tr>
								<th>ElementId</th>
								<th>Categoría</th>
								<th>Familia / Tipo</th>
								<th>Nivel</th>
								<th>Material</th>
								<th class="num">Área / Vol.</th>
							</tr>
						</thead>
						<tbody>
							{#each filteredElements as e}
								<tr>
									<td class="mono">#{e.element_id}</td>
									<td>{categoryLabel(e.category)}</td>
									<td>
										<div>{e.family_name}</div>
										{#if e.type_name}<div class="faint small">{e.type_name}</div>{/if}
									</td>
									<td>{e.level ?? '—'}</td>
									<td>{e.material ?? '—'}</td>
									<td class="num">
										{#if e.geometry.volume_m3}
											{e.geometry.volume_m3.toFixed(2)} m³
										{:else if e.geometry.area_m2}
											{e.geometry.area_m2.toFixed(2)} m²
										{:else if e.geometry.length_m}
											{e.geometry.length_m.toFixed(2)} m
										{:else}
											—
										{/if}
									</td>
								</tr>
							{:else}
								<tr><td colspan="6" class="muted">No hay coincidencias con el filtro.</td></tr>
							{/each}
						</tbody>
					</table>
				{:else if data.kind === 'lines'}
					<table>
						<thead>
							<tr>
								<th>Fila</th>
								<th>Descripción en Excel</th>
								<th class="num">Metrado</th>
								<th class="num">P. Unit.</th>
								<th>Partida mapeada</th>
								<th>Estado</th>
							</tr>
						</thead>
						<tbody>
							{#each filteredLines as l}
								<tr>
									<td class="mono">{l.row}</td>
									<td>{l.description_raw}</td>
									<td class="num">{qty(l.quantity, l.unit_raw ?? '')}</td>
									<td class="num">{l.unit_price_pen ? soles(l.unit_price_pen) : '—'}</td>
									<td>
										{#if l.classification.code}
											<span class="mono">{l.classification.code}</span> · {l.classification.name}
										{:else}
											<span class="faint">Sin coincidencia</span>
										{/if}
									</td>
									<td>
										<Confidence
											value={l.classification.confidence}
											review={l.classification.requires_engineer_review}
										/>
										<span class="faint small"> {STATUS_LABEL[l.classification.status]}</span>
									</td>
								</tr>
							{:else}
								<tr><td colspan="6" class="muted">No hay coincidencias con el filtro.</td></tr>
							{/each}
						</tbody>
					</table>
				{:else}
					<table>
						<thead>
							<tr>
								<th>Código</th>
								<th>Partida</th>
								<th>Und.</th>
								<th class="num">P. Unitario</th>
								<th>Fuente</th>
								<th>Norma</th>
							</tr>
						</thead>
						<tbody>
							{#each filteredApus as a}
								<tr>
									<td class="mono">{a.code}</td>
									<td>{a.name}</td>
									<td class="mono">{a.unit}</td>
									<td class="num">{soles(a.unit_price_pen)}</td>
									<td class="muted">{a.source}</td>
									<td class="faint small">{a.norm_reference ?? '—'}</td>
								</tr>
							{:else}
								<tr><td colspan="6" class="muted">No hay coincidencias con el filtro.</td></tr>
							{/each}
						</tbody>
					</table>
				{/if}
			</div>
		{/if}
	</div>
{/if}

<style>
	.backdrop {
		position: fixed;
		inset: 0;
		background: rgb(15 23 42 / 48%);
		z-index: 60;
		backdrop-filter: blur(2px);
	}
	.modal {
		position: fixed;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		width: min(1040px, 94vw);
		max-height: 86vh;
		z-index: 65;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		box-shadow: var(--shadow-lg);
	}
	.mhead {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		padding: 14px 18px;
		background: var(--surface-2);
		border-bottom: 1px solid var(--border);
	}
	.sub {
		display: block;
		font-size: 0.8rem;
		margin-top: 2px;
	}
	.mtools {
		padding: 10px 18px;
		border-bottom: 1px solid var(--border);
		background: var(--surface);
	}
	.search {
		width: min(320px, 100%);
	}
	.count {
		font-size: 0.8rem;
	}
	.mbody {
		flex: 1;
		overflow: auto;
	}
	.loading {
		padding: 36px;
		text-align: center;
		color: var(--text-2);
	}
	.small {
		font-size: 0.78rem;
	}
</style>
