<script>
	// Add content (admins): bring talks, lessons, study helps, hymns and books into
	// the library, and the one-time upgrades for things imported earlier.
	import '#lib/panel.css';
	import { onMount, onDestroy } from 'svelte';
	import { goto } from '$app/navigation';
	import { api } from '#lib/api.js';
	import { isAdmin } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});
	onMount(() => {
		if (!isAdmin()) goto('/library');
	});
	const thisYear = new Date().getFullYear();
	let jobs = $state(/** @type {any[]} */ ([]));

	// --- importing ---
	let kind = $state('conference');
	let year = $state(thisYear - (new Date().getMonth() < 4 ? 1 : 0));
	let month = $state(new Date().getMonth() >= 9 ? 10 : 4);
	let cfmYear = $state(thisYear);
	let urls = $state('');
	let bookUrl = $state('');
	const G = 'https://www.churchofjesuschrist.org/study';
	const PRESETS = [
		['Guide to the Scriptures', `${G}/scriptures/gs`, '~1,000 entries'],
		['Bible Dictionary', `${G}/scriptures/bd`, '~1,300 entries'],
		['Topical Guide', `${G}/scriptures/tg`, '~3,500 entries'],
		['Hymns', `${G}/manual/hymns`, '341 hymns'],
		['Preach My Gospel', `${G}/manual/preach-my-gospel-2023`, '~25 pages']
	];
	async function addSummaries() {
		importError = '';
		try {
			await api.startImport({ kind: 'summaries' });
			await refreshJobs();
			poll ??= setInterval(refreshJobs, 1500);
		} catch (err) {
			importError = err.message;
		}
	}
	let importError = $state('');
	let poll;

	let missingExtras = $state(0);
	let missingSummaries = $state(0);
	const checkExtras = () => api.libraryStatus().then((r) => ((missingExtras = r.missing_extras), (missingSummaries = r.missing_summaries)), () => {});
	checkExtras();
	async function addExtras() {
		importError = '';
		try {
			await api.startImport({ kind: 'extras' });
			await refreshJobs();
			poll ??= setInterval(refreshJobs, 1500);
		} catch (err) {
			importError = err.message;
		}
	}

	async function refreshJobs() {
		jobs = await api.importJobs();
		const running = jobs.some((j) => j.state === 'running');
		if (!running && poll) {
			clearInterval(poll);
			poll = null;
			checkExtras();
		}
	}
	refreshJobs();
	onDestroy(() => clearInterval(poll));

	async function startImport(e) {
		e.preventDefault();
		importError = '';
		const body =
			kind === 'conference' ? { kind, year: Number(year), month: Number(month) }
			: kind === 'cfm' ? { kind, year: Number(cfmYear) }
			: kind === 'book' ? { kind, url: bookUrl }
			: { kind, urls: urls.split(/\s+/).filter(Boolean) };
		try {
			await api.startImport(body);
			if (kind === 'byu') urls = '';
			await refreshJobs();
			poll ??= setInterval(refreshJobs, 1500);
		} catch (err) {
			importError = err.message;
		}
	}

	function jobLabel(j) {
		if (j.kind === 'conference') return `${j.params.month === 4 ? 'April' : 'October'} ${j.params.year} conference`;
		if (j.kind === 'cfm') return `Come Follow Me ${j.params.year}`;
		if (j.kind === 'extras') return 'Footnotes & links for earlier imports';
		if (j.kind === 'summaries') return 'Chapter summaries';
		if (j.kind === 'book') return j.params.uri.split('/').filter(Boolean).join(' / ');
		return `${j.params.urls.length} BYU ${j.params.urls.length === 1 ? 'speech' : 'speeches'}`;
	}

	const years = Array.from({ length: thisYear - 1970 }, (_, i) => thisYear - i);
</script>

<svelte:head><title>Add content · Iron Rod</title></svelte:head>

<div class="wrap">
	<a class="back mono" href="/library">← library</a>
	<h1>Add content</h1>
	<p class="lede">Bring talks, lessons, study helps, hymns and Church books into everyone's <a href="/library">Library</a>. Imports run in the background; you can leave this page.</p>
		<section class="import" aria-labelledby="imp">
		<h2 id="imp" class="mono">IMPORT</h2>
		{#if missingSummaries > 0}
			<div class="upgrade">
				<p><strong>Chapter summaries</strong>: the short italic summary at the top of each scripture chapter. Fetches {missingSummaries.toLocaleString()} chapters, one a second (about half an hour), in the background.</p>
				<button class="go" onclick={addSummaries} disabled={jobs.some((j) => j.state === 'running' && j.kind === 'summaries')}>Add summaries</button>
			</div>
		{/if}
		{#if missingExtras > 0}
			<div class="upgrade">
				<p><strong>{missingExtras} talks and lessons</strong> were imported before Iron Rod kept their footnotes and links. Add them so references open in place and lessons list their talks. Your highlights and notes stay as they are.</p>
				<button class="go" onclick={addExtras} disabled={jobs.some((j) => j.state === 'running' && j.kind === 'extras')}>Add footnotes &amp; links</button>
			</div>
		{/if}
		<div class="kinds" role="radiogroup" aria-label="What to import">
			{#each [['conference', 'General Conference'], ['cfm', 'Come Follow Me'], ['book', 'Books & study helps'], ['byu', 'BYU Speeches']] as [k, label]}
				<button role="radio" aria-checked={kind === k} class:on={kind === k} onclick={() => (kind = k)}>{label}</button>
			{/each}
		</div>
		<form onsubmit={startImport}>
			{#if kind === 'conference'}
				<div class="row">
					<label>Year <select bind:value={year}>{#each years as y}<option value={y}>{y}</option>{/each}</select></label>
					<label>Session <select bind:value={month}><option value={4}>April</option><option value={10}>October</option></select></label>
				</div>
				<p class="note">About 35 talks. Takes a minute or two; it waits a second between requests to be polite.</p>
			{:else if kind === 'cfm'}
				<div class="row">
					<label>Year <select bind:value={cfmYear}>{#each years.filter((y) => y >= 2023).concat(thisYear + 1).sort((a, b) => b - a) as y}<option value={y}>{y}</option>{/each}</select></label>
				</div>
				<p class="note">Imports every weekly lesson with its dates and reading, so it can drive a Come Follow Me plan.</p>
			{:else if kind === 'book'}
				<div class="presets" role="group" aria-label="Pick one">
					{#each PRESETS as [label, url, note]}
						<button type="button" class:on={bookUrl === url} onclick={() => (bookUrl = url)}><span>{label}</span><span class="mono pn">{note}</span></button>
					{/each}
				</div>
				<label class="full">…or paste any Gospel Library link (a book, manual or magazine issue)
					<input bind:value={bookUrl} placeholder="https://www.churchofjesuschrist.org/study/manual/…" />
				</label>
				<p class="note">Open the book in Gospel Library on the web, copy the address, paste it here. Iron Rod imports every page in its table of contents, one a second, so big books take a while (the Topical Guide is about an hour). Scripture references inside become tappable.</p>
			{:else}
				<label class="full">Speech links (one per line)
					<textarea bind:value={urls} rows="4" placeholder="https://speeches.byu.edu/talks/speaker-name/speech-title/"></textarea>
				</label>
			{/if}
			{#if importError}<p class="err" role="alert">{importError}</p>{/if}
			<button class="go" disabled={jobs.some((j) => j.state === 'running' && j.kind === kind)}>Import</button>
		</form>

		{#if jobs.length}
			<ul class="jobs">
				{#each jobs as j (j.id)}
					<li class="job s-{j.state}">
						<div class="top"><span>{jobLabel(j)}</span><span class="mono st">{j.state === 'running' ? `${j.done}/${j.total || '…'}` : j.state === 'done' ? `✓ ${j.added} new` : 'failed'}</span></div>
						{#if j.state === 'running'}
							<div class="bar"><div style="width:{j.total ? (100 * j.done) / j.total : 4}%"></div></div>
							<div class="mono msg">{j.message}</div>
						{:else if j.error}
							<div class="mono msg err">{j.error}</div>
						{/if}
					</li>
				{/each}
			</ul>
		{/if}
		<p class="fine">Talks and lessons are © Intellectual Reserve, Inc. and BYU. Iron Rod keeps them on your server for personal study and never puts them in the code repo.</p>
	</section>
</div>

<style>
	.presets { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 6px; margin-bottom: 10px; }
	.presets button { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; padding: 10px 12px; border-radius: 8px; border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font-size: 14px; cursor: pointer; text-align: left; }
	.presets button.on { border-color: var(--accent); background: var(--accent-dim); }
	.pn { font-size: 11px; color: var(--text-faint); }
	.upgrade { border: 1px solid var(--accent-line); background: var(--accent-dim); border-radius: 10px; padding: 12px 14px; margin-bottom: 14px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
	.upgrade p { margin: 0; flex: 1 1 320px; font-size: 14px; color: var(--text-soft); }
	.wrap { max-width: 880px; margin: 0 auto; padding: 36px 24px 80px; display: flex; flex-direction: column; gap: 18px; }
	h1 { margin: 0; font-family: var(--font-scripture); font-weight: 600; font-size: 36px; }
	h2 { margin: 0 0 10px; font-size: 12px; letter-spacing: 0.12em; color: var(--text-faint); font-weight: 500; }
	.back { font-size: 12px; text-decoration: none; }
	.import { border-top: 1px solid var(--border); padding-top: 22px; display: flex; flex-direction: column; gap: 12px; }
	.kinds { display: flex; flex-wrap: wrap; gap: 6px; }
	.kinds button { height: 36px; padding: 0 12px; border-radius: var(--radius); border: 1px solid var(--border); background: none; color: var(--text-muted); font-size: 13px; cursor: pointer; }
	.kinds button.on { border-color: var(--accent-line); background: var(--accent-dim); color: var(--accent); }
	form { display: flex; flex-direction: column; gap: 10px; }
	.row { display: flex; flex-wrap: wrap; gap: 12px; }
	label { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--text-faint); font-family: var(--font-mono); }
	label.full { width: 100%; }
	select, textarea { background: var(--surface); border: 1px solid var(--border-strong); border-radius: var(--radius); color: var(--text); font: 14px var(--font-ui); padding: 8px 10px; min-width: 140px; }
	select { height: 40px; }
	textarea { font-family: var(--font-mono); font-size: 13px; resize: vertical; }
	.note { margin: 0; font-size: 13px; color: var(--text-faint); }
	.go { align-self: flex-start; height: 40px; padding: 0 18px; border: 0; border-radius: var(--radius); background: var(--accent); color: var(--accent-ink); font-weight: 600; cursor: pointer; }
	.go:disabled { opacity: 0.4; cursor: default; }
	.err { color: var(--hl-promise); margin: 0; font-size: 13px; }
	.jobs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
	.job { padding: 10px 12px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); font-size: 14px; }
	.job .top { display: flex; justify-content: space-between; gap: 12px; }
	.st { font-size: 12px; color: var(--text-faint); }
	.s-done .st { color: var(--accent); }
	.s-error .st { color: var(--hl-promise); }
	.bar { height: 4px; background: var(--border); border-radius: 2px; margin: 8px 0 6px; overflow: hidden; }
	.bar div { height: 100%; background: var(--accent); transition: width 0.3s; }
	.msg { font-size: 11px; color: var(--text-faint); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.fine { font-size: 12px; color: var(--text-faint); margin: 4px 0 0; }

	.lede { margin: 0; color: var(--text-muted); font-size: 15px; }
</style>
