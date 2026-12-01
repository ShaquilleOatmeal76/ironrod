// Who is signed in. The root layout fills this in from /api/auth/status.
import { api } from '#lib/api.js';

export const session = $state({
	/** @type {any} */
	me: null
});

export const isAdmin = () => session.me?.role === 'admin';

export async function refreshMe() {
	session.me = await api.me();
	return session.me;
}

/** Sign out, forget cached data on this device, and go to the sign-in page. */
export async function signOut() {
	try {
		await api.logout();
	} catch {
		/* already signed out */
	}
	try {
		await caches.delete('data-v1');
	} catch {
		/* no cache storage (e.g. private browsing) */
	}
	window.location.href = '/login';
}

// Where to land after signing in: only same-site paths.
export function safeNext(raw) {
	return raw && raw.startsWith('/') && !raw.startsWith('//') ? raw : '/';
}
