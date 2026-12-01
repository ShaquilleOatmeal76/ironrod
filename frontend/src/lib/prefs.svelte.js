// Personal settings that follow you between devices (stored on your account).
import { api } from './api.js';
import { session } from './session.svelte.js';

export const READING_DEFAULT = { size: 19, leading: 1.7, width: 720 };

export const reading = () => ({ ...READING_DEFAULT, ...(session.me?.prefs?.reading ?? {}) });

let timer;
/** Change part of your prefs: updates the screen now, saves shortly after. */
export function setPrefs(part) {
	if (!session.me) return;
	session.me.prefs = { ...(session.me.prefs ?? {}), ...part };
	clearTimeout(timer);
	const snapshot = $state.snapshot(session.me.prefs);
	timer = setTimeout(() => {
		const body = {};
		for (const k of Object.keys(part)) body[k] = snapshot[k];
		api.savePrefs(body).catch(() => {});
	}, 400);
}
