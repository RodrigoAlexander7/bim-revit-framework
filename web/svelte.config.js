import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

/** SPA estática: el backend (FastAPI) sirve `build/` y devuelve index.html en rutas desconocidas. */
const config = {
	preprocess: vitePreprocess(),
	kit: {
		adapter: adapter({ fallback: 'index.html', precompress: false, strict: false })
	}
};

export default config;
