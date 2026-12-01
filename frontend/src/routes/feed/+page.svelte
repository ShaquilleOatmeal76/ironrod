<script>
	import { onMount } from 'svelte';
	import { api, refHref, paraHref } from '#lib/api.js';
	import { reader } from '#lib/reader.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import { ago } from '#lib/time.js';
	import NoteCard from '#lib/components/NoteCard.svelte';

	let items = $state(/** @type {any[]} */ ([]));
	let next = $state(/** @type {number|null} */ (null));
	let loading = $state(true);
	let error = $state('');
	let solo = $state(false);

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	async function load(more = false) {
		loading = true;
		error = '';
		try {
			const r = await api.feed(more ? next : null);
			items = more ? [...items, ...r.items] : r.items;
			next = r.next;
		} catch (e) {
			error = e.message;
		} finally {
			loading = false;
		}
	}

	onMount(async () => {
		load();
		// is anyone else here yet? (drives the empty-state hint)
		try {
			const people = await api.people();
			solo = people.reduce((n, h) => n + h.members.length, 0) <= 1;
		} catch {
			/* not important */
		}
	});

	const name = (p) => (p.id === session.me?.id ? 'You' : p.name);
</script>

<svelte:head><title>Family feed · Iron Rod</title></svelte:head>

<div class="wrap">
	<header class="top">
		<h1>Family feed</h1>
		<span class="mono sub">notes, links & progress from people you share with</span>
	</header>

	{#if error}<p class="error" role="alert">{error}</p>{/if}

	{#if !loading && !items.length}
		<div class="empty">
			<p class="mono">// nothing here yet</p>
			{#if solo}
				<p>It's just you so far. {session.me?.role === 'admin' ? 'Invite your family from' : 'Ask an admin to invite people from'} <a href="/family">Family</a>, then shared notes show up here.</p>
			{:else}
				<p>When someone shares a note, links verses, or finishes a book, it'll show up here.</p>
			{/if}
		</div>
	{/if}

	<ol class="items">
		{#each items as it (it.id)}
			<li class="item">
				<div class="rail" aria-hidden="true"><span class="av mono" class:me={it.mine}>{it.actor.initials}</span></div>
				<div class="content">
					<div class="line">
						<strong>{name(it.actor)}</strong>
						{#if it.verb === 'note'}
							<span class="faint">shared a note</span>
						{:else if it.verb === 'comment'}
							<span class="faint">commented on {it.note.author.id === session.me?.id ? 'your' : `${it.note.author.name}'s`} note</span>
						{:else if it.verb === 'link' || it.verb === 'para_link'}
							<span class="faint">linked</span>
						{:else if it.verb === 'milestone'}
							<span class="faint">reached a milestone</span>
						{/if}
						<span class="when mono">{ago(it.at)}</span>
					</div>

					{#if it.verb === 'note'}
						<NoteCard note={it.note} showAnchor onchanged={() => load()} />
					{:else if it.verb === 'comment'}
						<div class="box">
							<p class="quote">“{it.comment.body}”</p>
							<div class="on mono">
								on
								{#if it.note.anchor}<a href={refHref(it.note.anchor)}>{it.note.anchor.label}</a>
								{:else if it.note.para}<a class="talk" href={paraHref(it.note.para)}>{it.note.para.doc_title} ¶{it.note.para.position}</a>
								{:else}a note{/if}
								<span class="faint">· {it.note.text.slice(0, 90)}{it.note.text.length > 90 ? '…' : ''}</span>
							</div>
						</div>
					{:else if it.verb === 'link'}
						<div class="box link">
							<a class="mono" href={refHref(it.a)}>{it.a.label}</a><span class="mono arrow">⟷</span><a class="mono" href={refHref(it.b)}>{it.b.label}</a>
							{#if it.label}<div class="why mono">↳ {it.label}</div>{/if}
						</div>
					{:else if it.verb === 'para_link'}
						<div class="box link">
							<a class="mono" href={refHref(it.a)}>{it.a.label}</a><span class="mono arrow">⟷</span>{#if it.para}<a class="mono talk" href={paraHref(it.para)}>{it.para.doc_title} ¶{it.para.position}</a>{/if}
							{#if it.label}<div class="why mono">↳ {it.label}</div>{/if}
						</div>
					{:else if it.verb === 'milestone'}
						<div class="box milestone"><span aria-hidden="true">★</span> {it.milestone.label}</div>
					{/if}
				</div>
			</li>
		{/each}
	</ol>

	{#if next}
		<button class="more mono" disabled={loading} onclick={() => load(true)}>{loading ? 'loading…' : 'load older'}</button>
	{:else if loading}
		<p class="mono faint">loading…</p>
	{/if}
</div>

<style>
	.wrap { max-width: 760px; margin: 0 auto; padding: 28px 24px 80px; }
	.top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 12px; margin-bottom: 22px; }
	h1 { margin: 0; font-size: 24px; }
	.sub { font-size: 12px; color: var(--text-faint); }
	.items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
	.item { display: flex; gap: 14px; }
	.rail { display: flex; flex-direction: column; align-items: center; }
	.rail::after { content: ''; flex: 1; width: 1px; background: var(--border); margin: 6px 0; }
	.item:last-child .rail::after { display: none; }
	.av {
		width: 32px;
		height: 32px;
		border-radius: 50%;
		display: grid;
		place-items: center;
		font-size: 11px;
		font-weight: 700;
		background: #1a2034;
		color: var(--hl-doctrine);
		border: 1px solid #2c3658;
	}
	.av.me { background: var(--accent-dim); color: var(--accent); border-color: var(--accent-line); }
	.content { flex: 1; min-width: 0; padding-bottom: 22px; }
	.line { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; font-size: 14px; margin: 6px 0 10px; }
	.faint { color: var(--text-faint); }
	.when { font-size: 11px; color: var(--text-faint); margin-left: auto; }
	.box { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }
	.quote { margin: 0 0 8px; font-size: 15px; line-height: 1.5; color: var(--text-soft); white-space: pre-wrap; }
	.on { font-size: 12px; color: var(--text-faint); }
	.on a, .link a { color: var(--hl-doctrine); text-decoration: none; }
	.on a:hover, .link a:hover { text-decoration: underline; }
	a.talk { color: var(--hl-question) !important; }
	.link { font-size: 13px; }
	.arrow { color: var(--text-faint); margin: 0 10px; }
	.why { margin-top: 6px; font-size: 12px; color: var(--text-muted); }
	.milestone { color: var(--hl-promise); font-weight: 600; }
	.empty { border: 1px dashed var(--border-strong); border-radius: 8px; padding: 18px 20px; color: var(--text-muted); }
	.empty p { margin: 0 0 6px; line-height: 1.5; }
	.empty .mono { color: var(--text-faint); font-size: 12px; }
	.more {
		display: block;
		margin: 8px auto 0;
		height: 36px;
		padding: 0 18px;
		border: 1px solid var(--border-strong);
		border-radius: var(--radius);
		background: transparent;
		color: var(--text-muted);
		cursor: pointer;
	}
	.error { color: var(--hl-promise); }
	@media (max-width: 600px) { .wrap { padding: 20px 14px 80px; } .rail { display: none; } }
</style>
