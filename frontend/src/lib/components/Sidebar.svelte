<script>
	import { chapterHref } from '#lib/api.js';
	import { reader, install, promptInstall } from '#lib/reader.svelte.js';
	import { page } from '$app/state';
	import { session, isAdmin } from '#lib/session.svelte.js';
	import { setPrefs } from '#lib/prefs.svelte.js';
	import { sortable, moved } from '#lib/sortable.js';

	/** @type {{ volumes: any[] }} */
	let { volumes } = $props();

	// Which volume/book is expanded in the table of contents.
	let openVolume = $state(/** @type {string|null} */ (null));
	let openBook = $state(/** @type {string|null} */ (null));
	let filter = $state('');

	// Follow along with whatever is being read.
	$effect(() => {
		if (reader.current) {
			openVolume = reader.current.volume;
			openBook = reader.current.book;
		}
	});

	const filtered = $derived(
		filter.trim()
			? volumes
					.map((v) => ({
						...v,
						books: v.books.filter((b) =>
							b.title.toLowerCase().includes(filter.trim().toLowerCase())
						)
					}))
					.filter((v) => v.books.length)
			: volumes
	);

	function chapters(n) {
		return Array.from({ length: n }, (_, i) => i + 1);
	}

	function close() {
		reader.sidebarOpen = false;
	}

	// ---- layout: sections and items, in each person's order ----
	const ITEMS = {
		'h:study': { header: 'STUDY' },
		'h:mine': { header: 'MINE' },
		'h:family': { header: 'FAMILY' },
		plans: { href: '/plans', label: 'Today’s reading', keys: 'g p' },
		scriptures: { label: 'Scriptures' },
		library: { href: '/library', label: 'Talks & lessons', keys: 'g t' },
		split: { href: '/split', label: 'Split view', keys: 'g v' },
		notes: { href: '/notes', label: 'All notes', keys: 'g n' },
		highlights: { href: '/highlights', label: 'Highlights', keys: 'g m' },
		journal: { href: '/journal', label: 'Journal', keys: 'g j' },
		graph: { href: '/graph', label: 'Graph', keys: 'g g' },
		feed: { href: '/feed', label: 'Family feed', keys: 'g f' },
		search: { href: '/search', label: 'Search page', keys: 'g s' },
		guide: { href: '/guide', label: 'Guide & help', keys: 'g h' },
		security: { href: '/security', label: 'Security log', admin: true }
	};
	const DEFAULT_ORDER = ['h:study', 'plans', 'scriptures', 'library', 'split', 'h:mine', 'notes', 'highlights', 'journal', 'graph', 'h:family', 'feed', 'search', 'guide', 'security'];
	const DEFAULT_HIDDEN = ['search', 'guide', 'security'];

	const saved = $derived(session.me?.prefs?.sidebar ?? null);
	const order = $derived.by(() => {
		const base = (saved?.order ?? []).filter((id) => ITEMS[id]);
		// items added in a later version go right after their neighbor from the default layout
		DEFAULT_ORDER.forEach((id, i) => {
			if (base.includes(id)) return;
			const before = DEFAULT_ORDER.slice(0, i).reverse().find((x) => base.includes(x));
			base.splice(before ? base.indexOf(before) + 1 : base.length, 0, id);
		});
		return base.filter((id) => !ITEMS[id].admin || isAdmin());
	});
	const hidden = $derived(new Set(saved ? saved.hidden : DEFAULT_HIDDEN));
	const volOrder = $derived.by(() => {
		const slugs = volumes.map((v) => v.slug);
		const mine = (saved?.volumes ?? []).filter((s) => slugs.includes(s));
		return [...mine, ...slugs.filter((s) => !mine.includes(s))];
	});
	const hiddenVols = $derived(new Set(saved?.hidden_volumes ?? []));
	const volBySlug = $derived(Object.fromEntries(volumes.map((v) => [v.slug, v])));

	// what to draw: hidden items dropped, and a section heading only if something's under it
	const rows = $derived.by(() => {
		const out = [];
		let pending = null;
		for (const id of order) {
			if (ITEMS[id].header) pending = id;
			else if (!hidden.has(id)) {
				if (pending) out.push(pending), (pending = null);
				out.push(id);
			}
		}
		return out;
	});
	const shownVolumes = $derived(volOrder.filter((s) => !hiddenVols.has(s)).map((s) => volBySlug[s]).filter(Boolean));

	// ---- customizing ----
	let editing = $state(false);
	let draft = $state(/** @type {string[]} */ ([]));
	let draftHidden = $state(/** @type {string[]} */ ([]));
	let draftVols = $state(/** @type {string[]} */ ([]));
	let draftHiddenVols = $state(/** @type {string[]} */ ([]));

	function startEdit() {
		draft = [...order];
		draftHidden = [...hidden];
		draftVols = [...volOrder];
		draftHiddenVols = [...hiddenVols];
		editing = true;
	}
	function save() {
		setPrefs({ sidebar: { order: draft, hidden: draftHidden, volumes: draftVols, hidden_volumes: draftHiddenVols } });
	}
	const toggle = (list, id) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
	function nudge(i, d) {
		const j = i + d;
		if (j < 0 || j >= draft.length) return;
		draft = moved(draft, i, j);
		save();
	}
	function nudgeVol(i, d) {
		const j = i + d;
		if (j < 0 || j >= draftVols.length) return;
		draftVols = moved(draftVols, i, j);
		save();
	}
	function resetLayout() {
		draft = [...DEFAULT_ORDER].filter((id) => !ITEMS[id].admin || isAdmin());
		draftHidden = [...DEFAULT_HIDDEN];
		draftVols = volumes.map((v) => v.slug);
		draftHiddenVols = [];
		save();
	}

</script>

<aside class="sidebar" class:open={reader.sidebarOpen} class:collapsed={reader.sidebarCollapsed} aria-label="Library">
	{#if editing}
		<div class="edit-head">
			<span class="mono label">CUSTOMIZE</span>
			<button class="done mono" onclick={() => (editing = false)}>done</button>
		</div>
		<p class="edit-help">Drag <span class="mono">⋮⋮</span> or use ↑ ↓ to reorder. Tap 👁 to hide or show. Saved to your account.</p>
		<ul class="edit" use:sortable={{ onmove: (a, b) => (draft = moved(draft, a, b)), ondone: save }}>
			{#each draft as id, i (id)}
				{@const it = ITEMS[id]}
				<li data-sort-index={i} class:hdr={!!it.header} class:off={draftHidden.includes(id)}>
					<span class="handle" data-sort-handle aria-hidden="true">⋮⋮</span>
					<span class="grow" class:mono={!!it.header}>{it.header ?? it.label}</span>
					{#if !it.header}
						<button class="eye" aria-label="{draftHidden.includes(id) ? 'Show' : 'Hide'} {it.label}" aria-pressed={!draftHidden.includes(id)}
							onclick={() => { draftHidden = toggle(draftHidden, id); save(); }}>{draftHidden.includes(id) ? '◌' : '👁'}</button>
					{/if}
					<button class="arrow" aria-label="Move {it.header ?? it.label} up" disabled={i === 0} onclick={() => nudge(i, -1)}>↑</button>
					<button class="arrow" aria-label="Move {it.header ?? it.label} down" disabled={i === draft.length - 1} onclick={() => nudge(i, 1)}>↓</button>
				</li>
				{#if id === 'scriptures' && !draftHidden.includes('scriptures')}
					<li class="sub">
						<ul class="edit vols" use:sortable={{ onmove: (a, b) => (draftVols = moved(draftVols, a, b)), ondone: save }}>
							{#each draftVols as slug, vi (slug)}
								<li data-sort-index={vi} class:off={draftHiddenVols.includes(slug)}>
									<span class="handle" data-sort-handle aria-hidden="true">⋮⋮</span>
									<span class="grow">{volBySlug[slug]?.title}</span>
									<button class="eye" aria-label="{draftHiddenVols.includes(slug) ? 'Show' : 'Hide'} {volBySlug[slug]?.title}"
										aria-pressed={!draftHiddenVols.includes(slug)}
										onclick={() => { draftHiddenVols = toggle(draftHiddenVols, slug); save(); }}>{draftHiddenVols.includes(slug) ? '◌' : '👁'}</button>
									<button class="arrow" aria-label="Move {volBySlug[slug]?.title} up" disabled={vi === 0} onclick={() => nudgeVol(vi, -1)}>↑</button>
									<button class="arrow" aria-label="Move {volBySlug[slug]?.title} down" disabled={vi === draftVols.length - 1} onclick={() => nudgeVol(vi, 1)}>↓</button>
								</li>
							{/each}
						</ul>
					</li>
				{/if}
			{/each}
		</ul>
		<button class="reset mono" onclick={resetLayout}>reset to default layout</button>
	{:else}
		{#each rows as id (id)}
			{@const it = ITEMS[id]}
			{#if it.header}
				<div class="label mono section">{it.header}</div>
			{:else if id === 'scriptures'}
				<label class="filter">
					<span class="sr-only">Filter books</span>
					<span class="mono prompt" aria-hidden="true">/</span>
					<input type="search" placeholder="filter books…" bind:value={filter} />
				</label>
				<nav aria-label="Scriptures">
					{#each filter.trim() ? filtered.filter((v) => !hiddenVols.has(v.slug)) : shownVolumes as v (v.slug)}
						{@const vOpen = openVolume === v.slug || !!filter.trim()}
						<button
							class="volume"
							class:active={reader.current?.volume === v.slug}
							aria-expanded={vOpen}
							onclick={() => (openVolume = openVolume === v.slug ? null : v.slug)}
						>
							<span class="dot" aria-hidden="true"></span>
							<span class="grow">{v.title}</span>
							<span class="mono faint">{v.short_title}</span>
						</button>

						{#if vOpen}
							<ul class="books">
								{#each v.books as b (b.slug)}
									{@const isCurrent = reader.current?.volume === v.slug && reader.current?.book === b.slug}
									<li>
										{#if b.chapters === 1}
											<a class="book" class:current={isCurrent} href={chapterHref(v.slug, b.slug, 1)} onclick={close}>{b.title}</a>
										{:else}
											<button class="book" class:current={isCurrent} aria-expanded={openBook === b.slug}
												onclick={() => (openBook = openBook === b.slug ? null : b.slug)}>
												<span class="grow">{b.title}</span>
												<span class="mono faint">{b.chapters}</span>
											</button>
											{#if openBook === b.slug}
												<div class="chapters">
													{#each chapters(b.chapters) as n}
														<a class="mono chap" class:current={isCurrent && reader.current?.chapter === n}
															href={chapterHref(v.slug, b.slug, n)} onclick={close}>{n}</a>
													{/each}
												</div>
											{/if}
										{/if}
									</li>
								{/each}
							</ul>
						{/if}
					{/each}
				</nav>
			{:else}
				<a class="volume notes-link" class:active={page.url.pathname === it.href} href={it.href} onclick={close}>
					<span class="dot" aria-hidden="true"></span>
					<span class="grow">{it.label}</span>
					{#if it.keys}<span class="mono faint">{it.keys}</span>{/if}
				</a>
			{/if}
		{/each}
		<button class="customize mono" onclick={startEdit}>⚙ customize sidebar</button>
	{/if}

	{#if install.prompt}
		<button class="install" onclick={promptInstall}>
			<span class="mono">↓</span> Install Iron Rod app
		</button>
	{:else if install.ios}
		<p class="install-hint">On iPhone: tap <b>Share</b>, then <b>Add to Home Screen</b> to install Iron Rod.</p>
	{/if}
</aside>

{#if reader.sidebarOpen}
	<button class="scrim" aria-label="Close library" onclick={close}></button>
{/if}

<style>
	.sidebar {
		width: 260px;
		flex: 0 0 260px;
		border-right: 1px solid var(--border);
		background: var(--bg-raised);
		overflow-y: auto;
		padding: 16px 12px 24px;
	}
	.filter {
		display: flex;
		align-items: center;
		gap: 8px;
		height: 38px;
		padding: 0 10px;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface);
	}
	.filter input {
		flex: 1;
		min-width: 0;
		background: none;
		border: 0;
		outline: none;
		color: var(--text);
		font: 14px var(--font-ui);
	}
	.prompt { color: var(--accent); }
	.label {
		font-size: 11px;
		letter-spacing: 0.12em;
		color: var(--text-faint);
		padding: 0 10px 8px;
	}
	button { all: unset; box-sizing: border-box; cursor: pointer; }
	.volume {
		display: flex;
		align-items: center;
		gap: 10px;
		width: 100%;
		padding: 9px 10px;
		border-radius: var(--radius);
		font-size: 14px;
		color: var(--text-muted);
	}
	.notes-link { text-decoration: none; }
	.section { margin-top: 18px; }
	.section:first-child { margin-top: 0; }
	.filter { margin: 2px 0 6px; }
	.customize { display: block; margin: 22px 0 0 10px; font-size: 11px; color: var(--text-faint); }
	.customize:hover { color: var(--accent); }
	.edit-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
	.edit-head .label { padding-bottom: 0; }
	.done { font-size: 12px; color: var(--accent); padding: 4px 10px; border: 1px solid var(--accent-line); border-radius: 12px; }
	.edit-help { font-size: 12px; color: var(--text-faint); line-height: 1.5; margin: 0 4px 10px; }
	.edit { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 3px; }
	.edit li { display: flex; align-items: center; gap: 6px; padding: 5px 6px; border-radius: 6px; background: var(--surface); border: 1px solid var(--border); font-size: 13px; color: var(--text-soft); }
	.edit li.hdr { background: transparent; border-style: dashed; color: var(--text-faint); font-size: 11px; letter-spacing: 0.1em; margin-top: 8px; }
	.edit li.off .grow { opacity: 0.45; text-decoration: line-through; }
	.edit li.sub { background: none; border: 0; padding: 0 0 4px 18px; display: block; }
	.edit li:global(.sorting) { border-color: var(--accent-line); box-shadow: 0 6px 18px #0009; }
	.handle { cursor: grab; color: var(--text-faint); padding: 2px; touch-action: none; user-select: none; letter-spacing: -2px; }
	.eye, .arrow { width: 26px; height: 26px; display: inline-flex; align-items: center; justify-content: center; border-radius: 5px; color: var(--text-muted); font-size: 12px; }
	.eye:hover, .arrow:hover:not(:disabled) { background: var(--surface-hover); color: var(--text); }
	.arrow:disabled { opacity: 0.25; cursor: default; }
	.reset { display: block; margin: 14px 0 0 6px; font-size: 11px; color: var(--text-faint); }
	.reset:hover { color: var(--accent); }
	.volume:hover, .book:hover { background: var(--surface-hover); }
	.volume.active { color: var(--text); }
	.dot { width: 6px; height: 6px; border-radius: 1px; background: var(--border-strong); }
	.volume.active .dot { background: var(--accent); }
	.grow { flex: 1; }
	.faint { color: var(--text-faint); font-size: 11px; }
	.books { list-style: none; margin: 2px 0 8px; padding: 0 0 0 16px; }
	.book {
		display: flex;
		align-items: center;
		width: 100%;
		padding: 7px 10px;
		border-radius: var(--radius);
		font-size: 13px;
		color: var(--text-muted);
		text-decoration: none;
	}
	.book.current { color: var(--accent); }
	.chapters {
		display: grid;
		grid-template-columns: repeat(6, minmax(0, 1fr));
		gap: 4px;
		padding: 6px 4px 10px 10px;
	}
	.chap {
		display: flex;
		align-items: center;
		justify-content: center;
		height: 32px;
		border: 1px solid var(--border);
		border-radius: 4px;
		font-size: 12px;
		color: var(--text-muted);
		text-decoration: none;
	}
	.chap:hover { border-color: var(--border-strong); color: var(--text); }
	.chap.current { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	.install {
		display: flex; align-items: center; gap: 8px; width: 100%; margin-top: 18px; padding: 10px 12px;
		border: 1px solid var(--accent-line); border-radius: var(--radius); background: var(--accent-dim);
		color: var(--accent); font-size: 13px; font-weight: 600;
	}
	.install-hint { margin: 18px 4px 0; font-size: 12px; line-height: 1.5; color: var(--text-faint); }
	.install-hint b { color: var(--text-muted); font-weight: 600; }
	.scrim { display: none; }

	@media (min-width: 901px) {
		.sidebar.collapsed { display: none; }
	}
	@media (max-width: 900px) {
		.sidebar {
			position: fixed;
			top: 0;
			bottom: 0;
			left: 0;
			z-index: 30;
			width: 300px;
			transform: translateX(-100%);
			transition: transform 0.2s ease;
		}
		.sidebar.open { transform: none; }
		.scrim {
			display: block;
			position: fixed;
			inset: 0;
			z-index: 20;
			background: rgba(5, 7, 10, 0.6);
		}
	}
</style>
