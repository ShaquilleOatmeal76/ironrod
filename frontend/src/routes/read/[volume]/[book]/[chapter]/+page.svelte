<script>
	import { goto, replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { tick } from 'svelte';
	import { api, chapterHref } from '#lib/api.js';
	import { reader, rememberLast, refreshProgress } from '#lib/reader.svelte.js';
	import { labels, labelById, labelByKey, paint } from '#lib/highlights.svelte.js';
	import { session } from '#lib/session.svelte.js';
	import VersePanel from '#lib/components/VersePanel.svelte';
	import SidePanel from '#lib/components/SidePanel.svelte';
	import ReadingSettings from '#lib/components/ReadingSettings.svelte';
	import ReadLater from '#lib/components/ReadLater.svelte';
	import { reading } from '#lib/prefs.svelte.js';
	import { palette, registerCommands, pushRecent } from '#lib/commands.svelte.js';
	import { setPlace } from '#lib/trail.svelte.js';
	import { readSelection, markSegments } from '#lib/words.js';

	let { data } = $props();
	const ch = $derived(data.chapter);

	// Per-verse highlight + counts. Starts from the page load, refreshed after edits.
	let ann = $state(/** @type {Record<string, any>} */ ({}));
	$effect(() => {
		ann = data.annotations;
	});

	/** @type {HTMLElement[]} */
	let verseEls = $state([]);
	/** @type {HTMLElement} */
	let scroller;

	// Small screens show the panel as a bottom sheet, opened on demand.
	let sheetOpen = $state(false);
	let noteSignal = $state(0);
	let linkSignal = $state(0);
	let toast = $state('');

	// Selection: reader.verse is the verse you're on; `anchor` (if set) is where a
	// multi-verse selection started. The range is everything between the two.
	let anchor = $state(/** @type {number|null} */ (null));
	let extendMode = $state(false); // phones: "Select more", then tap the last verse
	const range = $derived.by(() => {
		if (!reader.verse) return null;
		const a = anchor ?? reader.verse;
		return { from: Math.min(a, reader.verse), to: Math.max(a, reader.verse) };
	});
	const selected = $derived(range ? ch.verses[range.from - 1] : null);
	const selectedEnd = $derived(range ? ch.verses[range.to - 1] : null);
	const multi = $derived(!!range && range.to > range.from);
	let rlTick = $state(0);
	const chHref = $derived(`/read/${ch.volume}/${ch.book}/${ch.chapter}`);

	// Tap a verse that has notes → its notes show right under it (tap one to open
	// the full panel with comments, reactions and editing).
	let preview = $state(/** @type {{ id: number, notes: any[] } | null} */ (null));
	$effect(() => {
		const v = !multi && selected && ann[selected.number]?.notes ? selected : null;
		const count = v ? ann[v.number].notes : 0;
		if (!v) {
			preview = null;
			return;
		}
		if (preview?.id === v.id && preview.notes.length === count) return;
		api.verse(v.id).then(
			(d) => {
				if (selected?.id === v.id) preview = { id: v.id, notes: d.notes.filter((x) => x.relation !== 'mention') };
			},
			() => {}
		);
	});
	function noteWhen(ts) {
		const d = new Date(ts.replace(' ', 'T') + 'Z');
		return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', ...(d.getFullYear() !== new Date().getFullYear() && { year: 'numeric' }) }).toLowerCase();
	}
	const inRange = (n) => !!range && n >= range.from && n <= range.to;
	const rangeLabel = $derived(range ? `${ch.book_title} ${ch.chapter}:${range.from}${multi ? `–${range.to}` : ''}` : '');
	// the highlight shared by every selected verse, if they all have the same one
	const rangeHighlight = $derived.by(() => {
		if (!range) return null;
		const first = ann[range.from]?.highlight ?? null;
		for (let n = range.from; n <= range.to; n++) if ((ann[n]?.highlight ?? null) !== first) return null;
		return first;
	});

	// reading settings (Account → Reading, or the Aa button)
	const rd = $derived(reading());
	let aaOpen = $state(false);

	$effect(() => {
		const c = ch;
		reader.current = { volume: c.volume, book: c.book, book_title: c.book_title, chapter: c.chapter };
		rememberLast(c.volume, c.book, c.chapter);
		pushRecent({ label: `${c.book_title} ${c.chapter}`, href: chapterHref(c.volume, c.book, c.chapter) });
		setPlace(`${c.book_title} ${c.chapter}`);
		const m = page.url.hash.match(/^#v(\d+)(?:-(\d+))?$/);
		const last = c.verses.length;
		reader.verse = m && Number(m[2] ?? m[1]) <= last ? Number(m[2] ?? m[1]) : null;
		anchor = m && m[2] && Number(m[1]) <= last ? Number(m[1]) : null;
		extendMode = false;
		sheetOpen = false;
		tick().then(() => {
			if (reader.verse) scrollToVerse(reader.verse, 'center');
			else scroller?.scrollTo({ top: 0 });
		});
	});

	// Reading tracker: "mark as read" at the end of a chapter (m).
	let status = $state(/** @type {any} */ (null));
	let week = $state(/** @type {any} */ (null));
	$effect(() => {
		const c = ch;
		status = null;
		api.chapterStatus(c.volume, c.book, c.chapter).then((s) => (status = s), () => {});
	});
	api.cfmWeek().then((w) => (week = w), () => {});
	const inThisWeek = $derived(
		week?.readings.some((r) => r.volume === ch.volume && r.book === ch.book && ch.chapter >= r.chapter && ch.chapter <= (r.end_chapter ?? r.chapter))
	);

	async function toggleRead() {
		const next = !status?.read_today;
		status = { ...status, read_today: next };
		try {
			status = await api.markRead(ch.volume, ch.book, ch.chapter, next);
			flash(next ? 'marked read ✓' : 'unmarked');
			refreshProgress();
			// on your read-this-week list? check it off there too
			const l = await api.readingList();
			const item = [...l.this_week, ...l.later, ...l.done].find((i) => i.href === chHref);
			if (item && item.done !== next) {
				await api.updateReading(item.id, { done: next });
				rlTick++;
			}
		} catch {
			flash('couldn\u2019t save');
		}
	}

	async function reloadAnnotations() {
		ann = await api.annotations(ch.volume, ch.book, ch.chapter);
	}

	/** @param {number} n @param {ScrollLogicalPosition} [block] */
	function scrollToVerse(n, block = 'nearest') {
		verseEls[n - 1]?.scrollIntoView({ block, behavior: 'smooth' });
	}

	function syncHash() {
		const url = new URL(page.url.href);
		url.hash = range ? (multi ? `v${range.from}-${range.to}` : `v${range.from}`) : '';
		replaceState(url, {});
	}

	/** Select one verse (clicking the selected one again clears it). */
	function select(n, toggle = true) {
		const same = !multi && reader.verse === n;
		anchor = null;
		extendMode = false;
		reader.verse = toggle && same ? null : n;
		if (!reader.verse) sheetOpen = false;
		syncHash();
	}

	/** Grow the selection to verse n, keeping where it started. */
	function extendTo(n) {
		if (!reader.verse) return select(n, false);
		if (anchor === null) anchor = reader.verse;
		reader.verse = n;
		syncHash();
	}

	// Clicking the "2 notes" / "1 link" badge opens the panel on that verse;
	// shift-click (or "Select more" on phones) extends the selection.
	function onVerseClick(e, n) {
		// a click that ends a drag-to-select words isn't a tap on the verse
		if (list && readSelection(list)) return;
		if (/** @type {HTMLElement} */ (e.target).closest('.badges')) {
			select(n, false);
			sheetOpen = true;
		} else if ((e.shiftKey || extendMode) && reader.verse) {
			extendTo(n);
			extendMode = false;
		} else select(n);
	}

	function go(ref) {
		if (ref) goto(chapterHref(ref.volume, ref.book, ref.chapter));
	}

	// --- highlighting some words ------------------------------------------------------
	/** @type {HTMLOListElement|undefined} */
	let list = $state();
	let words = $state(/** @type {ReturnType<typeof readSelection>} */ (null));
	let wordTimer = 0;
	function onSelectionChange() {
		clearTimeout(wordTimer);
		// wait until the selection settles (dragging the handles on a phone fires constantly)
		wordTimer = setTimeout(() => (words = list ? readSelection(list) : null), 180);
	}
	$effect(() => {
		document.addEventListener('selectionchange', onSelectionChange);
		return () => document.removeEventListener('selectionchange', onSelectionChange);
	});
	const idOf = (n) => ch.verses[n - 1]?.id;
	async function highlightWords(labelId) {
		const w = words;
		if (!w) return;
		window.getSelection()?.removeAllRanges();
		words = null;
		try {
			await api.highlightWords(idOf(w.from.n), w.from.off, idOf(w.to.n), w.to.off, labelId);
			await reloadAnnotations();
			flash('words highlighted');
		} catch (e) {
			flash(e.message);
		}
	}
	function cancelWords() {
		window.getSelection()?.removeAllRanges();
		words = null;
	}
	const rangeHasWords = $derived(range ? Array.from({ length: range.to - range.from + 1 }, (_, i) => ann[range.from + i]?.marks?.length).some(Boolean) : false);
	async function clearWords() {
		if (!range) return;
		await api.clearWords(selected.id, selectedEnd.id);
		await reloadAnnotations();
	}

	/** Highlight the whole selection with a label (again = remove it). */
	async function highlight(labelId) {
		if (!range) return;
		const next = rangeHighlight === labelId ? null : labelId;
		// update the screen right away, then save
		for (let n = range.from; n <= range.to; n++) ann[n] = { notes: 0, links: 0, ...ann[n], highlight: next, marks: [] };
		try {
			await api.setHighlight(selected.id, selectedEnd.id, next);
		} catch {
			flash('couldn’t save highlight');
			reloadAnnotations();
		}
	}

	function openNotes() {
		sheetOpen = true;
		noteSignal++;
	}
	function openLinks() {
		sheetOpen = true;
		linkSignal++;
	}

	async function copyVerse() {
		if (!range) return;
		const title = ch.book_title === 'Doctrine and Covenants' ? 'D&C' : ch.book_title;
		const verses = ch.verses.slice(range.from - 1, range.to);
		const body = multi ? verses.map((v) => `${v.number} ${v.text}`).join(' ') : selected.text;
		const text = `“${body}” — ${title} ${ch.chapter}:${range.from}${multi ? `–${range.to}` : ''}`;
		try {
			await navigator.clipboard.writeText(text);
			flash('copied');
		} catch {
			flash('copy not allowed here');
		}
	}

	// Palette commands for this page. "when" hides the verse ones until a verse is selected.
	$effect(() =>
		registerCommands([
			...labels.list.map((h) => ({
				id: `hl-${h.id}`,
				title: `Highlight as ${h.name}`,
				hint: `hl label`,
				group: 'verse',
				keys: h.key ?? undefined,
				run: () => highlight(h.id),
				when: () => !!selected
			})),
			{ id: 'hl-clear', title: 'Clear highlight', hint: 'hl remove', group: 'verse', run: clearHighlight, when: () => !!rangeHighlight },
			{ id: 'hl-edit', title: 'Edit my highlight labels', hint: 'colors names highlight settings', group: 'verse', run: () => goto('/account#labels') },
			{ id: 'note', title: 'Write a note on the selection', group: 'verse', keys: 'n', run: openNotes, when: () => !!selected },
			{ id: 'link', title: 'Link the selection to another verse', group: 'verse', keys: 'l', run: openLinks, when: () => !!selected },
			{ id: 'copy', title: 'Copy with reference', group: 'verse', keys: 'y', run: copyVerse, when: () => !!selected },
			{ id: 'select-more', title: 'Select more verses', hint: 'range multiple extend shift', group: 'verse', run: () => (extendMode = true), when: () => !!selected },
			{ id: 'mark-read', title: 'Mark chapter as read', hint: 'done finished', group: 'verse', keys: 'm', run: toggleRead },
			{ id: 'split', title: 'Open this chapter in split view', group: 'go', run: () => goto(`/split?ref=${encodeURIComponent(ch.book_title + ' ' + ch.chapter)}`) },
			{ id: 'next-ch', title: `Next chapter${ch.next ? ` (${ch.next.book_title} ${ch.next.chapter})` : ''}`, group: 'go', keys: ']', run: () => go(ch.next), when: () => !!ch.next },
			{ id: 'prev-ch', title: `Previous chapter${ch.prev ? ` (${ch.prev.book_title} ${ch.prev.chapter})` : ''}`, group: 'go', keys: '[', run: () => go(ch.prev), when: () => !!ch.prev }
		])
	);

	async function clearHighlight() {
		if (rangeHighlight) await highlight(rangeHighlight);
	}

	function flash(msg) {
		toast = msg;
		setTimeout(() => (toast = ''), 1600);
	}

	// Keyboard shortcuts (ignored while typing).
	function onKey(e) {
		const t = /** @type {HTMLElement} */ (e.target);
		if (e.metaKey || e.ctrlKey || e.altKey || palette.open || palette.help) return;
		if (Date.now() - palette.gAt < 800 || e.key === 'g') return; // part of a g-shortcut
		if (t.closest('input, textarea, select, [contenteditable="true"]')) return;
		const last = ch.verses.length;
		if (e.key === 'j' || e.key === 'J' || e.key === 'ArrowDown') {
			e.preventDefault();
			const n = Math.min((reader.verse ?? 0) + 1, last);
			e.shiftKey ? extendTo(n) : select(n, false);
			scrollToVerse(reader.verse);
		} else if (e.key === 'k' || e.key === 'K' || e.key === 'ArrowUp') {
			e.preventDefault();
			const n = Math.max((reader.verse ?? 2) - 1, 1);
			e.shiftKey ? extendTo(n) : select(n, false);
			scrollToVerse(reader.verse);
		} else if (e.key === ']') {
			go(ch.next);
		} else if (e.key === '[') {
			go(ch.prev);
		} else if (e.key === 'Escape' && reader.verse) {
			if (extendMode) extendMode = false;
			else select(reader.verse);
		} else if (selected && labelByKey(e.key)) {
			highlight(labelByKey(e.key).id);
		} else if (selected && e.key === 'n') {
			e.preventDefault();
			openNotes();
		} else if (selected && e.key === 'l') {
			e.preventDefault();
			openLinks();
		} else if (selected && e.key === 'y') {
			copyVerse();
		} else if (e.key === 'm') {
			toggleRead();
		}
	}
</script>

<svelte:window onkeydown={onKey} />
<svelte:head><title>{ch.book_title} {ch.chapter} · Iron Rod</title></svelte:head>

{#if words}
	<div class="wordbar" role="toolbar" aria-label="Highlight the selected words">
		<span class="wb-l mono">highlight words</span>
		{#each labels.list as h (h.id)}
			<button class="wsw" style="--c:{paint(h.color)}" title={h.name} aria-label="Highlight the selected words as {h.name}" onmousedown={(e) => e.preventDefault()} onclick={() => highlightWords(h.id)}></button>
		{/each}
		<button class="wx" aria-label="Cancel" onmousedown={(e) => e.preventDefault()} onclick={cancelWords}>×</button>
	</div>
{/if}

<div class="page">
	<div class="read-col" bind:this={scroller}>
		<article class="reader" style="--read-size:{rd.size}px; --read-leading:{rd.leading}; --read-width:{rd.width}px">
			<div class="head">
				<button class="nav" aria-label={ch.prev ? `Previous: ${ch.prev.book_title} ${ch.prev.chapter}` : 'No previous chapter'} disabled={!ch.prev} onclick={() => go(ch.prev)}>‹</button>
				<div class="titles">
					<div class="kicker mono">{ch.book_long_title.toUpperCase()}</div>
					<h1>{ch.book_title === 'Doctrine and Covenants' ? 'Section' : 'Chapter'} {ch.chapter}</h1>
				</div>
				<button class="nav" aria-label={ch.next ? `Next: ${ch.next.book_title} ${ch.next.chapter}` : 'No next chapter'} disabled={!ch.next} onclick={() => go(ch.next)}>›</button>
			</div>
			<div class="rl-row">{#key `${chHref}#${rlTick}`}<ReadLater href={chHref} />{/key}</div>
			<div class="aa-wrap">
				<button class="aa" aria-label="Reading settings: text size and spacing" aria-expanded={aaOpen} onclick={() => (aaOpen = !aaOpen)}>Aa</button>
				{#if aaOpen}
					<div class="aa-pop" role="dialog" aria-label="Reading settings">
						<ReadingSettings compact />
						<button class="aa-done mono" onclick={() => (aaOpen = false)}>done</button>
					</div>
				{/if}
			</div>
			{#if ch.summary}<p class="summary">{ch.summary}</p>{/if}
			<p class="hint mono">select a verse · shift-click for several · 1–{Math.min(labels.list.length, 9) || 9} highlight · n note · l link</p>

			<ol class="verses" bind:this={list}>
				{#each ch.verses as v, i (v.id)}
					{@const a = ann[v.number]}
					{@const hl = a?.highlight ? labelById(a.highlight) : null}
					{@const isSel = inRange(v.number)}
					{@const isLast = isSel && v.number === range?.to}
					<li bind:this={verseEls[i]} id="v{v.number}" data-n={v.number} class="vrow" class:selected={isSel} class:multi={isSel && multi}
						class:first={isSel && v.number === range?.from} class:last={isLast}>
						<!-- svelte-ignore a11y_no_static_element_interactions -->
						<div class="verse" role="button" tabindex="0" aria-pressed={isSel} onclick={(e) => onVerseClick(e, v.number)} onkeydown={(e) => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); select(v.number); } }}>
							<span class="num mono">{v.number}</span>
							<span class="text"><span class="mark" class:hl={!!hl} style={hl ? `--c:${paint(hl.color)}` : ''} title={hl?.name}>{#each markSegments(v.text, a?.marks) as seg}{#if seg.label_id && labelById(seg.label_id)}<span class="wmark" style="--c:{paint(labelById(seg.label_id).color)}" title={labelById(seg.label_id).name}>{seg.text}</span>{:else}{seg.text}{/if}{/each}</span></span>
							{#if a?.notes || a?.links}
								<span class="badges">
									{#if a.links}<span class="badge link mono">{a.links} {a.links === 1 ? 'link' : 'links'}</span>{/if}
									{#if a.notes}<span class="badge note mono">{a.notes === 1 ? 'note' : `${a.notes} notes`}</span>{/if}
								</span>
							{/if}
						</div>

						{#if isLast && !multi && !sheetOpen && preview?.id === v.id && preview.notes.length}
							<div class="notepeek">
								{#each preview.notes as n (n.id)}
									<button class="np" onclick={() => (sheetOpen = true)} aria-label="Open note by {n.mine ? 'you' : n.author.name}">
										<span class="who mono"><span class="av">{n.author.initials}</span>{n.mine ? 'you' : n.author.name} · {noteWhen(n.created_at)}{#if n.comments} · {n.comments} {n.comments === 1 ? 'reply' : 'replies'}{/if}</span>
										<span class="body">{n.text}</span>
									</button>
								{/each}
							</div>
						{/if}

						{#if isLast}
							<div class="tools" role="toolbar" aria-label="Mark up {rangeLabel}">
								{#if multi}<span class="rangelbl mono">{rangeLabel} · {range.to - range.from + 1} verses</span>{/if}
								{#each labels.list as h (h.id)}
									<button class="tool" class:on={rangeHighlight === h.id} style="--c:{paint(h.color)}" aria-pressed={rangeHighlight === h.id} onclick={() => highlight(h.id)}>
										<span class="sw" aria-hidden="true"></span>{h.name}{#if h.key}<span class="mono key">{h.key}</span>{/if}
									</button>
								{/each}
								<a class="tool edit mono" href="/account#labels" title="Edit my highlight labels" aria-label="Edit my highlight labels">✎</a>
								<span class="sep" aria-hidden="true"></span>
								<button class="tool" onclick={openNotes}>Note<span class="mono key">n</span></button>
								<button class="tool" onclick={openLinks}>Link<span class="mono key">l</span></button>
								<button class="tool" onclick={copyVerse}>Copy<span class="mono key">y</span></button>
								{#if rangeHasWords}<button class="tool" onclick={clearWords} title="Remove the highlights on some words in {rangeLabel}">Clear word highlights</button>{/if}
								<button class="tool" class:on={extendMode} style="--c:var(--accent)" aria-pressed={extendMode} onclick={() => (extendMode = !extendMode)}>
									{extendMode ? 'Tap the last verse…' : 'Select more'}<span class="mono key">⇧</span>
								</button>
							</div>
						{/if}
					</li>
				{/each}
			</ol>

			<div class="done-row">
				<button class="readbtn" class:on={status?.read_today} aria-pressed={!!status?.read_today} onclick={toggleRead}>
					<span class="box" aria-hidden="true">{status?.read_today ? '✓' : ''}</span>
					{status?.read_today ? 'Read today' : 'Mark as read'} <span class="mono key">m</span>
				</button>
				{#if status?.last_read && !status.read_today}<span class="mono faint">last read {status.last_read}</span>{/if}
				{#if inThisWeek}<a class="mono cfm" href="/doc/{week.id}">this week's Come Follow Me →</a>{/if}
			</div>

			<div class="foot">
				{#if ch.prev}
					<a class="footlink" href={chapterHref(ch.prev.volume, ch.prev.book, ch.prev.chapter)}><span class="mono faint">← prev</span>{ch.prev.book_title} {ch.prev.chapter}</a>
				{:else}<span></span>{/if}
				{#if ch.next}
					<a class="footlink right" href={chapterHref(ch.next.volume, ch.next.book, ch.next.chapter)}><span class="mono faint">next →</span>{ch.next.book_title} {ch.next.chapter}</a>
				{/if}
			</div>
		</article>
	</div>

	<SidePanel open={sheetOpen && !!selected} onclose={() => (sheetOpen = false)} label="Verse details">
		{#if selected}
			{#key `${selected.id}-${selectedEnd.id}`}
				<VersePanel verseId={selected.id} endVerseId={selectedEnd.id} {noteSignal} {linkSignal} onchanged={reloadAnnotations} onclose={() => (sheetOpen = false)} />
			{/key}
		{/if}
	</SidePanel>

	{#if toast}<div class="toast mono" role="status">{toast}</div>{/if}
</div>

<style>
	.page { display: flex; height: 100%; min-height: 0; }
	.read-col { flex: 1; min-width: 0; overflow-y: auto; }

	.reader { max-width: var(--read-width, 720px); margin: 0 auto; padding: 36px 28px 80px; }
	.rl-row { display: flex; justify-content: center; margin-top: 10px; }
	.head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
	.titles { text-align: center; }
	.kicker { font-size: 12px; letter-spacing: 0.16em; color: var(--accent); }
	h1 { margin: 6px 0 0; font-family: var(--font-scripture); font-weight: 600; font-size: 40px; letter-spacing: -0.01em; }
	.nav {
		width: 44px; height: 44px; border-radius: var(--radius); border: 1px solid var(--border);
		background: transparent; color: var(--text-faint); font-size: 20px; cursor: pointer;
	}
	.nav:hover:not(:disabled) { color: var(--text); border-color: var(--border-strong); }
	.nav:disabled { opacity: 0.35; cursor: default; }
	.aa-wrap { position: relative; display: flex; justify-content: flex-end; margin-top: -8px; }
	.aa { height: 30px; padding: 0 10px; border: 1px solid var(--border); border-radius: 15px; background: transparent; color: var(--text-faint); font: 600 13px var(--font-scripture); cursor: pointer; }
	.aa:hover, .aa[aria-expanded='true'] { color: var(--text); border-color: var(--border-strong); }
	.aa-pop { position: absolute; right: 0; top: 36px; z-index: 30; width: min(320px, 86vw); padding: 14px; background: var(--bg-raised); border: 1px solid var(--border-strong); border-radius: 10px; box-shadow: 0 12px 32px #0009; }
	.aa-done { margin-top: 8px; border: 0; background: none; color: var(--accent); font-size: 12px; cursor: pointer; float: right; }
	.hint { text-align: center; color: var(--text-faint); font-size: 12px; margin: 10px 0 24px; }

	.verses { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
	.vrow { border-radius: 8px; scroll-margin: 80px; }
	.vrow.selected { background: #11171c; outline: 1px solid var(--accent-line); }
	/* a multi-verse selection reads as one block */
	.vrow.multi { border-radius: 0; }
	.vrow.multi.first { border-radius: 8px 8px 0 0; }
	.vrow.multi.last { border-radius: 0 0 8px 8px; }
	.vrow.multi.first.last { border-radius: 8px; }
	.rangelbl { flex-basis: 100%; font-size: 11px; color: var(--accent); margin-bottom: 2px; }
	.tool.edit { text-decoration: none; justify-content: center; min-width: 34px; color: var(--text-faint); }
	.verse {
		all: unset; box-sizing: border-box; width: 100%;
		display: flex; gap: 16px; padding: 12px 16px; border-radius: 8px; cursor: pointer;
	}
	.vrow:not(.selected) .verse:hover { background: #0f1318; }
	.text { -webkit-user-select: text; user-select: text; -webkit-touch-callout: default; }
	.wmark { background: color-mix(in srgb, var(--c) 30%, transparent); box-shadow: inset 0 -2px 0 var(--c); border-radius: 2px; -webkit-box-decoration-break: clone; box-decoration-break: clone; }
	.wordbar {
		position: fixed; z-index: 60; left: 50%; transform: translateX(-50%);
		bottom: calc(24px + env(safe-area-inset-bottom));
		display: flex; align-items: center; gap: 6px; padding: 8px 10px 8px 14px;
		background: var(--bg-raised); border: 1px solid var(--accent-line); border-radius: 14px; box-shadow: 0 12px 32px #000c;
		max-width: calc(100vw - 16px); flex-wrap: nowrap; overflow-x: auto;
	}
	@media (max-width: 600px) { .wb-l { display: none; } .wordbar { padding: 6px 8px; gap: 5px; } .wsw { width: 28px !important; height: 28px !important; flex: 0 0 auto; } }
	@media (max-width: 900px) { .wordbar { bottom: calc(84px + env(safe-area-inset-bottom)); } }
	.wb-l { font-size: 11px; color: var(--text-faint); margin-right: 4px; }
	.wsw { width: 30px; height: 30px; border-radius: 8px; border: 2px solid var(--c); background: color-mix(in srgb, var(--c) 35%, transparent); cursor: pointer; padding: 0; }
	.wsw:hover { background: var(--c); }
	.wx { width: 30px; height: 30px; border: 0; background: none; color: var(--text-faint); font-size: 20px; cursor: pointer; }
	.verse:focus-visible { outline: 2px solid var(--accent); }
	.num { flex: 0 0 28px; font-size: 13px; font-weight: 600; padding-top: 5px; color: var(--text-faint); }
	.selected .num { color: var(--accent); }
	.text { flex: 1; font-family: var(--font-scripture); font-size: var(--read-size, 19px); line-height: var(--read-leading, 1.7); color: var(--text); }
	.mark.hl {
		background: color-mix(in srgb, var(--c) 16%, transparent);
		box-shadow: inset 0 -2px 0 color-mix(in srgb, var(--c) 60%, transparent);
		border-radius: 2px;
		-webkit-box-decoration-break: clone;
		box-decoration-break: clone;
	}
	.badges { flex: 0 0 auto; display: flex; flex-direction: column; align-items: flex-end; gap: 6px; padding-top: 6px; }
	.badge { font-size: 11px; border-radius: 4px; padding: 2px 6px; white-space: nowrap; border: 1px solid; }
	.badge.link { color: var(--accent); border-color: var(--accent-line); }
	.badge.note { color: var(--hl-promise); border-color: #4a3a1e; }

	.notepeek { display: flex; flex-direction: column; gap: 6px; padding: 0 16px 10px 60px; }
	@media (max-width: 700px) { .notepeek { padding-left: 16px; } }
	.np { all: unset; box-sizing: border-box; display: flex; flex-direction: column; gap: 4px; width: 100%; padding: 10px 12px; cursor: pointer;
		border: 1px solid var(--border); border-left: 3px solid var(--hl-promise); border-radius: 8px; background: var(--surface); }
	.np:hover, .np:focus-visible { background: var(--surface-hover); border-color: var(--border-strong); border-left-color: var(--hl-promise); }
	.np .who { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--text-faint); }
	.np .av { display: inline-grid; place-items: center; width: 18px; height: 18px; border-radius: 50%; background: var(--accent-dim); color: var(--accent); font-size: 9px; }
	.np .body { font-size: 14px; line-height: 1.5; color: var(--text-soft); white-space: pre-line; display: -webkit-box; -webkit-line-clamp: 4; line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
	.tools { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 0 16px 14px 60px; }
	.tool {
		height: 34px; padding: 0 10px; border-radius: var(--radius);
		border: 1px solid var(--border-strong); background: var(--surface); color: var(--text-soft);
		font-size: 12px; display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
	}
	.tool:hover { border-color: #3a4452; color: var(--text); }
	.tool.on { border-color: var(--c); }
	.sw { width: 12px; height: 12px; border-radius: 3px; background: var(--c); }
	.key { color: var(--text-faint); }
	.sep { width: 1px; height: 20px; background: var(--border-strong); margin: 0 4px; }

	.done-row { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; margin-top: 40px; }
	.readbtn { display: inline-flex; align-items: center; gap: 10px; height: 44px; padding: 0 16px; border-radius: var(--radius); border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font-size: 14px; cursor: pointer; }
	.readbtn .box { width: 20px; height: 20px; border-radius: 4px; border: 1.5px solid #3a4452; display: inline-flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 700; color: var(--accent-ink); }
	.readbtn.on { border-color: var(--accent-line); background: var(--accent-dim); color: var(--accent); }
	.readbtn.on .box { background: var(--accent); border-color: var(--accent); }
	.readbtn .key { color: var(--text-faint); font-size: 11px; }
	.cfm { font-size: 12px; text-decoration: none; }
	.foot { display: flex; justify-content: space-between; gap: 16px; margin-top: 24px; padding-top: 20px; border-top: 1px solid var(--border); }
	.footlink { display: flex; flex-direction: column; gap: 4px; color: var(--text); text-decoration: none; font-size: 15px; padding: 8px 0; }
	.footlink.right { text-align: right; }
	.footlink:hover { color: var(--accent); }
	.faint { color: var(--text-faint); font-size: 11px; }

	.toast {
		position: fixed; left: 50%; bottom: calc(48px + var(--mobile-nav-h)); transform: translateX(-50%); z-index: 50;
		padding: 8px 14px; border-radius: 6px; font-size: 12px;
		background: var(--surface-hover); border: 1px solid var(--border-strong); color: var(--text);
	}

	@media (max-width: 600px) {
		.reader { padding: 24px 12px 64px; }
		h1 { font-size: 30px; }
		.verse { gap: 12px; padding: 10px; }
		.text { font-size: calc(var(--read-size, 19px) - 2px); }
		.tools { padding: 0 10px 12px 10px; }
		.tool { height: 40px; }
	}
	.summary { margin: 4px auto 10px; max-width: 34em; text-align: center; font-family: var(--font-scripture); font-style: italic; font-size: calc(var(--read-size, 19px) - 3px); line-height: 1.55; color: var(--text-muted); }
</style>
