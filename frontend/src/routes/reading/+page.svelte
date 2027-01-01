<script>
	// Read this week: talks, speeches and chapters you want to get to soon.
	// Each week starts clean; what you didn't get to waits in Later.
	import { api } from '#lib/api.js';
	import { reader } from '#lib/reader.svelte.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	let list = $state(/** @type {any} */ (null));
	let error = $state('');
	const load = () => api.readingList().then((l) => (list = l), (e) => (error = e.message));
	load();

	const KIND = { conference: 'talk', byu: 'BYU speech', cfm: 'lesson', help: 'study help', hymns: 'hymn', book: 'book', chapter: 'scripture' };

	const weekLabel = $derived.by(() => {
		if (!list) return '';
		const s = new Date(list.week_start + 'T00:00');
		const e = new Date(s);
		e.setDate(s.getDate() + 6);
		const f = (d, withMonth) => d.toLocaleDateString(undefined, withMonth ? { month: 'short', day: 'numeric' } : { day: 'numeric' });
		return `${f(s, true)} – ${f(e, s.getMonth() !== e.getMonth())}`;
	});
	const total = $derived(list ? list.this_week.length + list.done.length : 0);

	async function act(fn) {
		error = '';
		try {
			await fn();
			await load();
		} catch (e) {
			error = e.message;
		}
	}
	const toggle = (i) => act(() => api.updateReading(i.id, { done: !i.done }));
	const move = (i, week) => act(() => api.updateReading(i.id, { week }));
	const remove = (i) => act(() => api.removeReading(i.id));

	// --- add: paste a link, or find something already in the library --------------
	let q = $state('');
	let found = $state(/** @type {any[]} */ ([]));
	let adding = $state(false);
	let addMsg = $state('');
	const isLink = $derived(/^(https?:\/\/|www\.|churchofjesuschrist\.org|speeches\.byu\.edu)/i.test(q.trim()));
	let timer = 0;
	$effect(() => {
		const query = q.trim();
		clearTimeout(timer);
		found = [];
		if (!query || isLink || query.length < 2) return;
		timer = setTimeout(async () => {
			const r = await api.libraryFind(query).catch(() => []);
			if (q.trim() === query) found = r.slice(0, 8);
		}, 200);
	});
	async function addLink() {
		adding = true;
		addMsg = 'Getting it from the Gospel Library…';
		error = '';
		try {
			const item = await api.addReading({ url: q.trim() });
			addMsg = `Added “${item.title}”`;
			q = '';
			await load();
		} catch (e) {
			addMsg = '';
			error = e.message;
		} finally {
			adding = false;
		}
	}
	async function addDoc(d) {
		await act(() => api.addReading({ doc_id: d.id }));
		addMsg = `Added “${d.title}”`;
		q = '';
	}
	const listed = (docId) => list && [...list.this_week, ...list.later].some((i) => i.doc_id === docId);
</script>

<svelte:head><title>Read this week · Iron Rod</title></svelte:head>

<div class="wrap">
	<header class="top">
		<div>
			<p class="mono kick">READ THIS WEEK{#if weekLabel}{` · ${weekLabel.toUpperCase()}`}{/if}</p>
			<h1>Reading list</h1>
		</div>
		{#if list && total}<p class="mono count">{list.done.length} of {total} read</p>{/if}
	</header>
	{#if list && total}
		<div class="bar" aria-hidden="true"><span style="width:{(100 * list.done.length) / total}%"></span></div>
	{/if}

	<form class="add" onsubmit={(e) => { e.preventDefault(); if (isLink) addLink(); else if (found[0]) addDoc(found[0]); }}>
		<span class="mono prompt" aria-hidden="true">+</span>
		<input bind:value={q} placeholder="paste a Gospel Library or BYU link, or find a talk…" aria-label="Add to this week: paste a link or search" autocomplete="off" disabled={adding} />
		{#if isLink}<button class="go" disabled={adding}>{adding ? 'Adding…' : 'Add'}</button>{/if}
	</form>
	{#if addMsg}<p class="mono note">{addMsg}</p>{/if}
	{#if error}<p class="err" role="alert">{error}</p>{/if}
	{#if found.length}
		<ul class="found">
			{#each found as d (d.id)}
				<li>
					<button onclick={() => addDoc(d)} disabled={listed(d.id)}>
						<span class="t">{d.title}</span>
						<span class="mono s">{[d.author, d.collection].filter(Boolean).join(' · ')}</span>
						<span class="mono plus">{listed(d.id) ? 'on list' : '+ add'}</span>
					</button>
				</li>
			{/each}
		</ul>
	{/if}

	{#if !list}
		<p class="mono dim">loading…</p>
	{:else}
		<section>
			<h2 class="mono">THIS WEEK</h2>
			{#if list.this_week.length}
				<ul class="items">
					{#each list.this_week as i (i.id)}
						<li>
							<button class="check" aria-label="Mark “{i.title}” read" onclick={() => toggle(i)}></button>
							<a class="what" href={i.href}>
								<span class="t">{i.title}</span>
								<span class="mono s">{[KIND[i.kind], i.subtitle].filter(Boolean).join(' · ')}</span>
							</a>
							<div class="acts mono">
								<button onclick={() => move(i, 'later')} title="Not this week">later</button>
								<button onclick={() => remove(i)} aria-label="Remove “{i.title}”">×</button>
							</div>
						</li>
					{/each}
				</ul>
			{:else if !list.done.length}
				<p class="empty">Nothing yet. When a talk or speech comes up that you want to get to, tap <span class="mono acc">+ read this week</span> on it, or paste its link above.</p>
			{:else}
				<p class="empty">All read for this week.</p>
			{/if}
			{#if list.done.length}
				<ul class="items done">
					{#each list.done as i (i.id)}
						<li>
							<button class="check on" aria-label="Mark “{i.title}” not read" onclick={() => toggle(i)}>✓</button>
							<a class="what" href={i.href}><span class="t">{i.title}</span><span class="mono s">{[KIND[i.kind], i.subtitle].filter(Boolean).join(' · ')}</span></a>
						</li>
					{/each}
				</ul>
			{/if}
		</section>

		{#if list.later.length}
			<section>
				<h2 class="mono">LATER <span class="dim">· not read yet from before, or saved for another week</span></h2>
				<ul class="items later">
					{#each list.later as i (i.id)}
						<li>
							<button class="check" aria-label="Mark “{i.title}” read" onclick={() => toggle(i)}></button>
							<a class="what" href={i.href}>
								<span class="t">{i.title}</span>
								<span class="mono s">{[KIND[i.kind], i.subtitle].filter(Boolean).join(' · ')}</span>
							</a>
							<div class="acts mono">
								<button class="pull" onclick={() => move(i, 'this')}>this week</button>
								<button onclick={() => remove(i)} aria-label="Remove “{i.title}”">×</button>
							</div>
						</li>
					{/each}
				</ul>
			</section>
		{/if}
	{/if}
</div>

<style>
	.wrap { max-width: 760px; margin: 0 auto; padding: 32px 24px 80px; display: flex; flex-direction: column; gap: 16px; }
	@media (max-width: 700px) { .wrap { padding: 20px 14px 60px; } }
	.top { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; }
	.kick { margin: 0 0 4px; font-size: 11px; letter-spacing: 0.12em; color: var(--accent); }
	h1 { margin: 0; font-family: var(--font-scripture); font-weight: 600; font-size: 34px; }
	.count { margin: 0; font-size: 12px; color: var(--accent); white-space: nowrap; }
	.bar { height: 4px; border-radius: 2px; background: var(--border); overflow: hidden; margin-top: -6px; }
	.bar span { display: block; height: 100%; background: var(--accent); transition: width 0.3s; }
	h2 { margin: 8px 0 10px; font-size: 11px; letter-spacing: 0.14em; color: var(--text-faint); font-weight: 500; }
	.dim { color: var(--text-faint); font-size: 12px; letter-spacing: 0; }
	.acc { color: var(--accent); }

	.add { display: flex; align-items: center; gap: 10px; height: 48px; padding: 0 6px 0 14px; border: 1px solid var(--border-strong); border-radius: var(--radius); background: var(--surface); }
	.add:focus-within { border-color: var(--accent-line); }
	.add input { flex: 1; min-width: 0; background: none; border: 0; outline: none; color: var(--text); font: 16px var(--font-ui); }
	.prompt { color: var(--accent); font-size: 18px; }
	.go { height: 36px; padding: 0 16px; border: 0; border-radius: 6px; background: var(--accent); color: var(--accent-ink); font-weight: 600; cursor: pointer; }
	.note { margin: -6px 0 0; font-size: 12px; color: var(--accent); }
	.err { margin: 0; color: var(--hl-promise); font-size: 14px; }
	.found { list-style: none; margin: -6px 0 0; padding: 4px; border: 1px solid var(--border); border-radius: var(--radius); background: var(--bg-raised); }
	.found button { all: unset; box-sizing: border-box; display: grid; grid-template-columns: 1fr auto; gap: 2px 12px; width: 100%; padding: 8px 10px; border-radius: 6px; cursor: pointer; }
	.found button:hover:not(:disabled), .found button:focus-visible { background: var(--surface-hover); }
	.found button:disabled { opacity: 0.55; cursor: default; }
	.found .t { color: var(--text); font-size: 15px; }
	.found .s { grid-column: 1; font-size: 11px; color: var(--text-faint); }
	.found .plus { grid-column: 2; grid-row: 1 / span 2; align-self: center; font-size: 12px; color: var(--accent); }

	.items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
	.items li { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
	.check { flex: 0 0 26px; height: 26px; border-radius: 50%; border: 2px solid var(--border-strong); background: none; color: var(--accent-ink); cursor: pointer; font-weight: 700; }
	.check:hover { border-color: var(--accent); }
	.check.on { background: var(--accent); border-color: var(--accent); }
	.what { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; text-decoration: none; }
	.what .t { color: var(--text); font-family: var(--font-scripture); font-size: 17px; }
	.what .s { color: var(--text-faint); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.acts { display: flex; align-items: center; gap: 4px; }
	.acts button { border: 0; background: none; color: var(--text-faint); font: 12px var(--font-mono); cursor: pointer; padding: 6px 8px; border-radius: 6px; }
	.acts button:hover { background: var(--surface-hover); color: var(--text); }
	.acts .pull { color: var(--accent); }
	.done li { background: none; }
	.done .t { color: var(--text-muted); text-decoration: line-through; text-decoration-color: var(--text-faint); }
	.later li { border-style: dashed; }
	.empty { margin: 0; color: var(--text-soft); font-size: 15px; line-height: 1.6; }
</style>
