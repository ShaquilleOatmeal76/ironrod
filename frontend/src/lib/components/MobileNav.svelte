<script>
	import { page } from '$app/state';
	import { chapterHref } from '#lib/api.js';
	import { lastRead } from '#lib/reader.svelte.js';
	import { openPalette } from '#lib/commands.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import { install, openInstall } from '#lib/reader.svelte.js';

	// Bottom tab bar on phones (replaces the status bar there).
	// The four places people go every day, plus "More" for everything else.
	const readHref = $derived.by(() => {
		page.url.pathname; // recompute after navigating
		const l = lastRead();
		return chapterHref(l.volume, l.book, l.chapter);
	});
	const at = (p) => page.url.pathname.startsWith(p);

	const MORE = [
		{ href: '/notes', label: 'Notes', icon: 'M6 3h9l4 4v14H6z M9 12h7M9 16h5' },
		{ href: '/highlights', label: 'Highlights', icon: 'M4 20h6 M14.5 4.5l5 5L10 19H5v-5z' },
		{ href: '/reading', label: 'Read this week', icon: 'M9 11l3 3 8-8 M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9' },
		{ href: '/library', label: 'Library', icon: 'M4 5h5v14H4z M10 5h4v14h-4z M15.5 5.5l3.8-1 3 13.5-3.8 1z', also: ['/doc'] },
		{ href: '/split', label: 'Split view', icon: 'M4 5h16v14H4z M12 5v14' },
		{ href: '/graph', label: 'Graph', icon: 'M6 7a2 2 0 1 0 0-.1z M18 6a2 2 0 1 0 0-.1z M12 18a2 2 0 1 0 0-.1z M7.5 8l3.5 8.5 M16.5 7.5l-3.5 9 M8 6.5h8' },
		{ href: '/family', label: 'Family & groups', icon: 'M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6 M16 5.5a3 3 0 0 1 0 5.5 M18 14.5c1.8.8 3 2.8 3 5' },
		{ href: '/account', label: 'Account', icon: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4 21c0-4.4 3.6-8 8-8s8 3.6 8 8' },
		{ href: '/guide', label: 'Guide & help', icon: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7 M12 17h.01' }
	];
	const ADMIN = [
		{ href: '/requests', label: 'Access requests', icon: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M19 8v6 M22 11h-6' },
		{ href: '/content', label: 'Add content', icon: 'M12 5v14 M5 12h14 M4 4h16v16H4z' },
		{ href: '/security', label: 'Security log', icon: 'M12 3l8 3v6c0 4.5-3.4 8.4-8 9-4.6-.6-8-4.5-8-9V6z M9 12l2 2 4-4' },
		{ href: '/backups', label: 'Backups', icon: 'M4 7c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3z M4 7v10c0 1.7 3.6 3 8 3s8-1.3 8-3V7 M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3' }
	];
	const items = $derived(session.me?.role === 'admin' ? [...MORE, ...ADMIN] : MORE);
	const inMore = $derived(items.some((i) => at(i.href) || i.also?.some(at)));

	let open = $state(false);
	// close the sheet whenever the page changes
	$effect(() => {
		page.url.pathname;
		open = false;
	});

	function search() {
		open = false;
		openPalette();
	}
</script>

<svelte:window onkeydown={(e) => { if (open && e.key === 'Escape') open = false; }} />

{#if open}
	<button class="scrim" aria-label="Close menu" onclick={() => (open = false)}></button>
	<div class="sheet" role="dialog" aria-modal="true" aria-label="More places" id="more-sheet">
		<div class="grab" aria-hidden="true"></div>
		<div class="grid">
			{#each items as i (i.href)}
				<a href={i.href} aria-current={at(i.href) || i.also?.some(at) ? 'page' : undefined}>
					<svg viewBox="0 0 24 24" aria-hidden="true"><path d={i.icon} /></svg>
					<span>{i.label}</span>
				</a>
			{/each}
			<button onclick={search}>
				<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
				<span>Search</span>
			</button>
			{#if !install.installed}
				<button onclick={() => { open = false; openInstall(); }}>
					<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M5 21h14" /></svg>
					<span>Install app</span>
				</button>
			{/if}
		</div>
	</div>
{/if}

<nav class="tabs" aria-label="Main">
	<a href={readHref} aria-current={at('/read') ? 'page' : undefined}>
		<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 6c-2-1.5-5-2-8-1.5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5v-13c-3-.5-6 0-8 1.5zM12 6v13" /></svg>Read
	</a>
	<a href="/plans" aria-current={at('/plans') ? 'page' : undefined}>
		<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8" /><path d="M12 7v5l3 2" /></svg>Plans
	</a>
	<a href="/feed" aria-current={at('/feed') ? 'page' : undefined}>
		<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h10" /><circle cx="19" cy="18" r="1.5" /></svg>Feed
	</a>
	<a href="/journal" aria-current={at('/journal') ? 'page' : undefined}>
		<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h11a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6z M6 3v18 M9 3v18 M12 8h4" /></svg>Journal
	</a>
	<button class:current={inMore && !open} class:open aria-expanded={open} aria-controls="more-sheet" onclick={() => (open = !open)}>
		<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.3" /><circle cx="12" cy="12" r="1.3" /><circle cx="19" cy="12" r="1.3" /></svg>More
	</button>
</nav>

<style>
	.tabs { display: none; }
	@media (max-width: 900px) {
		.tabs {
			display: grid;
			grid-template-columns: repeat(5, minmax(0, 1fr));
			flex: 0 0 auto;
			padding: 6px 6px calc(6px + env(safe-area-inset-bottom));
			border-top: 1px solid var(--border);
			background: var(--bg-raised);
			position: relative;
			z-index: 41;
		}
	}
	.tabs a, .tabs button {
		all: unset;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 3px;
		min-height: 48px;
		justify-content: center;
		border-radius: 8px;
		font-size: 11px;
		color: var(--text-faint);
		cursor: pointer;
		-webkit-tap-highlight-color: transparent;
	}
	.tabs a:focus-visible, .tabs button:focus-visible, .grid a:focus-visible, .grid button:focus-visible { outline: 2px solid var(--accent); }
	.tabs [aria-current='page'], .tabs .current { color: var(--accent); font-weight: 600; }
	.tabs .open { color: var(--text); }
	svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }

	.scrim {
		all: unset;
		position: fixed;
		inset: 0;
		background: #0008;
		z-index: 39;
		animation: fade 0.15s ease-out;
	}
	.sheet {
		position: fixed;
		left: 0;
		right: 0;
		bottom: calc(61px + env(safe-area-inset-bottom));
		z-index: 40;
		background: var(--bg-raised);
		border: 1px solid var(--border);
		border-bottom: 0;
		border-radius: 16px 16px 0 0;
		padding: 8px 12px 14px;
		animation: up 0.18s ease-out;
		max-height: 70dvh;
		overflow-y: auto;
	}
	.grab { width: 36px; height: 4px; border-radius: 2px; background: var(--border-strong); margin: 0 auto 10px; }
	.grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
	.grid a, .grid button {
		all: unset;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 6px;
		min-height: 76px;
		padding: 6px 4px;
		border-radius: 12px;
		background: var(--surface);
		border: 1px solid var(--border);
		color: var(--text-soft);
		font-size: 12px;
		text-align: center;
		cursor: pointer;
		-webkit-tap-highlight-color: transparent;
	}
	.grid a:active, .grid button:active { background: var(--surface-hover); }
	.grid [aria-current='page'] { color: var(--accent); border-color: var(--accent-line); background: var(--accent-dim); }
	@media (min-width: 901px) { .scrim, .sheet { display: none; } }
	@keyframes up { from { transform: translateY(16px); opacity: 0; } }
	@keyframes fade { from { opacity: 0; } }
	@media (prefers-reduced-motion: reduce) { .sheet, .scrim { animation: none; } }
</style>
