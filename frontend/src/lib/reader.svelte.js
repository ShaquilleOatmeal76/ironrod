// Shared reading state, so the header, sidebar and status bar can all see
// what's open without passing props everywhere. (Svelte 5 runes.)

export const reader = $state({
	/** @type {{volume:string, book:string, book_title:string, chapter:number} | null} */
	current: null,
	/** currently selected verse number, or null */
	verse: /** @type {number|null} */ (null),
	sidebarOpen: false,
	/** computer only: hide the book list to give the text more room */
	sidebarCollapsed: (() => {
		try {
			return localStorage.getItem('ironrod:sidebar') === 'collapsed';
		} catch {
			return false;
		}
	})(),
	online: true
});

/** The ☰ button: opens the drawer on phones, collapses/expands the sidebar on computers. */
export function toggleSidebar() {
	if (window.innerWidth <= 900) {
		reader.sidebarOpen = !reader.sidebarOpen;
		return;
	}
	reader.sidebarCollapsed = !reader.sidebarCollapsed;
	try {
		localStorage.setItem('ironrod:sidebar', reader.sidebarCollapsed ? 'collapsed' : 'open');
	} catch {
		/* storage off */
	}
}

const LAST_KEY = 'ironrod:last';

export function rememberLast(volume, book, chapter) {
	try {
		localStorage.setItem(LAST_KEY, JSON.stringify({ volume, book, chapter }));
	} catch {
		/* storage unavailable: fine */
	}
}

export function lastRead() {
	try {
		const raw = localStorage.getItem(LAST_KEY);
		if (raw) return JSON.parse(raw);
	} catch {
		/* ignore */
	}
	return { volume: 'bofm', book: '1-ne', chapter: 1 };
}

// Reading progress shown in the status bar and plans page. Call
// refreshProgress() after marking something read or writing a note.
import { api } from './api.js';

export const progress = $state({
	streak: 0,
	todayChapters: 0,
	/** @type {any[]} */
	plans: [],
	loaded: false
});

export async function refreshProgress() {
	try {
		const [s, p] = await Promise.all([api.stats(), api.plans()]);
		progress.streak = s.streak;
		progress.todayChapters = s.today_chapters;
		progress.plans = p;
		progress.loaded = true;
	} catch {
		/* offline: keep what we had */
	}
}

// "Install app": browsers that support it hand us a prompt we can show later.
export const install = $state({
	/** @type {any} */
	prompt: null,
	installed: false,
	ios: false,
	/** which how-to to show; see installKind() */
	kind: 'other',
	/** the how-to dialog is open */
	help: false
});

/**
 * Which phone/browser this is, for the right install steps.
 * @returns {'installed'|'inapp'|'ios-safari'|'ios-other'|'android-chrome'|'android-samsung'|'android-firefox'|'android-other'|'desktop-chromium'|'mac-safari'|'desktop-firefox'|'other'}
 */
export function installKind(ua = navigator.userAgent, standalone = isStandalone()) {
	if (standalone) return 'installed';
	const ios = /iphone|ipad|ipod/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
	const android = /android/i.test(ua);
	// apps that open links in their own little browser (Facebook, Messenger, Instagram...)
	if (/FBAN|FBAV|FB_IAB|FBIOS|Instagram|Messenger|Snapchat|TikTok|musical_ly|LinkedInApp|Pinterest|Line\/|GSA\/|; wv\)/.test(ua)) return 'inapp';
	if (ios) return /CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo/.test(ua) ? 'ios-other' : /Safari/.test(ua) ? 'ios-safari' : 'inapp';
	if (android) {
		if (/SamsungBrowser/.test(ua)) return 'android-samsung';
		if (/Firefox/.test(ua)) return 'android-firefox';
		if (/Chrome/.test(ua)) return 'android-chrome';
		return 'android-other';
	}
	if (/Firefox/.test(ua)) return 'desktop-firefox';
	if (/Chrome|Edg\//.test(ua)) return 'desktop-chromium';
	if (/Macintosh/.test(ua) && /Safari/.test(ua)) return 'mac-safari';
	return 'other';
}

function isStandalone() {
	return window.matchMedia('(display-mode: standalone)').matches || /** @type {any} */ (navigator).standalone === true;
}

export function watchInstall() {
	install.installed = isStandalone();
	install.kind = installKind();
	install.ios = install.kind === 'ios-safari' || install.kind === 'ios-other';
	// caught by app.html if it came before the app loaded
	// @ts-ignore
	if (window.__ironrodInstall) install.prompt = window.__ironrodInstall;
	window.addEventListener('beforeinstallprompt', (e) => {
		e.preventDefault();
		install.prompt = e;
	});
	window.addEventListener('appinstalled', () => {
		install.prompt = null;
		install.installed = true;
		install.kind = 'installed';
		install.help = false;
	});
}

/** The one "Install" button: the browser's own install box when it offers one, otherwise our how-to. */
export async function openInstall() {
	if (install.prompt) await promptInstall();
	else install.help = true;
}

export async function promptInstall() {
	if (!install.prompt) return false;
	const p = install.prompt;
	install.prompt = null; // each prompt can only be used once
	p.prompt();
	const { outcome } = await p.userChoice;
	return outcome === 'accepted';
}
