<script>
	// "Install the app": a small banner on phones, and a how-to that matches the
	// phone and browser in hand. Where the browser can install by itself
	// (Chrome/Edge on Android and computers) the button just does it.
	import { page } from '$app/state';
	import { install, openInstall } from '#lib/reader.svelte.js';
	import { session } from '#lib/session.svelte.js';

	const DISMISS_KEY = 'ironrod.install.dismissed';
	const DISMISS_DAYS = 30;

	let dismissed = $state(true);
	$effect(() => {
		try {
			const at = Number(localStorage.getItem(DISMISS_KEY) || 0);
			dismissed = Date.now() - at < DISMISS_DAYS * 86400_000;
		} catch {
			dismissed = false;
		}
	});

	function dismiss() {
		dismissed = true;
		try {
			localStorage.setItem(DISMISS_KEY, String(Date.now()));
		} catch {
			/* private mode */
		}
	}

	const phoneKinds = ['inapp', 'ios-safari', 'ios-other', 'android-chrome', 'android-samsung', 'android-firefox', 'android-other'];
	// in-app browsers: always say something, since sign-in won't stick there either
	// (the in-app warning shows on the sign-in and invite pages too: better to
	// switch browsers before making an account than after)
	const showBanner = $derived(
		!install.installed &&
			!install.help &&
			!page.url.pathname.startsWith('/guide') &&
			(install.kind === 'inapp' || (!!session.me && !dismissed && phoneKinds.includes(install.kind)))
	);

	const APP_NAMES = [
		['Messenger', 'Messenger'],
		['FBAN|FBAV|FB_IAB|FBIOS', 'Facebook'],
		['Instagram', 'Instagram'],
		['Snapchat', 'Snapchat'],
		['TikTok|musical_ly', 'TikTok'],
		['LinkedInApp', 'LinkedIn'],
		['GSA/', 'the Google app'],
		['Line/', 'LINE']
	];
	const inApp = $derived.by(() => {
		if (typeof navigator === 'undefined') return 'this app';
		for (const [re, name] of APP_NAMES) if (new RegExp(re).test(navigator.userAgent)) return name;
		return 'this app';
	});
	const iPhoneish = $derived(typeof navigator !== 'undefined' && (/iphone|ipad|ipod/i.test(navigator.userAgent) || navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent)));
	const isEdge = $derived(typeof navigator !== 'undefined' && /Edg\//.test(navigator.userAgent));

	let copied = $state(false);
	async function copyLink() {
		// the whole address, so an invite link keeps its code
		const url = install.kind === 'inapp' ? location.href : location.origin + '/';
		try {
			await navigator.clipboard.writeText(url);
			copied = true;
		} catch {
			prompt('Copy this address:', url);
		}
	}

	function close() {
		install.help = false;
	}
</script>

<svelte:window onkeydown={(e) => { if (install.help && e.key === 'Escape') close(); }} />

{#if showBanner}
	<div class="banner" class:warn={install.kind === 'inapp'} role="region" aria-label="Install Iron Rod">
		<img src="/icon-192.png" alt="" width="32" height="32" />
		<p>
			{#if install.kind === 'inapp'}
				<strong>You're in {inApp}'s browser.</strong> Open Iron Rod in {iPhoneish ? 'Safari' : 'Chrome'} to install it and stay signed in.
			{:else}
				<strong>Get the app.</strong> Iron Rod on your home screen, full screen, one tap away.
			{/if}
		</p>
		<button class="go" onclick={openInstall}>{install.kind === 'inapp' ? 'How' : install.prompt ? 'Install' : 'Show me'}</button>
		{#if install.kind !== 'inapp'}
			<button class="x" aria-label="Not now" onclick={dismiss}>×</button>
		{/if}
	</div>
{/if}

{#if install.help}
	<button class="scrim" aria-label="Close" onclick={close}></button>
	<div class="dialog" role="dialog" aria-modal="true" aria-labelledby="install-title">
		<header>
			<img src="/icon-192.png" alt="" width="40" height="40" />
			<div>
				<h2 id="install-title">Install Iron Rod</h2>
				<p class="mono sub">
					{#if install.kind === 'installed'}already installed on this device{:else}it takes about 10 seconds{/if}
				</p>
			</div>
			<button class="x" aria-label="Close" onclick={close}>×</button>
		</header>

		{#if install.kind === 'installed'}
			<p>You're using the installed app right now. Nothing more to do.</p>
		{:else if install.kind === 'inapp'}
			<p class="lead">You opened the link inside <strong>{inApp}</strong>. Its built-in browser can't install apps and forgets your sign-in, so open Iron Rod in {iPhoneish ? 'Safari' : 'Chrome'} first:</p>
			<ol>
				{#if iPhoneish}
					<li>Tap the <strong>•••</strong> or <span class="glyph" aria-label="Share">{@render share()}</span> button (usually a corner of the screen).</li>
					<li>Tap <strong>Open in Safari</strong> (or "Open in browser").</li>
				{:else}
					<li>Tap the <strong>⋮</strong> menu (top right).</li>
					<li>Tap <strong>Open in Chrome</strong> (or "Open in browser").</li>
				{/if}
				<li>Sign in (or finish making your account) there, then tap <strong>Install</strong> on the banner that appears.</li>
			</ol>
			<p class="alt">Don't see that option? Copy the address and paste it into {iPhoneish ? 'Safari' : 'Chrome'}:</p>
			<button class="btn" onclick={copyLink}>{copied ? 'Copied ✓' : 'Copy the address'}</button>
		{:else if install.kind === 'ios-safari'}
			<ol>
				<li>Tap the <span class="glyph" aria-label="Share">{@render share()}</span> <strong>Share</strong> button. It's at the bottom of the screen, or inside the <strong>•••</strong> button on newer iPhones.</li>
				<li>Scroll down and tap <strong>Add to Home Screen</strong> <span class="glyph" aria-hidden="true">{@render plus()}</span>.</li>
				<li>Make sure <strong>Open as Web App</strong> is on if you see it, then tap <strong>Add</strong>.</li>
			</ol>
			<p class="alt">Then open Iron Rod from its icon, not from Safari. You'll sign in once more there.</p>
			<div class="point" aria-hidden="true">↓ the Share button is down here ↓</div>
		{:else if install.kind === 'ios-other'}
			<ol>
				<li>Tap the <span class="glyph" aria-label="Share">{@render share()}</span> <strong>Share</strong> button (in Chrome it's at the right end of the address bar).</li>
				<li>Tap <strong>Add to Home Screen</strong>. If it's not in the list, tap <strong>More</strong> or <strong>Edit Actions</strong> to find it.</li>
				<li>Tap <strong>Add</strong>.</li>
			</ol>
			<p class="alt">On older iPhones (before iOS 16.4) only Safari can do this: open the same address in Safari instead.</p>
			<button class="btn ghost" onclick={copyLink}>{copied ? 'Copied ✓' : 'Copy the address'}</button>
		{:else if install.kind === 'android-chrome'}
			<ol>
				<li>Tap the <strong>⋮</strong> menu at the top right of Chrome.</li>
				<li>Tap <strong>Add to Home screen</strong> (or <strong>Install app</strong>).</li>
				<li>Tap <strong>Install</strong>.</li>
			</ol>
			<p class="alt">If you said "no thanks" to the install box earlier, this is the way to get it back.</p>
		{:else if install.kind === 'android-samsung'}
			<ol>
				<li>Tap the <strong>≡</strong> menu at the bottom right.</li>
				<li>Tap <strong>Add page to</strong>, then <strong>Home screen</strong>.</li>
				<li>Tap <strong>Add</strong>.</li>
			</ol>
		{:else if install.kind === 'android-firefox'}
			<ol>
				<li>Tap the <strong>⋮</strong> menu.</li>
				<li>Tap <strong>Add app to Home screen</strong> (or <strong>Install</strong>).</li>
				<li>Tap <strong>Add</strong>.</li>
			</ol>
		{:else if install.kind === 'android-other'}
			<p>This browser may not be able to install apps. Open the same address in <strong>Chrome</strong>, then use the ⋮ menu → <strong>Add to Home screen</strong>.</p>
			<button class="btn" onclick={copyLink}>{copied ? 'Copied ✓' : 'Copy the address'}</button>
		{:else if install.kind === 'desktop-chromium'}
			<ol>
				{#if isEdge}
					<li>Click the <strong>install icon</strong> at the right end of the address bar, or the <strong>…</strong> menu → <strong>Apps</strong> → <strong>Install Iron Rod</strong>.</li>
				{:else}
					<li>Click the <strong>install icon</strong> <span class="glyph" aria-hidden="true">{@render monitor()}</span> at the right end of the address bar,</li>
					<li>or the <strong>⋮</strong> menu → <strong>Cast, save and share</strong> → <strong>Install page as app</strong>.</li>
				{/if}
				<li>Click <strong>Install</strong>. Iron Rod gets its own window and a spot in your Start menu or Dock.</li>
			</ol>
		{:else if install.kind === 'mac-safari'}
			<ol>
				<li>In the menu bar, click <strong>File</strong> → <strong>Add to Dock…</strong></li>
				<li>Click <strong>Add</strong>. Iron Rod gets its own icon in the Dock.</li>
			</ol>
			<p class="alt">Needs macOS Sonoma or newer. On older Macs, use Chrome or just bookmark the page.</p>
		{:else if install.kind === 'desktop-firefox'}
			<p>Firefox on a computer can't install web apps. Either open the same address in <strong>Chrome</strong> or <strong>Edge</strong> and install from there, or just bookmark this page. Everything works the same in a tab.</p>
			<button class="btn ghost" onclick={copyLink}>{copied ? 'Copied ✓' : 'Copy the address'}</button>
		{:else}
			<p>Look in your browser's menu for <strong>Install</strong> or <strong>Add to Home Screen</strong>. If there isn't one, open this address in Chrome (Android, computer) or Safari (iPhone).</p>
			<button class="btn ghost" onclick={copyLink}>{copied ? 'Copied ✓' : 'Copy the address'}</button>
		{/if}

		<footer><button class="btn ghost" onclick={close}>Done</button></footer>
	</div>
{/if}

{#snippet share()}<svg viewBox="0 0 24 24"><path d="M12 15V3M8 7l4-4 4 4M6 11H5v10h14V11h-1" /></svg>{/snippet}
{#snippet plus()}<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M12 8v8M8 12h8" /></svg>{/snippet}
{#snippet monitor()}<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M12 8v5M9.5 10.5L12 13l2.5-2.5M8 20h8" /></svg>{/snippet}

<style>
	.banner {
		display: flex;
		align-items: center;
		gap: 10px;
		padding: 8px 10px 8px 12px;
		background: var(--bg-raised);
		border-bottom: 1px solid var(--accent-line);
		font-size: 13px;
		color: var(--text-soft);
		flex: 0 0 auto;
	}
	.banner.warn { border-bottom-color: #5a3a1a; background: #1d150c; }
	.banner img { border-radius: 8px; flex: 0 0 auto; }
	.banner p { margin: 0; flex: 1; line-height: 1.35; }
	.banner strong { color: var(--text); }
	.go {
		all: unset;
		background: var(--accent);
		color: var(--accent-ink);
		font-weight: 700;
		font-size: 13px;
		padding: 8px 14px;
		border-radius: 8px;
		cursor: pointer;
		white-space: nowrap;
	}
	.x {
		all: unset;
		width: 32px;
		height: 32px;
		display: grid;
		place-items: center;
		font-size: 22px;
		color: var(--text-faint);
		cursor: pointer;
		border-radius: 8px;
		flex: 0 0 auto;
	}
	.go:focus-visible, .x:focus-visible { outline: 2px solid var(--accent); }

	.scrim { all: unset; position: fixed; inset: 0; background: #000a; z-index: 60; }
	.dialog {
		position: fixed;
		z-index: 61;
		left: 50%;
		top: 50%;
		transform: translate(-50%, -50%);
		width: min(440px, calc(100vw - 24px));
		max-height: calc(100dvh - 24px);
		overflow-y: auto;
		background: var(--surface);
		border: 1px solid var(--border-strong);
		border-radius: 14px;
		padding: 18px 18px 14px;
		color: var(--text-soft);
		font-size: 15px;
		line-height: 1.5;
		box-shadow: 0 20px 60px #000c;
	}
	@media (max-width: 600px) {
		/* on phones: a sheet from the bottom, near Safari's Share button */
		.dialog { top: auto; bottom: 0; left: 0; transform: none; width: 100%; border-radius: 16px 16px 0 0; padding-bottom: calc(14px + env(safe-area-inset-bottom)); }
	}
	header { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }
	header img { border-radius: 10px; }
	header div { flex: 1; }
	h2 { margin: 0; font-size: 18px; color: var(--text); }
	.sub { margin: 2px 0 0; font-size: 11px; color: var(--text-faint); }
	.lead { margin: 0 0 6px; }
	ol { margin: 6px 0 10px; padding-left: 22px; display: flex; flex-direction: column; gap: 8px; }
	li::marker { color: var(--accent); font-family: var(--font-mono); }
	strong { color: var(--text); }
	.alt { font-size: 13px; color: var(--text-faint); margin: 4px 0 10px; }
	.glyph { display: inline-grid; place-items: center; width: 24px; height: 24px; vertical-align: -6px; border: 1px solid var(--border-strong); border-radius: 6px; color: var(--accent); }
	.glyph :global(svg) { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
	.point { text-align: center; font: 12px var(--font-mono); color: var(--accent); margin: 4px 0 8px; animation: bob 1.4s ease-in-out infinite; }
	@keyframes bob { 50% { transform: translateY(4px); } }
	@media (prefers-reduced-motion: reduce) { .point { animation: none; } }
	.btn {
		all: unset;
		display: inline-block;
		padding: 9px 16px;
		border-radius: 8px;
		background: var(--accent);
		color: var(--accent-ink);
		font-weight: 700;
		font-size: 14px;
		cursor: pointer;
	}
	.btn.ghost { background: transparent; border: 1px solid var(--border-strong); color: var(--text-muted); font-weight: 600; }
	footer { display: flex; justify-content: flex-end; margin-top: 12px; }
</style>
