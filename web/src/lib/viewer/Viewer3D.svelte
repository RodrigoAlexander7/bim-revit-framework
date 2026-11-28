<script lang="ts">
	/**
	 * Visor 3D liviano: cada elemento se dibuja como su caja envolvente (bbox del contrato).
	 * Sirve para ubicar y resaltar elementos; no pretende reemplazar a Revit.
	 */
	import { onDestroy, onMount, untrack } from 'svelte';
	import * as THREE from 'three';
	import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
	import type { Element } from '../api/types';
	import { bounds, boxes, type Box } from './scene';

	interface Props {
		elements: Element[];
		selected?: string[];
		hidden?: Set<string>;
		onselect?: (id: string | null) => void;
		height?: string;
	}

	let { elements, selected = [], hidden = new Set(), onselect, height = '100%' }: Props = $props();

	let host: HTMLDivElement;
	let renderer: THREE.WebGLRenderer | null = null;
	let camera: THREE.PerspectiveCamera;
	let controls: OrbitControls;
	let scene: THREE.Scene;
	let group: THREE.Group;
	let meshes = new Map<string, THREE.Mesh>();
	let lastItems: Box[] = [];
	let lastElementsKey = '';
	let lastSelectedKey = '';
	let frame = 0;
	let observer: ResizeObserver | null = null;
	let unsupported = $state(false);
	let hoverId = $state<string | null>(null);
	let pointerDown = false;
	let downAt = { x: 0, y: 0 };

	const SELECTED = new THREE.Color('#dc2626');
	const raycaster = new THREE.Raycaster();
	const pointer = new THREE.Vector2();

	function material(box: Box): THREE.MeshStandardMaterial {
		const cad = box.source === 'cad_2d';
		return new THREE.MeshStandardMaterial({
			color: box.color,
			transparent: true,
			opacity: cad ? 0.55 : 0.9,
			roughness: 0.85,
			metalness: 0.05
		});
	}

	function elementsKey(list: Element[]): string {
		if (!list.length) return '';
		return `${list.length}:${list[0].element_id}:${list[list.length - 1].element_id}:${list
			.map((e) => `${e.element_id}@${e.geometry.bbox_min?.join(',') ?? ''}|${e.geometry.bbox_max?.join(',') ?? ''}`)
			.join(';')}`;
	}

	function disposeMeshes() {
		for (const m of meshes.values()) {
			m.geometry.dispose();
			(m.material as THREE.Material).dispose();
			const edges = m.children[0] as THREE.LineSegments | undefined;
			if (edges) {
				edges.geometry.dispose();
				(edges.material as THREE.Material).dispose();
			}
		}
		group?.clear();
		meshes = new Map();
	}

	function rebuild(list: Element[]) {
		if (!renderer) return;
		const key = elementsKey(list);
		if (key === lastElementsKey && meshes.size > 0) return;
		lastElementsKey = key;

		disposeMeshes();
		const items = boxes(list);
		lastItems = items;
		for (const b of items) {
			const geo = new THREE.BoxGeometry(...b.size);
			const mesh = new THREE.Mesh(geo, material(b));
			mesh.position.set(...b.center);
			mesh.userData = { id: b.id, color: b.color, label: b.label, cad: b.source === 'cad_2d' };
			const edges = new THREE.LineSegments(
				new THREE.EdgesGeometry(geo),
				new THREE.LineBasicMaterial({ color: '#334155', transparent: true, opacity: 0.35 })
			);
			mesh.add(edges);
			group.add(mesh);
			meshes.set(b.id, mesh);
		}
		fit(items);
		paint(selected, hidden, hoverId);
	}

	function fit(items: Box[]) {
		const bb = bounds(items);
		if (!bb) return;
		const [cx, cy, cz] = bb.center;
		controls.target.set(cx, cy, cz);
		const d = bb.radius * 2.2;
		camera.position.set(cx + d * 0.75, cy + d * 0.6, cz + d * 0.9);
		camera.near = Math.max(0.05, bb.radius / 200);
		camera.far = bb.radius * 50;
		camera.updateProjectionMatrix();
		controls.update();
	}

	function paint(selList: string[], hidSet: Set<string>, hov: string | null) {
		const sel = new Set(selList);
		const anySel = sel.size > 0;
		for (const [id, mesh] of meshes) {
			const mat = mesh.material as THREE.MeshStandardMaterial;
			const isSel = sel.has(id);
			const baseOpacity = mesh.userData.cad ? 0.55 : 0.9;
			mesh.visible = !hidSet.has(id);
			mat.color.set(isSel ? SELECTED : mesh.userData.color);
			mat.emissive.set(isSel ? '#7f1d1d' : id === hov ? '#1e3a4a' : '#000000');
			mat.opacity = isSel ? 1 : anySel ? 0.25 : baseOpacity;
			mat.depthWrite = !anySel || isSel;
		}
	}

	function focusSelected(selList: string[]) {
		const items = [...meshes.values()].filter((m) => selList.includes(m.userData.id));
		if (!items.length) return;
		const box = new THREE.Box3();
		items.forEach((m) => box.expandByObject(m));
		const c = box.getCenter(new THREE.Vector3());
		// Radio mínimo para que se vea el entorno del elemento, no solo el elemento.
		const r = Math.max(box.getSize(new THREE.Vector3()).length() / 2, 3.5);
		controls.target.copy(c);
		const dir = camera.position.clone().sub(c);
		if (dir.lengthSq() < 0.0001) dir.set(1, 0.8, 1);
		dir.normalize();
		camera.position.copy(c.clone().add(dir.multiplyScalar(r * 3.4)));
		controls.update();
	}

	function pick(ev: PointerEvent): string | null {
		if (!renderer || meshes.size === 0) return null;
		const rect = renderer.domElement.getBoundingClientRect();
		pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
		pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
		raycaster.setFromCamera(pointer, camera);
		const visibleMeshes: THREE.Mesh[] = [];
		for (const m of meshes.values()) if (m.visible) visibleMeshes.push(m);
		const hit = raycaster.intersectObjects(visibleMeshes, false)[0];
		return (hit?.object.userData.id as string | undefined) ?? null;
	}

	function onDown(ev: PointerEvent) {
		pointerDown = true;
		downAt = { x: ev.clientX, y: ev.clientY };
	}
	function onUp(ev: PointerEvent) {
		pointerDown = false;
		if (Math.hypot(ev.clientX - downAt.x, ev.clientY - downAt.y) > 4) return; // fue un arrastre
		onselect?.(pick(ev));
	}
	function onMove(ev: PointerEvent) {
		if (pointerDown) return; // no raycastear mientras el usuario orbita o desplaza la cámara
		const id = pick(ev);
		if (id !== hoverId) {
			hoverId = id;
			paint(selected, hidden, hoverId);
		}
	}
	function onLeave() {
		pointerDown = false;
		if (hoverId !== null) {
			hoverId = null;
			paint(selected, hidden, null);
		}
	}

	onMount(() => {
		try {
			renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
		} catch {
			unsupported = true;
			return;
		}
		renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
		host.appendChild(renderer.domElement);
		scene = new THREE.Scene();
		camera = new THREE.PerspectiveCamera(45, 1, 0.1, 2000);
		controls = new OrbitControls(camera, renderer.domElement);
		controls.enableDamping = true;
		controls.dampingFactor = 0.08;
		scene.add(new THREE.HemisphereLight('#ffffff', '#94a3b8', 1.6));
		const sun = new THREE.DirectionalLight('#ffffff', 1.4);
		sun.position.set(20, 40, 25);
		scene.add(sun);
		const grid = new THREE.GridHelper(60, 60, '#cbd5e1', '#e2e8f0');
		grid.position.y = -0.01;
		scene.add(grid);
		group = new THREE.Group();
		scene.add(group);

		const resize = () => {
			const w = host.clientWidth || 1;
			const h = host.clientHeight || 1;
			renderer!.setSize(w, h, false);
			camera.aspect = w / h;
			camera.updateProjectionMatrix();
		};
		observer = new ResizeObserver(resize);
		observer.observe(host);
		resize();

		renderer.domElement.addEventListener('pointerdown', onDown);
		renderer.domElement.addEventListener('pointerup', onUp);
		renderer.domElement.addEventListener('pointermove', onMove);
		renderer.domElement.addEventListener('pointerleave', onLeave);

		const loop = () => {
			frame = requestAnimationFrame(loop);
			controls.update();
			renderer!.render(scene, camera);
		};
		loop();
		untrack(() => rebuild(elements));
	});

	// Solo reconstruye mallas y encuadra cuando cambia la lista real de elementos (NUNCA al hacer hover o seleccionar).
	$effect(() => {
		const list = elements;
		untrack(() => rebuild(list));
	});

	// Repinta materiales cuando cambia selección o capas ocultas; solo mueve cámara si cambió la selección.
	$effect(() => {
		const sel = selected;
		const hid = hidden;
		const selKey = sel.join(',');
		untrack(() => {
			paint(sel, hid, hoverId);
			if (selKey !== lastSelectedKey) {
				lastSelectedKey = selKey;
				if (sel.length) focusSelected(sel);
			}
		});
	});

	onDestroy(() => {
		cancelAnimationFrame(frame);
		observer?.disconnect();
		if (renderer) {
			renderer.domElement.removeEventListener('pointerdown', onDown);
			renderer.domElement.removeEventListener('pointerup', onUp);
			renderer.domElement.removeEventListener('pointermove', onMove);
			renderer.domElement.removeEventListener('pointerleave', onLeave);
		}
		disposeMeshes();
		controls?.dispose();
		renderer?.dispose();
		renderer?.domElement.remove();
	});
</script>

<div class="viewer" style:height bind:this={host} aria-label="Visor 3D del modelo" role="img">
	{#if unsupported}
		<p class="fallback">Este navegador no soporta WebGL: el visor 3D no está disponible.</p>
	{/if}
	{#if hoverId}
		<span class="hover mono">#{hoverId}</span>
	{/if}
	{#if elements.length}
		<button type="button" class="reset-btn" onclick={() => fit(lastItems)} title="Restablecer cámara">
			Centrar vista
		</button>
	{/if}
	<div class="help faint">Arrastra para girar · rueda para acercar · clic para seleccionar</div>
</div>

<style>
	.viewer {
		position: relative;
		width: 100%;
		min-height: 280px;
		background: linear-gradient(180deg, #f8fafc 0%, #eef2f6 100%);
		border-radius: var(--radius);
		overflow: hidden;
	}
	.viewer :global(canvas) {
		display: block;
		width: 100%;
		height: 100%;
		cursor: grab;
	}
	.viewer :global(canvas:active) {
		cursor: grabbing;
	}
	.hover {
		position: absolute;
		top: 10px;
		left: 10px;
		background: rgb(15 61 76 / 90%);
		color: #fff;
		padding: 2px 8px;
		border-radius: 999px;
		pointer-events: none;
	}
	.reset-btn {
		position: absolute;
		top: 10px;
		right: 10px;
		font: inherit;
		font-size: 0.75rem;
		font-weight: 550;
		padding: 4px 10px;
		border-radius: 6px;
		border: 1px solid var(--border-strong);
		background: rgb(255 255 255 / 90%);
		color: var(--text);
		cursor: pointer;
		transition: background 0.15s, border-color 0.15s;
	}
	.reset-btn:hover {
		background: #fff;
		border-color: var(--accent);
	}
	.help {
		position: absolute;
		bottom: 8px;
		right: 10px;
		font-size: 0.75rem;
		pointer-events: none;
	}
	.fallback {
		padding: 24px;
		text-align: center;
	}
</style>
