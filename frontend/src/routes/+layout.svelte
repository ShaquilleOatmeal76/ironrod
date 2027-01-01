<script>
	import '@fontsource-variable/inter';
	import '@fontsource-variable/jetbrains-mono';
	import '@fontsource-variable/source-serif-4';
	import '../app.css';

	import { onMount } from 'svelte';
	import { goto, beforeNavigate, afterNavigate } from '$app/navigation';
	import Peek from '#lib/components/Peek.svelte';
	import TrailChip from '#lib/components/TrailChip.svelte';
	import LessonBar from '#lib/components/LessonBar.svelte';
	import { beforeNav, afterNav } from '#lib/trail.svelte.js';
	import { updated, page } from '$app/state';
	import Sidebar from '#lib/components/Sidebar.svelte';
	import StatusBar from '#lib/components/StatusBar.svelte';
	import SuggestPopup from '#lib/components/SuggestPopup.svelte';
	import CommandPalette from '#lib/components/CommandPalette.svelte';
	import ShortcutsHelp from '#lib/components/ShortcutsHelp.svelte';
	import MobileNav from '#lib/components/MobileNav.svelte';
	import { reader, lastRead, install, watchInstall, openInstall, toggleSidebar } from '#lib/reader.svelte.js';
	import InstallHelp from '#lib/components/InstallHelp.svelte';
	import { palette, openPalette, registerCommands } from '#lib/commands.svelte.js';
	import { api, chapterHref } from '#lib/api.js';
	import { session, signOut } from '#lib/session.svelte.js';

	let { data, children } = $props();
	let menuOpen = $state(false);

	// admins: how many access requests are waiting (a dot on the avatar)
	let waiting = $state(0);
	$effect(() => {
		if (session.me?.role !== 'admin') return;
		page.url.pathname; // re-check when moving around
		api.accessCount().then((r) => (waiting = r.pending)).catch(() => {});
	});

	function backToReading() {
		const l = lastRead();
		goto(chapterHref(l.volume, l.book, l.chapter));
	}

	// A new version was installed on the server while this page was open: switch
	// to it with a normal page load on the next tap, instead of mixing old and new.
	beforeNavigate(({ willUnload, to, from, type }) => {
		if (updated.current && !willUnload && to?.url) location.href = to.url.href;
		else if (!willUnload) beforeNav(from, to, type);
	});
	afterNavigate(() => afterNav());

	// Commands that work on every page.
	$effect(() => {
		if (data.public) return;
		registerCommands([
			{ id: 'go-reading', title: 'Read this week (reading list)', hint: 'to read later talks speeches queue', group: 'go', keys: 'g r', run: () => goto('/reading') },
			{ id: 'go-feed', title: 'Family feed', group: 'go', keys: 'g f', run: () => goto('/feed') },
			{ id: 'go-journal', title: 'My journal (private)', group: 'go', keys: 'g j', run: () => goto('/journal') },
			{ id: 'go-highlights', title: 'My highlights', hint: 'marked verses labels promises questions', group: 'go', keys: 'g m', run: () => goto('/highlights') },
			{ id: 'go-family', title: 'Family, groups & invites', hint: 'people household share', group: 'go', run: () => goto('/family') },
			{ id: 'go-account', title: 'My account', hint: 'password name', group: 'go', run: () => goto('/account') },
			{ id: 'sign-out', title: 'Sign out', group: 'help', run: signOut },
			{ id: 'go-security', title: 'Security log (admin)', hint: 'failed logins audit sign-ins', group: 'go', run: () => goto('/security'), when: () => session.me?.role === 'admin' },
			{ id: 'go-requests', title: 'Access requests (admin)', hint: 'invite approve sign up landing page', group: 'go', run: () => goto('/requests'), when: () => session.me?.role === 'admin' },
			{ id: 'go-content', title: 'Add content (admin)', hint: 'import conference come follow me hymns study helps books', group: 'go', run: () => goto('/content'), when: () => session.me?.role === 'admin' },
			{ id: 'go-backups', title: 'Backups (admin)', hint: 'backup restore download database', group: 'go', run: () => goto('/backups'), when: () => session.me?.role === 'admin' },
			{ id: 'guide', title: 'How to use Iron Rod (guide)', hint: 'help tutorial manual learn shortcuts', group: 'help', keys: 'g h', run: () => goto('/guide') },
			{ id: 'go-notes', title: 'Go to all notes', group: 'go', keys: 'g n', run: () => goto('/notes') },
			{ id: 'go-search', title: 'Open search page', group: 'go', keys: 'g s', run: () => goto('/search') },
			{ id: 'go-read', title: 'Back to reading', group: 'go', keys: 'g r', run: backToReading },
			{ id: 'new-note', title: 'New note (not tied to a verse)', group: 'notes', run: () => goto('/notes#new') },
			{ id: 'go-plans', title: 'Plans & today\u2019s reading', group: 'go', keys: 'g p', run: () => goto('/plans') },
			{ id: 'go-library', title: 'Library: talks, lessons, hymns, study helps', hint: 'conference byu come follow me import hymns guide bible dictionary topical preach my gospel', group: 'go', keys: 'g t', run: () => goto('/library') },
			{ id: 'go-split', title: 'Split view: scripture + talk', group: 'go', keys: 'g v', run: () => goto('/split') },
			{ id: 'go-graph', title: 'Study graph', group: 'go', keys: 'g g', run: () => goto('/graph') },
			{ id: 'new-plan', title: 'Start a reading plan', group: 'go', run: () => goto('/plans') },
			{ id: 'library', title: 'Open library', group: 'go', run: () => (reader.sidebarOpen = true), when: () => window.innerWidth <= 900 },
			{ id: 'sidebar', title: 'Show / hide the sidebar', hint: 'collapse book list library menu', group: 'help', keys: 'b', run: toggleSidebar, when: () => window.innerWidth > 900 },
			{ id: 'install', title: 'Install Iron Rod as an app', hint: 'home screen add to dock', group: 'help', run: openInstall, when: () => !install.installed },
			{ id: 'help', title: 'Show keyboard shortcuts', group: 'help', keys: '?', run: () => (palette.help = true) },
			...data.volumes.map((v) => ({
				id: `vol-${v.slug}`,
				title: `Open ${v.title}`,
				group: 'go',
				hint: v.short_title,
				run: () => goto(chapterHref(v.slug, v.books[0].slug, 1))
			}))
		]);
	});

	// Global keys. ⌘K / Ctrl+K works even while typing; the rest don't.
	let gPressed = 0;
	function onKey(e) {
		if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
			e.preventDefault();
			palette.open ? (palette.open = false) : openPalette();
			return;
		}
		const t = /** @type {HTMLElement} */ (e.target);
		if (data.public || e.metaKey || e.ctrlKey || e.altKey || palette.open || palette.help) return;
		if (t.closest('input, textarea, select, [contenteditable="true"]')) return;
		if (e.key === '/') {
			e.preventDefault();
			openPalette();
		} else if (e.key === '?') {
			palette.help = true;
		} else if (e.key === 'b' && !(Date.now() - gPressed < 800)) {
			toggleSidebar();
		} else if (e.key === 'g' && !(Date.now() - gPressed < 800)) {
			gPressed = Date.now();
			palette.gAt = gPressed;
		} else if (Date.now() - gPressed < 800) {
			gPressed = 0;
			if (e.key === 'n') goto('/notes');
			else if (e.key === 's') goto('/search');
			else if (e.key === 'p') goto('/plans');
			else if (e.key === 't') goto('/library');
			else if (e.key === 'v') goto('/split');
			else if (e.key === 'g') goto('/graph');
			else if (e.key === 'r') backToReading();
			else if (e.key === 'f') goto('/feed');
			else if (e.key === 'j') goto('/journal');
			else if (e.key === 'm') goto('/highlights');
			else if (e.key === 'h') goto('/guide');
		}
	}

	// Ping the server now and then so the status bar can show "offline".
	onMount(() => {
		// tell the startup watchdog in app.html that we made it
		// @ts-ignore
		window.__ironrodReady = true;
		document.getElementById('boot-fail')?.remove();
		watchInstall();
		const check = () =>
			api.health().then(
				() => (reader.online = true),
				() => (reader.online = false)
			);
		const id = setInterval(check, 30000);
		return () => clearInterval(id);
	});
</script>

<svelte:window onkeydown={onKey} onclick={(e) => { if (!(/** @type {HTMLElement} */ (e.target)).closest('.account')) menuOpen = false; }} />

{#if data.public}
	<InstallHelp />
	{@render children()}
{:else}
<div class="shell">
	<header class="top">
		<button class="icon menu" aria-label="Show or hide the book list" title="Show / hide sidebar (b)" aria-expanded={!reader.sidebarCollapsed} onclick={toggleSidebar}>
			<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
		</button>
		<a class="brand" href="/">
			<svg width="24" height="24" viewBox="0 0 26 26" aria-hidden="true"><rect x="1" y="1" width="24" height="24" rx="5" fill="none" stroke="var(--accent)" stroke-width="1.6" /><path d="M13 6v14" stroke="var(--accent)" stroke-width="2.2" stroke-linecap="round" /><circle cx="13" cy="6" r="1.8" fill="var(--accent)" /></svg>
			<span class="mono">ironrod</span>
		</a>
		{#if reader.current}
			<nav class="crumbs mono" aria-label="Breadcrumb">
				<span>~/{reader.current.volume}</span><span aria-hidden="true">/</span><span>{reader.current.book}</span><span aria-hidden="true">/</span><span class="here">{reader.current.chapter}</span>
			</nav>
		{/if}
		<span class="grow"></span>
		<button class="trigger" onclick={() => openPalette()}>
			<span class="mono prompt" aria-hidden="true">&gt;</span>
			<span class="label">Go to, search notes, run a command…</span>
			<span class="mono kbd">⌘K</span>
		</button>
		<button class="icon search" aria-label="Search" onclick={() => openPalette()}>
			<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
		</button>
		{#if session.me}
			<div class="account">
				<button class="avatar mono" aria-label="Account menu for {session.me.name}" aria-expanded={menuOpen} onclick={() => (menuOpen = !menuOpen)}>{session.me.initials}{#if waiting}<span class="dot" aria-label="{waiting} waiting"></span>{/if}</button>
				{#if menuOpen}
					<div class="acct-menu" role="menu">
						<div class="who">
							<strong>{session.me.name}</strong>
							<span class="mono">@{session.me.username} · {session.me.household}{session.me.role === 'admin' ? ' · admin' : ''}</span>
						</div>
						<a role="menuitem" href="/feed" onclick={() => (menuOpen = false)}>Family feed <span class="mono">g f</span></a>
						<a role="menuitem" href="/journal" onclick={() => (menuOpen = false)}>Journal <span class="mono">g j</span></a>
						<a role="menuitem" href="/family" onclick={() => (menuOpen = false)}>Family & groups</a>
						<a role="menuitem" href="/account" onclick={() => (menuOpen = false)}>Account</a>
						{#if session.me.role === 'admin'}<a role="menuitem" href="/requests" onclick={() => (menuOpen = false)}>Access requests{#if waiting} <span class="badge mono">{waiting}</span>{/if}</a>
							<a role="menuitem" href="/content" onclick={() => (menuOpen = false)}>Add content</a>
							<a role="menuitem" href="/security" onclick={() => (menuOpen = false)}>Security log</a>
							<a role="menuitem" href="/backups" onclick={() => (menuOpen = false)}>Backups</a>{/if}
						<a role="menuitem" href="/guide" onclick={() => (menuOpen = false)}>Guide &amp; help <span class="mono">g h</span></a>
						{#if !install.installed}<button role="menuitem" onclick={() => { menuOpen = false; openInstall(); }}>Install app</button>{/if}
						<button role="menuitem" onclick={signOut}>Sign out</button>
					</div>
				{/if}
			</div>
		{/if}
	</header>

	<InstallHelp />
	<TrailChip />

	<div class="body">
		<Sidebar volumes={data.volumes} />
		<main class="main">
			{@render children()}
		</main>
	</div>

	<LessonBar />
	<StatusBar />
	<MobileNav />
</div>

<Peek />
<SuggestPopup />
<CommandPalette />
<ShortcutsHelp />
{/if}

<style>
	.shell { height: 100dvh; display: flex; flex-direction: column; }
	/* Installed on iPhone the app runs full screen, under the clock and battery.
	   env(safe-area-inset-*) is how much the phone covers (0 everywhere else),
	   so the bar grows by exactly that and its buttons stay tappable. */
	.top {
		display: flex;
		align-items: center;
		gap: 16px;
		padding: env(safe-area-inset-top) max(20px, env(safe-area-inset-right)) 0 max(20px, env(safe-area-inset-left));
		height: calc(56px + env(safe-area-inset-top));
		flex: 0 0 auto;
		border-bottom: 1px solid var(--border);
		background: var(--bg-raised);
	}
	.brand {
		display: flex;
		align-items: center;
		gap: 10px;
		color: var(--text);
		text-decoration: none;
		font-weight: 600;
		font-size: 15px;
		letter-spacing: 0.04em;
	}
	.crumbs {
		display: flex;
		gap: 8px;
		font-size: 13px;
		color: var(--text-faint);
		min-width: 0;
		overflow: hidden;
		white-space: nowrap;
	}
	.here { color: var(--text); }
	.grow { flex: 1; }
	.trigger {
		display: flex;
		align-items: center;
		gap: 10px;
		width: min(380px, 40vw);
		height: 40px;
		padding: 0 12px;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface);
		color: var(--text-faint);
		font: 14px var(--font-ui);
		text-align: left;
		cursor: pointer;
	}
	.trigger:hover { border-color: var(--border-strong); color: var(--text-muted); }
	.trigger .label { flex: 1; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
	.prompt { color: var(--accent); }
	.kbd { font-size: 12px; border: 1px solid var(--border-strong); border-radius: 4px; padding: 1px 6px; }
	.icon {
		all: unset;
		box-sizing: border-box;
		display: none;
		width: 40px;
		height: 40px;
		align-items: center;
		justify-content: center;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		color: var(--text-muted);
		cursor: pointer;
	}
	.icon.menu { display: inline-flex; width: 36px; height: 36px; }
	.icon.menu:hover { color: var(--text); border-color: var(--border-strong); }
	.account { position: relative; }
	.avatar {
		width: 36px;
		height: 36px;
		border-radius: 50%;
		border: 1px solid var(--accent-line);
		background: var(--accent-dim);
		color: var(--accent);
		font-size: 12px;
		font-weight: 700;
		cursor: pointer;
	}
	.avatar:hover { border-color: var(--accent); }
	.avatar { position: relative; }
	.avatar .dot { position: absolute; top: -1px; right: -1px; width: 10px; height: 10px; border-radius: 50%; background: var(--hl-promise); border: 2px solid var(--bg); }
	.badge { margin-left: 6px; padding: 1px 6px; border-radius: 8px; background: var(--hl-promise); color: var(--bg); font-size: 11px; }
	.acct-menu {
		position: absolute;
		right: 0;
		top: 44px;
		z-index: 50;
		width: 240px;
		background: var(--bg-raised);
		border: 1px solid var(--border-strong);
		border-radius: 8px;
		padding: 6px;
		box-shadow: 0 12px 32px #0008;
	}
	.acct-menu .who { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px 10px; border-bottom: 1px solid var(--border); margin-bottom: 4px; }
	.acct-menu .who span { font-size: 11px; color: var(--text-faint); }
	.acct-menu a, .acct-menu button {
		all: unset;
		box-sizing: border-box;
		display: flex;
		justify-content: space-between;
		width: 100%;
		padding: 8px 10px;
		border-radius: 4px;
		font-size: 14px;
		color: var(--text-muted);
		cursor: pointer;
	}
	.acct-menu a span { font-size: 11px; color: var(--text-faint); }
	.acct-menu a:hover, .acct-menu button:hover, .acct-menu a:focus-visible, .acct-menu button:focus-visible { background: var(--surface-hover); color: var(--text); }
	.body { flex: 1; display: flex; min-height: 0; }
	.main { flex: 1; min-width: 0; overflow-y: auto; }
	@media (max-width: 900px) {
		.top { padding-left: max(12px, env(safe-area-inset-left)); padding-right: max(12px, env(safe-area-inset-right)); gap: 12px; }
	}
	@media (max-width: 700px) {
		.trigger { display: none; }
		.icon.search { display: inline-flex; }
	}
	@media (max-width: 520px) {
		.crumbs { display: none; }
	}
</style>
