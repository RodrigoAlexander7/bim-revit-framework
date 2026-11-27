import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

// En desarrollo la API corre en :8000 (uv run kipubim-serve); Vite le reenvía /api, /ws y /health.
const backend = process.env.KIPUBIM_API ?? 'http://localhost:8000';

export default defineConfig({
	plugins: [sveltekit()],
	server: {
		port: 5173,
		proxy: {
			'/api': backend,
			'/health': backend,
			'/ws': { target: backend.replace(/^http/, 'ws'), ws: true }
		}
	},
	test: {
		include: ['src/**/*.test.ts'],
		environment: 'node'
	}
});
