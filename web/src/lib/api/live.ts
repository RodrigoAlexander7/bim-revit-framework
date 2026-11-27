/**
 * Canal en tiempo real con el backend (WebSocket /ws/{proyecto}?client=web).
 * Se reconecta solo con espera exponencial; la UI muestra el estado.
 */
import type { LiveEvent } from './types';

export type LiveState = 'connecting' | 'open' | 'closed';

export function connectLive(
	projectId: string,
	onEvent: (e: LiveEvent) => void,
	onState: (s: LiveState) => void
): () => void {
	let ws: WebSocket | null = null;
	let retry = 0;
	let timer: ReturnType<typeof setTimeout> | null = null;
	let stopped = false;

	const url = () => {
		const proto = location.protocol === 'https:' ? 'wss' : 'ws';
		return `${proto}://${location.host}/ws/${encodeURIComponent(projectId)}?client=web`;
	};

	const open = () => {
		if (stopped) return;
		onState('connecting');
		ws = new WebSocket(url());
		ws.onopen = () => {
			retry = 0;
			onState('open');
		};
		ws.onmessage = (msg) => {
			try {
				onEvent(JSON.parse(msg.data) as LiveEvent);
			} catch {
				/* mensaje no JSON: se ignora */
			}
		};
		ws.onclose = () => {
			onState('closed');
			if (stopped) return;
			timer = setTimeout(open, Math.min(10_000, 500 * 2 ** retry++));
		};
	};

	open();
	return () => {
		stopped = true;
		if (timer) clearTimeout(timer);
		ws?.close();
	};
}
