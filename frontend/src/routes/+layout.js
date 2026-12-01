import { redirect } from '@sveltejs/kit';
import { api } from '#lib/api.js';
import { session } from '#lib/session.svelte.js';
import { loadLabels } from '#lib/highlights.svelte.js';

// Single-page app: everything renders in the browser.
export const ssr = false;
export const prerender = false;

// Pages you can open without being signed in.
const isPublic = (path) => path === '/login' || path === '/setup' || path.startsWith('/join/');

export async function load({ fetch, url, untrack }) {
	// Sign-in, sign-out and joining all do a full page load, so this only
	// needs to run once per visit, not on every click.
	const path = untrack(() => url.pathname);
	const here = untrack(() => url.pathname + url.search);
	const status = await api.authStatus(fetch);

	if (status.setup_needed) {
		if (path !== '/setup') redirect(307, '/setup');
		return { public: true, volumes: [] };
	}
	if (!status.signed_in) {
		if (isPublic(path) && path !== '/setup') return { public: true, volumes: [] };
		redirect(307, `/login?next=${encodeURIComponent(here)}`);
	}
	if (path === '/login' || path === '/setup') redirect(307, '/');
	// New here? The how-to guide comes first (once per account, on any device).
	if (!status.me.guide_seen && path !== '/guide' && !path.startsWith('/join/')) redirect(307, '/guide?welcome');

	session.me = status.me;
	loadLabels();
	return { public: path.startsWith('/join/'), volumes: await api.volumes(fetch) };
}
