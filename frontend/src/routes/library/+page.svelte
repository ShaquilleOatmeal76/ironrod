<script>
	// The Library: everything imported, laid out for reading.
	//   - one search box that finds any talk, lesson, hymn or study-help entry by title
	//   - this week's Come Follow Me, with how far you've got
	//   - what you were reading lately (on this device)
	//   - a shelf per kind: lessons, conference, study helps, hymns, books
	// Importing lives on its own admin page now (/content).
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { tick } from 'svelte';
	import { api } from '#lib/api.js';
	import { reader } from '#lib/reader.svelte.js';
	import { isAdmin } from '#lib/session.svelte.js';
	import { recentChapters } from '#lib/commands.svelte.js';
	import QuickAdd from '#lib/components/QuickAdd.svelte';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	const KINDS = [
		['cfm', 'Come Follow Me'],
		['conference', 'Conference'],
		['help', 'Study helps'],
		['hymns', 'Hymns'],
		['book', 'Books'],
		['byu', 'BYU']
	];
	const COUNT = { cfm: 'lessons', conference: 'talks', help: 'entries', hymns: 'hymns', book: 'pages', byu: 'speeches' };

	let lib = $state(/** @type {any[]} */ ([]));
	let week = $state(/** @type {any} */ (null));
	let plan = $state(/** @type {any} */ (null));
	let loaded = $state(false);
	let toRead = $state(/** @type {any} */ (null));
	api.readingList().then((l) => (toRead = l), () => {});
	Promise.all([api.library(), api.cfmWeek().catch(() => null)]).then(async ([l, w]) => {
		lib = l;
		week = w;
		loaded = true;
		if (w) plan = await api.lessonPlan(w.id).catch(() => null);
	});

	const shelf = $derived(page.url.searchParams.get('k') ?? '');
	const cid = $derived(page.url.searchParams.get('c'));
	const groups = $derived(lib.filter((g) => g.collections.length));
	const present = $derived(KINDS.filter(([k]) => groups.some((g) => g.kind === k)));
	const shownGroups = $derived(shelf ? groups.filter((g) => g.kind === shelf) : groups);
	const empty = $derived(loaded && groups.length === 0);

	// what you opened lately (this device): chapters, talks, lessons, hymns
	const recent = $derived.by(() => {
		page.url.pathname;
		return recentChapters().slice(0, 6);
	});

	// --- search across the whole library -----------------------------------------
	let q = $state('');
	let found = $state(/** @type {any[]|null} */ (null));
	let timer = 0;
	$effect(() => {
		const query = q.trim();
		clearTimeout(timer);
		if (!query) {
			found = null;
			return;
		}
		timer = setTimeout(async () => {
			const r = await api.libraryFind(query).catch(() => []);
			if (q.trim() === query) found = r;
		}, 200);
	});

	// --- one collection (a conference, a manual, the hymnbook, ...) ----------------
	let coll = $state(/** @type {any} */ (null));
	let filter = $state('');
	$effect(() => {
		const id = cid;
		coll = null;
		filter = '';
		if (id)
			api.collection(id).then(async (c) => {
				coll = c;
				// a lesson manual opens at this week
				if (c.kind === 'cfm') {
					await tick();
					document.getElementById('this-week')?.scrollIntoView({ block: 'center' });
				}
			});
	});
	const today = new Date().toISOString().slice(0, 10);
	const docs = $derived.by(() => {
		if (!coll) return [];
		const f = filter.trim().toLowerCase();
		if (!f) return coll.docs;
		return coll.docs.filter((d) => `${d.title} ${d.author ?? ''} ${d.date_label ?? ''} ${d.reading ?? ''}`.toLowerCase().includes(f));
	});
	// study helps: grouped A–Z with a letter bar
	const letters = $derived(coll?.kind === 'help' ? [...new Set(docs.map((d) => initial(d.title)))] : []);
	function initial(t) {
		const c = (t ?? '').replace(/^[^A-Za-z0-9]+/, '').charAt(0).toUpperCase();
		return /[A-Z]/.test(c) ? c : '#';
	}
	function jump(letter) {
		document.getElementById(`L-${letter}`)?.scrollIntoView({ block: 'start', behavior: 'smooth' });
	}
	const isThisWeek = (d) => d.week_start && d.week_start <= today && today <= d.week_end;

	function setShelf(k) {
		const u = new URL(page.url.href);
		if (k) u.searchParams.set('k', k);
		else u.searchParams.delete('k');
		u.searchParams.delete('c');
		goto(u.pathname + u.search, { replace: true, reset: false });
	}
	const metaOf = (d) =>
		d.kind === 'cfm' ? (d.reading ?? '') : [d.author, d.kind === 'byu' ? d.date_label : null].filter(Boolean).join(' · ');
	const KIND_SHORT = { cfm: 'LESSON', conference: 'TALK', help: 'STUDY HELP', hymns: 'HYMN', book: 'BOOK', byu: 'SPEECH' };
</script>

<svelte:head><title>{coll ? coll.title : 'Library'} · Iron Rod</title></svelte:head>

<div class="wrap">
	{#if cid}
		<!-- ───────────── one collection ───────────── -->
		<a class="back mono" href={shelf ? `/library?k=${shelf}` : '/library'}>← library</a>
		{#if coll}
			<header class="chead">
				<span class="mono kick">{(KINDS.find(([k]) => k === coll.kind)?.[1] ?? '').toUpperCase()}</span>
				<h1>{coll.title}</h1>
				<span class="mono count">{coll.docs.length} {COUNT[coll.kind] ?? 'pages'}</span>
			</header>
			<label class="search sticky">
				<span class="sr-only">Filter</span><span class="mono prompt" aria-hidden="true">/</span>
				<input bind:value={filter} placeholder={coll.kind === 'hymns' ? 'number or title…' : coll.kind === 'cfm' ? 'week, title or scripture…' : 'filter by title or speaker…'} />
			</label>
			{#if letters.length > 4 && !filter}
				<nav class="az" aria-label="Jump to letter">
					{#each letters as l}<button class="mono" onclick={() => jump(l)}>{l}</button>{/each}
				</nav>
			{/if}
			<ol class="docs k-{coll.kind}">
				{#each docs as d, i (d.id)}
					{#if coll.kind === 'help' && !filter && (i === 0 || initial(docs[i - 1].title) !== initial(d.title))}
						<li class="letter mono" id="L-{initial(d.title)}">{initial(d.title)}</li>
					{/if}
					<li id={coll.kind === 'cfm' && isThisWeek(d) ? 'this-week' : undefined}>
						<a class="doc" class:now={coll.kind === 'cfm' && isThisWeek(d)} class:past={coll.kind === 'cfm' && d.week_end && d.week_end < today} href="/doc/{d.id}">
							{#if coll.kind === 'hymns'}
								<span class="num mono">{d.date_label?.replace('No. ', '') ?? ''}</span>
							{/if}
							<span class="body">
								{#if coll.kind === 'cfm'}<span class="mono date">{d.date_label}{#if isThisWeek(d)} · THIS WEEK{/if}</span>{:else if coll.kind === 'book' && d.date_label}<span class="mono date">{d.date_label}</span>{/if}
								<span class="title">{d.title}</span>
								{#if metaOf(d)}<span class="meta">{metaOf(d)}</span>{/if}
							</span>
						</a>
						{#if coll.kind !== 'cfm'}<QuickAdd docId={d.id} title={d.title} />{/if}
					</li>
				{:else}
					<li class="none mono">// nothing matches “{filter}”</li>
				{/each}
			</ol>
		{:else}
			<p class="mono dim">loading…</p>
		{/if}
	{:else}
		<!-- ───────────── the library ───────────── -->
		<header class="top">
			<h1>Library</h1>
			{#if isAdmin()}<a class="add mono" href="/content">+ add content</a>{/if}
		</header>

		<label class="search big">
			<span class="sr-only">Find in the library</span><span class="mono prompt" aria-hidden="true">/</span>
			<input bind:value={q} placeholder="find a talk, lesson, hymn or topic…" autocomplete="off" />
			{#if q}<button class="clear" aria-label="Clear" onclick={() => (q = '')}>×</button>{/if}
		</label>

		{#if found}
			<section aria-label="Results">
				<ol class="docs">
					{#each found as d (d.id)}
						<li>
							<a class="doc" href="/doc/{d.id}">
								<span class="body">
									<span class="mono date">{KIND_SHORT[d.kind] ?? ''} · {d.collection}{d.kind === 'hymns' || d.kind === 'cfm' ? ` · ${d.date_label}` : ''}</span>
									<span class="title">{d.title}</span>
									{#if metaOf(d)}<span class="meta">{metaOf(d)}</span>{/if}
								</span>
							</a>
							{#if d.kind !== 'cfm'}<QuickAdd docId={d.id} title={d.title} />{/if}
						</li>
					{:else}
						<li class="none mono">// nothing titled “{q}”. For words inside talks and scriptures, use search (⌘K / the magnifying glass)</li>
					{/each}
				</ol>
			</section>
		{:else}
			{#if present.length > 1}
				<div class="shelves-nav" role="tablist" aria-label="Shelves">
					<button role="tab" aria-selected={!shelf} class:on={!shelf} onclick={() => setShelf('')}>All</button>
					{#each present as [k, label]}
						<button role="tab" aria-selected={shelf === k} class:on={shelf === k} onclick={() => setShelf(k)}>{label}</button>
					{/each}
				</div>
			{/if}

			{#if week && (!shelf || shelf === 'cfm')}
				<a class="week" href="/doc/{week.id}">
					<span class="mono k">THIS WEEK · {week.date_label?.toUpperCase()}</span>
					<span class="title">{week.title}</span>
					{#if week.readings.length}
						<span class="chips">{#each week.readings as r}<span class="chip mono">{r.label}</span>{/each}</span>
					{/if}
					{#if plan}
						<span class="progress">
							<span class="bar"><span style="width:{plan.items.length ? (100 * plan.done) / plan.items.length : 0}%"></span></span>
							<span class="mono pn">{plan.done} of {plan.items.length} done · {plan.done ? 'continue' : 'start'} →</span>
						</span>
					{/if}
				</a>
			{/if}

			{#if toRead && !shelf}
				<a class="toread" href="/reading">
					<span class="mono k">READ THIS WEEK{#if toRead.this_week.length + toRead.done.length}{` · ${toRead.done.length} OF ${toRead.this_week.length + toRead.done.length} READ`}{/if}</span>
					{#if toRead.this_week.length}
						<span class="list">{#each toRead.this_week.slice(0, 3) as i (i.id)}<span class="row">○ {i.title}</span>{/each}{#if toRead.this_week.length > 3}<span class="row dim mono">+ {toRead.this_week.length - 3} more</span>{/if}</span>
					{:else}
						<span class="row dim">{toRead.done.length ? 'All read. Nice.' : 'Save talks and speeches to get to this week →'}</span>
					{/if}
					{#if toRead.later.length}<span class="mono later">{toRead.later.length} in Later</span>{/if}
				</a>
			{/if}

			{#if recent.length && !shelf}
				<section>
					<h2 class="mono">PICK UP WHERE YOU LEFT OFF</h2>
					<div class="row-scroll">
						{#each recent as r (r.href)}
							<a class="mini" href={r.href}><span class="mono k">{r.href.startsWith('/doc/') ? 'PAGE' : 'SCRIPTURE'}</span><span class="title">{r.label}</span></a>
						{/each}
					</div>
				</section>
			{/if}

			{#each shownGroups as g (g.kind)}
				<section>
					<h2 class="mono">{g.title.toUpperCase()}</h2>
					<div class="grid">
						{#each g.collections as c (c.id)}
							<a class="coll k-{g.kind}" href="/library?c={c.id}{shelf ? `&k=${shelf}` : ''}">
								<span class="title">{c.title}</span>
								<span class="mono meta">{c.docs} {COUNT[g.kind] ?? 'pages'}</span>
							</a>
						{/each}
					</div>
				</section>
			{/each}

			{#if empty}
				<div class="emptybox">
					<p>The library is empty so far.</p>
					{#if isAdmin()}
						<a class="go" href="/content">Add content</a>
						<p class="dim">General Conference, Come Follow Me, study helps, hymns, Church books.</p>
					{:else}
						<p class="dim">Ask whoever runs Iron Rod to add conference talks, Come Follow Me and the rest.</p>
					{/if}
				</div>
			{/if}
		{/if}
	{/if}
</div>

<style>
	.wrap { max-width: 900px; margin: 0 auto; padding: 32px 24px 80px; display: flex; flex-direction: column; gap: 18px; }
	@media (max-width: 700px) { .wrap { padding: 20px 14px 60px; gap: 14px; } }
	h1 { margin: 0; font-family: var(--font-scripture); font-weight: 600; font-size: 36px; }
	h2 { margin: 0 0 10px; font-size: 11px; letter-spacing: 0.14em; color: var(--text-faint); font-weight: 500; }
	.dim { color: var(--text-faint); font-size: 13px; }
	.top { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
	.add { font-size: 12px; text-decoration: none; border: 1px solid var(--accent-line); border-radius: 14px; padding: 5px 12px; color: var(--accent); }
	.add:hover { background: var(--accent-dim); }
	.back { font-size: 12px; text-decoration: none; }

	.search { display: flex; align-items: center; gap: 10px; height: 44px; padding: 0 8px 0 14px; border: 1px solid var(--border-strong); border-radius: var(--radius); background: var(--surface); }
	.search.big { height: 50px; }
	.search input { flex: 1; min-width: 0; background: none; border: 0; outline: none; color: var(--text); font: 16px var(--font-ui); }
	.search:focus-within { border-color: var(--accent-line); }
	.search.sticky { position: sticky; top: 0; z-index: 5; }
	.prompt { color: var(--accent); }
	.clear { border: 0; background: none; color: var(--text-faint); font-size: 22px; width: 36px; height: 36px; cursor: pointer; }

	.shelves-nav { display: flex; gap: 6px; overflow-x: auto; scrollbar-width: none; margin: -4px 0; padding: 2px 0; }
	.shelves-nav::-webkit-scrollbar { display: none; }
	.shelves-nav button { flex: 0 0 auto; height: 34px; padding: 0 14px; border-radius: 17px; border: 1px solid var(--border); background: none; color: var(--text-muted); font-size: 13px; cursor: pointer; }
	.shelves-nav button.on { border-color: var(--accent-line); background: var(--accent-dim); color: var(--accent); }

	.week { display: flex; flex-direction: column; gap: 8px; padding: 18px; border-radius: 12px; border: 1px solid var(--accent-line); background: var(--accent-dim); text-decoration: none; }
	.week .k { font-size: 11px; letter-spacing: 0.1em; color: var(--accent); }
	.week .title { font-family: var(--font-scripture); font-size: 22px; color: var(--text); }
	.chips { display: flex; flex-wrap: wrap; gap: 6px; }
	.chip { font-size: 12px; color: var(--hl-doctrine); border: 1px solid #2b3b66; border-radius: 4px; padding: 3px 8px; }
	.progress { display: flex; align-items: center; gap: 10px; }
	.progress .bar { flex: 1; height: 4px; border-radius: 2px; background: var(--border); overflow: hidden; }
	.progress .bar span { display: block; height: 100%; background: var(--accent); }
	.pn { font-size: 11px; color: var(--accent); white-space: nowrap; }

	.toread { display: flex; flex-direction: column; gap: 8px; padding: 14px 18px; border-radius: 12px; border: 1px solid var(--border-strong); background: var(--surface); text-decoration: none; }
	.toread:hover { border-color: var(--accent-line); }
	.toread .k { font-size: 11px; letter-spacing: 0.1em; color: var(--accent); }
	.toread .list { display: flex; flex-direction: column; gap: 3px; }
	.toread .row { color: var(--text-soft); font-size: 15px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.toread .dim { color: var(--text-faint); font-size: 13px; }
	.toread .later { font-size: 11px; color: var(--text-faint); }
	.row-scroll { display: flex; gap: 8px; overflow-x: auto; scrollbar-width: thin; padding-bottom: 4px; }
	.mini { flex: 0 0 auto; max-width: 240px; padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); text-decoration: none; }
	.mini .k { display: block; font-size: 10px; letter-spacing: 0.1em; color: var(--text-faint); margin-bottom: 3px; }
	.mini:hover { background: var(--surface-hover); }
	.mini .title { color: var(--text); font-size: 14px; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }

	.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
	@media (max-width: 700px) { .grid { grid-template-columns: 1fr 1fr; gap: 8px; } }
	.coll { display: flex; flex-direction: column; justify-content: space-between; gap: 8px; min-height: 76px; padding: 14px 16px; border-radius: 10px; border: 1px solid var(--border); background: var(--surface); text-decoration: none; border-left: 3px solid var(--c, var(--border-strong)); }
	.coll:hover { background: var(--surface-hover); }
	.coll .title { color: var(--text); font-size: 15px; line-height: 1.3; }
	.coll .meta { font-size: 11px; color: var(--text-faint); }
	.k-conference { --c: var(--hl-question); }
	.k-cfm { --c: var(--accent); }
	.k-byu { --c: var(--hl-doctrine); }
	.k-help { --c: var(--pal-sky, #6fc3f0); }
	.k-hymns { --c: var(--pal-pink, #e56fb0); }
	.k-book { --c: var(--pal-orange, #e8964a); }

	.chead { display: flex; flex-direction: column; gap: 4px; }
	.kick { font-size: 11px; letter-spacing: 0.14em; color: var(--accent); }
	.count { font-size: 12px; color: var(--text-faint); }
	.az { display: flex; flex-wrap: wrap; gap: 2px; }
	.az button { width: 30px; height: 30px; border: 0; border-radius: 6px; background: none; color: var(--text-muted); font-size: 12px; cursor: pointer; }
	.az button:hover { background: var(--surface-hover); color: var(--accent); }

	.docs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
	.docs > li:not(.letter):not(.none) { display: flex; align-items: center; gap: 8px; }
	.docs > li > .doc { flex: 1; min-width: 0; }
	.doc { display: flex; align-items: center; gap: 14px; padding: 12px 14px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); text-decoration: none; }
	.doc:hover { background: var(--surface-hover); border-color: var(--border-strong); }
	.doc .body { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
	.doc .date { font-size: 11px; color: var(--accent); letter-spacing: 0.04em; }
	.doc .title { color: var(--text); font-family: var(--font-scripture); font-size: 17px; }
	.doc .meta { color: var(--text-faint); font-size: 13px; }
	.doc .num { flex: 0 0 38px; text-align: right; font-size: 15px; color: var(--text-faint); }
	.doc.now { border-color: var(--accent-line); background: var(--accent-dim); }
	.doc.past .title { color: var(--text-muted); }
	.k-help .doc { padding: 9px 14px; }
	.k-help .doc .title { font-size: 16px; }
	.letter { font-size: 12px; color: var(--accent); padding: 12px 4px 2px; scroll-margin-top: 60px; }
	.none { font-size: 12px; color: var(--text-faint); padding: 10px 4px; }

	.emptybox { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; padding: 22px; border: 1px dashed var(--border-strong); border-radius: 12px; }
	.emptybox p { margin: 0; color: var(--text-soft); }
	.go { height: 40px; padding: 0 18px; display: inline-flex; align-items: center; border-radius: var(--radius); background: var(--accent); color: var(--accent-ink); font-weight: 600; text-decoration: none; }
</style>
