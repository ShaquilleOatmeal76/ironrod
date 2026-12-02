<script>
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, refHref, paraHref } from '#lib/api.js';
	import { reader } from '#lib/reader.svelte.js';
	import { labels, labelById, paint, loadLabels } from '#lib/highlights.svelte.js';
	import { ago } from '#lib/time.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	// filters live in the address, so a filtered view can be bookmarked or shared with yourself
	const params = $derived(page.url.searchParams);
	const labelId = $derived(params.get('label') ? Number(params.get('label')) : null);
	const volume = $derived(params.get('volume') ?? '');
	const book = $derived(params.get('book') ?? '');
	const source = $derived(params.get('source') ?? 'all');
	const sort = $derived(params.get('sort') ?? 'canon');
	let q = $state(page.url.searchParams.get('q') ?? '');

	let items = $state(/** @type {any[]} */ ([]));
	let total = $state(0);
	let next = $state(/** @type {number|null} */ (null));
	let facets = $state(/** @type {any} */ ({ volumes: [], books: [], talks: 0 }));
	let loading = $state(true);
	let error = $state('');
	let timer;

	function setParam(changes) {
		const url = new URL(page.url.href);
		for (const [k, v] of Object.entries(changes)) {
			if (v === null || v === '' || v === undefined) url.searchParams.delete(k);
			else url.searchParams.set(k, String(v));
		}
		goto(url, { replace: true, reset: false });
	}

	async function load(more = false) {
		loading = true;
		error = '';
		try {
			const r = await api.myHighlights({
				label_id: labelId, volume, book, source, sort, q: q.trim(), limit: 100, offset: more ? next : 0
			});
			items = more ? [...items, ...r.items] : r.items;
			total = r.total;
			next = r.next;
			facets = r.facets;
		} catch (e) {
			error = e.message;
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		// re-query whenever a filter changes (words wait a moment while you type)
		labelId; volume; book; source; sort; q;
		clearTimeout(timer);
		timer = setTimeout(() => load(), 200);
	});

	// group by book (or "Talks & lessons") when in scripture order
	const groups = $derived.by(() => {
		if (sort !== 'canon') return [{ title: null, items }];
		const out = [];
		for (const it of items) {
			const title = it.kind === 'verse' ? it.book_title : 'Talks & lessons';
			if (!out.length || out[out.length - 1].title !== title) out.push({ title, items: [] });
			out[out.length - 1].items.push(it);
		}
		return out;
	});

	async function relabel(it, newId) {
		const id = newId === '' ? null : Number(newId);
		try {
			if (it.kind === 'verse' && it.words) await api.highlightWords(it.ref.start_verse_id, it.start_offset, it.ref.end_verse_id, it.end_offset, id);
			else if (it.kind === 'verse') await api.setHighlight(it.ref.start_verse_id, it.ref.end_verse_id, id);
			else await api.setParaHighlight(it.para.para_id, id);
			await Promise.all([load(), loadLabels()]);
		} catch (e) {
			error = e.message;
		}
	}

	let confirming = $state(/** @type {string|null} */ (null));
	function remove(it) {
		if (confirming !== it.key) {
			confirming = it.key;
			setTimeout(() => confirming === it.key && (confirming = null), 3000);
			return;
		}
		confirming = null;
		relabel(it, '');
	}

	let copied = $state(false);
	async function copyList() {
		const lines = items.map((it) => {
			const name = labelById(it.label_id)?.name ?? '';
			return it.kind === 'verse'
				? `${it.ref.label} [${name}]\n“${it.words ?? it.ref.text}”`
				: `${it.para.label} [${name}]\n“${it.para.text}”`;
		});
		try {
			await navigator.clipboard.writeText(lines.join('\n\n'));
			copied = true;
			setTimeout(() => (copied = false), 2000);
		} catch {
			error = 'Copying isn’t allowed here';
		}
	}

	const activeLabel = $derived(labelId ? labelById(labelId) : null);
	const allCount = $derived(labels.list.reduce((n, l) => n + l.count, 0));
</script>

<svelte:head><title>Highlights · Iron Rod</title></svelte:head>

<div class="wrap">
	<header class="top">
		<h1>Highlights</h1>
		<span class="count mono">{loading && !items.length ? '…' : `${total} ${total === 1 ? 'highlight' : 'highlights'}`}</span>
		<span class="grow"></span>
		<button class="ghostbtn mono" disabled={!items.length} onclick={copyList}>{copied ? 'copied ✓' : 'copy list'}</button>
		<a class="ghostbtn mono" href="/account#labels">edit labels</a>
	</header>

	<div class="chips" role="radiogroup" aria-label="Label">
		<button class="chip" class:on={!labelId} role="radio" aria-checked={!labelId} onclick={() => setParam({ label: null })}>
			All <span class="n mono">{allCount}</span>
		</button>
		{#each labels.list as l (l.id)}
			<button class="chip" class:on={labelId === l.id} style="--c:{paint(l.color)}" role="radio" aria-checked={labelId === l.id}
				onclick={() => setParam({ label: labelId === l.id ? null : l.id })}>
				<span class="sw" aria-hidden="true"></span>{l.name} <span class="n mono">{l.count}</span>
			</button>
		{/each}
	</div>

	<div class="filters">
		<div class="seg" role="radiogroup" aria-label="Where">
			{#each [['all', 'All'], ['scripture', 'Scriptures'], ['talks', `Talks${facets.talks ? ` · ${facets.talks}` : ''}`]] as [v, lab]}
				<button class="mono" class:on={source === v} role="radio" aria-checked={source === v}
					onclick={() => setParam({ source: v === 'all' ? null : v, ...(v === 'talks' ? { volume: null, book: null } : {}) })}>{lab}</button>
			{/each}
		</div>
		{#if source !== 'talks'}
			<select class="sel" value={volume} aria-label="Volume" onchange={(e) => setParam({ volume: e.currentTarget.value, book: null })}>
				<option value="">All volumes</option>
				{#each facets.volumes as v (v.slug)}<option value={v.slug}>{v.title} ({v.count})</option>{/each}
			</select>
			{#if volume}
				<select class="sel" value={book} aria-label="Book" onchange={(e) => setParam({ book: e.currentTarget.value })}>
					<option value="">All books</option>
					{#each facets.books as b (b.slug)}<option value={b.slug}>{b.title} ({b.count})</option>{/each}
				</select>
			{/if}
		{/if}
		<select class="sel" value={sort} aria-label="Order" onchange={(e) => setParam({ sort: e.currentTarget.value === 'canon' ? null : e.currentTarget.value })}>
			<option value="canon">In scripture order</option>
			<option value="recent">Newest first</option>
		</select>
		<label class="search">
			<span class="sr-only">Search highlighted text</span>
			<span class="mono prompt" aria-hidden="true">/</span>
			<input type="search" bind:value={q} placeholder="words in the verse…" />
		</label>
	</div>

	{#if error}<p class="error" role="alert">{error}</p>{/if}

	{#if !loading && !items.length}
		<div class="empty">
			<p class="mono">// nothing here{activeLabel ? ` for ${activeLabel.name}` : ''}{q.trim() ? ` matching “${q.trim()}”` : ''}</p>
			{#if !allCount}
				<p>Highlights you make while reading show up here, grouped by book. Select a verse and press a label (or a number key) to start.</p>
				<a href="/read/bofm/1-ne/1">Open 1 Nephi 1 →</a>
			{:else}
				<p>Try another label or clear the filters.</p>
			{/if}
		</div>
	{/if}

	{#each groups as g, gi (g.title ?? gi)}
		{#if g.title}<h2 class="group mono">{g.title.toUpperCase()}</h2>{/if}
		<ol class="list">
			{#each g.items as it (it.key)}
				{@const l = labelById(it.label_id)}
				<li class="item" style="--c:{l ? paint(l.color) : 'var(--border-strong)'}">
					<div class="item-top">
						{#if it.kind === 'verse'}
							<a class="ref mono" href={refHref(it.ref)}>{it.ref.label}</a>
						{:else}
							<a class="ref mono talk" href={paraHref(it.para)}>{it.para.doc_title} ¶{it.para.position}</a>
							{#if it.para.author}<span class="by">{it.para.author}</span>{/if}
						{/if}
						<span class="grow"></span>
						<span class="when mono">{ago(it.created_at)}</span>
					</div>
					<p class="text"><span class="mark">{it.kind === 'verse' ? (it.words ? `“${it.words}”` : it.ref.text) : it.para.text}</span></p>
					<div class="item-foot">
						<label class="relabel">
							<span class="sw" aria-hidden="true"></span>
							<span class="sr-only">Label</span>
							<select value={it.label_id} onchange={(e) => relabel(it, e.currentTarget.value)}>
								{#each labels.list as x (x.id)}<option value={x.id}>{x.name}</option>{/each}
							</select>
						</label>
						<button class="mini mono" class:danger={confirming === it.key} onclick={() => remove(it)}>{confirming === it.key ? 'remove?' : 'remove'}</button>
						<a class="mini mono" href={it.kind === 'verse' ? refHref(it.ref) : paraHref(it.para)}>read in context →</a>
					</div>
				</li>
			{/each}
		</ol>
	{/each}

	{#if next}<button class="more mono" disabled={loading} onclick={() => load(true)}>{loading ? 'loading…' : 'load more'}</button>{/if}
</div>

<style>
	.wrap { max-width: 860px; margin: 0 auto; padding: 28px 24px 80px; }
	.top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 12px; margin-bottom: 16px; }
	h1 { margin: 0; font-size: 24px; }
	.count { font-size: 12px; color: var(--text-faint); }
	.grow { flex: 1; }
	.ghostbtn { height: 30px; padding: 0 12px; display: inline-flex; align-items: center; border: 1px solid var(--border-strong); border-radius: 15px; background: transparent; color: var(--text-muted); font-size: 12px; cursor: pointer; text-decoration: none; }
	.ghostbtn:hover:not(:disabled) { color: var(--text); border-color: var(--text-faint); }
	.ghostbtn:disabled { opacity: 0.4; cursor: default; }
	.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
	.chip { display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: 16px; background: transparent; color: var(--text-muted); font-size: 13px; cursor: pointer; }
	.chip:hover { color: var(--text); }
	.chip.on { color: var(--text); border-color: var(--c, var(--accent)); background: color-mix(in srgb, var(--c, var(--accent)) 14%, transparent); }
	.chip .n { font-size: 11px; color: var(--text-faint); }
	.sw { width: 10px; height: 10px; border-radius: 3px; background: var(--c); flex: 0 0 10px; }
	.filters { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 20px; }
	.seg { display: flex; gap: 4px; }
	.seg button { height: 32px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: 16px; background: transparent; color: var(--text-muted); font-size: 12px; cursor: pointer; }
	.seg button.on { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	.sel { height: 32px; padding: 0 8px; border-radius: var(--radius); border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font: 13px var(--font-ui); }
	.search { flex: 1 1 180px; display: flex; align-items: center; gap: 8px; height: 32px; padding: 0 10px; border: 1px solid var(--border-strong); border-radius: var(--radius); background: var(--surface); }
	.search input { flex: 1; border: 0; background: none; color: var(--text); font: 14px var(--font-ui); outline: none; min-width: 0; }
	.prompt { color: var(--accent); }
	.group { font-size: 11px; letter-spacing: 0.12em; color: var(--text-faint); margin: 22px 0 8px; }
	.list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
	.item { background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--c); border-radius: 8px; padding: 12px 14px 10px; }
	.item-top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; }
	.ref { font-size: 13px; color: var(--hl-doctrine); text-decoration: none; }
	.ref.talk { color: var(--hl-question); }
	.ref:hover { text-decoration: underline; }
	.by { font-size: 12px; color: var(--text-faint); }
	.when { font-size: 11px; color: var(--text-faint); }
	.text { margin: 8px 0 8px; font-family: var(--font-scripture); font-size: 17px; line-height: 1.6; color: var(--text); }
	.mark { background: color-mix(in srgb, var(--c) 13%, transparent); box-shadow: inset 0 -2px 0 color-mix(in srgb, var(--c) 50%, transparent); -webkit-box-decoration-break: clone; box-decoration-break: clone; border-radius: 2px; }
	.item-foot { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
	.relabel { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 8px; border: 1px solid var(--border-strong); border-radius: 14px; }
	.relabel select { border: 0; background: transparent; color: var(--text-muted); font: 12px var(--font-ui); cursor: pointer; }
	.relabel select option { background: var(--bg-raised); }
	.mini { height: 28px; padding: 0 8px; display: inline-flex; align-items: center; border: 0; border-radius: 4px; background: none; color: var(--text-faint); font-size: 11px; text-decoration: none; cursor: pointer; }
	.mini:hover { color: var(--text); background: var(--surface-hover); }
	.mini.danger { color: var(--hl-promise); }
	.empty { border: 1px dashed var(--border-strong); border-radius: 8px; padding: 18px 20px; color: var(--text-muted); }
	.empty p { margin: 0 0 6px; line-height: 1.5; }
	.empty .mono { color: var(--text-faint); font-size: 12px; }
	.more { display: block; margin: 16px auto 0; height: 36px; padding: 0 18px; border: 1px solid var(--border-strong); border-radius: var(--radius); background: transparent; color: var(--text-muted); cursor: pointer; }
	.error { color: var(--hl-promise); }
	@media (max-width: 600px) {
		.wrap { padding: 20px 14px 80px; }
		.text { font-size: 16px; }
		/* one swipeable row of labels instead of four rows */
		.chips { flex-wrap: nowrap; overflow-x: auto; margin: 0 -14px 12px; padding: 0 14px 4px; scrollbar-width: none; }
		.chips::-webkit-scrollbar { display: none; }
		.chip { flex: 0 0 auto; }
	}
</style>
