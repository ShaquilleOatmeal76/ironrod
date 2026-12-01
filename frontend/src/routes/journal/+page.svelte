<script>
	import '#lib/panel.css';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, refHref } from '#lib/api.js';
	import { session, refreshMe } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';
	import { localDay } from '#lib/time.js';
	import NoteEditor from '#lib/components/NoteEditor.svelte';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	const today = localDay();
	const day = $derived(page.url.searchParams.get('day') ?? today);
	const journal = $derived(session.me?.journal ?? { set_up: false, unlocked: false });

	// ---- set up / unlock ----
	let password = $state('');
	let recoveryInput = $state('');
	let needRecovery = $state(false);
	let newRecovery = $state('');
	let savedIt = $state(false);
	let gateErr = $state('');
	let busy = $state(false);

	async function setup(e) {
		e.preventDefault();
		busy = true;
		gateErr = '';
		try {
			newRecovery = (await api.journalSetup(password)).recovery_key;
			password = '';
		} catch (err) {
			gateErr = err.message;
		} finally {
			busy = false;
		}
	}

	async function finishSetup() {
		newRecovery = '';
		await refreshMe();
	}

	async function unlock(e) {
		e.preventDefault();
		busy = true;
		gateErr = '';
		try {
			await api.journalUnlock(password, needRecovery ? recoveryInput.trim() : null);
			password = recoveryInput = '';
			needRecovery = false;
			await refreshMe();
		} catch (err) {
			if (err.status === 409) needRecovery = true;
			gateErr = err.message;
		} finally {
			busy = false;
		}
	}

	async function lock() {
		await api.journalLock();
		entry = null;
		await refreshMe();
	}

	// ---- entries ----
	let days = $state(/** @type {string[]} */ ([]));
	let entry = $state(/** @type {any} */ (null));
	let loadErr = $state('');
	let savedAt = $state('');

	async function loadDays() {
		days = (await api.journalDays()).days;
	}

	$effect(() => {
		if (!journal.unlocked) return;
		const d = day;
		loadErr = '';
		entry = null;
		api.journalEntry(d).then(
			(r) => (entry = r),
			async (err) => {
				if (err.status === 423) await refreshMe(); // key forgotten (server restarted)
				else loadErr = err.message;
			}
		);
	});
	$effect(() => {
		if (journal.set_up) loadDays();
	});

	async function save(html) {
		await api.journalSave(day, html);
		savedAt = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
		await loadDays();
	}

	async function clearDay() {
		if (!confirm('Delete this day’s entry? This can’t be undone.')) return;
		await api.journalSave(day, '');
		entry = { day, html: '', updated_at: null };
		await loadDays();
	}

	const go = (d) => goto(`/journal?day=${d}`, { reset: false });

	// ---- calendar ----
	let monthOf = $state(today.slice(0, 7));
	$effect(() => {
		monthOf = day.slice(0, 7);
	});
	const cal = $derived.by(() => {
		const [y, m] = monthOf.split('-').map(Number);
		const first = new Date(y, m - 1, 1);
		const count = new Date(y, m, 0).getDate();
		const cells = Array(first.getDay()).fill(null);
		for (let i = 1; i <= count; i++) cells.push(localDay(new Date(y, m - 1, i)));
		return { cells, title: first.toLocaleDateString(undefined, { month: 'long', year: 'numeric' }) };
	});
	function shiftMonth(n) {
		const [y, m] = monthOf.split('-').map(Number);
		monthOf = localDay(new Date(y, m - 1 + n, 1)).slice(0, 7);
	}
	const has = $derived(new Set(days));

	const longDate = (d) => new Date(d + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' });

	// ---- search ----
	let q = $state('');
	let hits = $state(/** @type {any[] | null} */ (null));
	let timer;
	$effect(() => {
		const term = q.trim();
		clearTimeout(timer);
		if (!term) return void (hits = null);
		timer = setTimeout(async () => (hits = await api.journalSearch(term)), 250);
	});

	// verse chips in an entry open the verse
	async function onClick(e) {
		const chip = /** @type {HTMLElement} */ (e.target).closest('[data-type="verseRef"]');
		if (!chip || chip.closest('[contenteditable="true"]')) return;
		try {
			goto(refHref(await api.resolveRef(chip.getAttribute('data-label') ?? '')));
		} catch {
			/* unknown reference */
		}
	}
</script>

<svelte:head><title>Journal · Iron Rod</title></svelte:head>

{#if !journal.set_up || newRecovery}
	<div class="page narrow">
		<h1>Your journal</h1>
		<p class="lede mono">private · encrypted · never shared</p>
		<section class="panel">
			{#if newRecovery}
				<h2>Save your recovery key</h2>
				<p class="help">If your password is ever reset, this key is the <strong>only</strong> way to open your journal again. Not even the admin can recover it. Write it down or save it in a password manager.</p>
				<div class="secret">{newRecovery}</div>
				<label class="check"><input type="checkbox" bind:checked={savedIt} /> I saved my recovery key somewhere safe</label>
				<button class="btn" disabled={!savedIt} onclick={finishSetup}>Open my journal</button>
			{:else}
				<h2>Turn on your journal</h2>
				<p class="help">One entry per day, with the same editor as notes (@ links a verse). Entries are encrypted with a key that's locked by your password, so they're unreadable on the server's disk, and no one else on Iron Rod, admins included, can read them.</p>
				<form class="row" onsubmit={setup}>
					<input type="text" autocomplete="username" value={session.me?.username} hidden readonly />
					<label class="field">Confirm your password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
					<button class="btn" type="submit" disabled={busy}>{busy ? 'Setting up…' : 'Turn on journal'}</button>
				</form>
				{#if gateErr}<p class="err" role="alert">{gateErr}</p>{/if}
			{/if}
		</section>
	</div>
{:else if !journal.unlocked}
	<div class="page narrow">
		<h1>Your journal</h1>
		<p class="lede mono">locked · {days.length} {days.length === 1 ? 'entry' : 'entries'}</p>
		<section class="panel">
			<h2><span aria-hidden="true">🔒</span> Unlock</h2>
			<p class="help">
				{needRecovery
					? 'Your password was reset, so enter your new password and your recovery key. This only has to be done once.'
					: 'Enter your password to open your journal. It stays open until you sign out, lock it, or the server restarts.'}
			</p>
			<form class="row" onsubmit={unlock}>
				<input type="text" autocomplete="username" value={session.me?.username} hidden readonly />
				<label class="field">Password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
				{#if needRecovery}
					<label class="field">Recovery key<input bind:value={recoveryInput} class="mono" placeholder="XXXXX-XXXXX-…" autocapitalize="characters" spellcheck="false" required /></label>
				{/if}
				<button class="btn" type="submit" disabled={busy}>Unlock</button>
			</form>
			{#if gateErr}<p class="err" role="alert">{gateErr}</p>{/if}
		</section>
	</div>
{:else}
	<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
	<div class="journal" onclick={onClick}>
		<aside class="side">
			<div class="cal">
				<div class="cal-top">
					<button class="nav" aria-label="Previous month" onclick={() => shiftMonth(-1)}>‹</button>
					<span class="mono">{cal.title}</span>
					<button class="nav" aria-label="Next month" onclick={() => shiftMonth(1)}>›</button>
				</div>
				<div class="grid mono" aria-hidden="true">{#each ['S', 'M', 'T', 'W', 'T', 'F', 'S'] as d}<span class="dow">{d}</span>{/each}</div>
				<div class="grid">
					{#each cal.cells as c, i (c ?? `x${i}`)}
						{#if c}
							<button
								class="d mono"
								class:has={has.has(c)}
								class:sel={c === day}
								class:today={c === today}
								disabled={c > today}
								aria-label="{longDate(c)}{has.has(c) ? ', has entry' : ''}"
								aria-current={c === day ? 'date' : undefined}
								onclick={() => go(c)}
							>{Number(c.slice(8))}</button>
						{:else}<span></span>{/if}
					{/each}
				</div>
			</div>

			<label class="search">
				<span class="sr-only">Search journal</span>
				<span class="mono prompt" aria-hidden="true">/</span>
				<input type="search" bind:value={q} placeholder="search journal…" />
			</label>

			{#if hits}
				<ul class="list">
					{#each hits as h (h.day)}
						<li><button onclick={() => go(h.day)}><span class="mono dd">{h.day}</span><span class="snip">{h.snippet}</span></button></li>
					{:else}
						<li class="mono none">no matches</li>
					{/each}
				</ul>
			{:else}
				<div class="mono count">{days.length} {days.length === 1 ? 'entry' : 'entries'}</div>
				<ul class="list">
					{#each days.slice(0, 40) as d (d)}
						<li><button class:sel={d === day} onclick={() => go(d)}><span class="mono dd">{d}</span></button></li>
					{/each}
				</ul>
			{/if}

			<button class="btn ghost sm lockbtn" onclick={lock}>🔒 Lock journal</button>
		</aside>

		<section class="main">
			<header>
				<div>
					<h1>{day === today ? 'Today' : longDate(day).split(',')[0]}</h1>
					<p class="mono sub">{longDate(day)}</p>
				</div>
				<span class="grow"></span>
				{#if day !== today}<button class="btn ghost sm" onclick={() => go(today)}>Today</button>{/if}
			</header>

			{#if loadErr}<p class="err" role="alert">{loadErr}</p>{/if}
			{#if entry}
				{#key day}
					<NoteEditor
						html={entry.html}
						placeholder="What did you study, feel or learn today? @ links a verse"
						saveLabel={entry.html ? 'Save entry' : 'Save'}
						ariaLabel="Journal entry"
						footer={savedAt ? `saved ${savedAt} · encrypted` : 'only you can read this'}
						keepContent
						autofocus={day === today && !entry.html}
						onsave={save}
					/>
				{/key}
				{#if entry.html}
					<button class="link mono" onclick={clearDay}>delete this entry</button>
				{/if}
			{:else if !loadErr}
				<p class="mono faint">decrypting…</p>
			{/if}
		</section>
	</div>
{/if}

<style>
	.narrow { max-width: 620px; }
	.check { display: flex; align-items: center; gap: 8px; margin: 14px 0; font-size: 14px; color: var(--text-muted); }
	.check input { accent-color: var(--accent); width: 16px; height: 16px; }
	.journal { display: flex; gap: 28px; max-width: 1100px; margin: 0 auto; padding: 24px; }
	.side { width: 260px; flex: 0 0 260px; display: flex; flex-direction: column; gap: 14px; }
	.cal { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 10px; }
	.cal-top { display: flex; align-items: center; justify-content: space-between; font-size: 13px; margin-bottom: 6px; }
	.nav { border: 0; background: none; color: var(--text-muted); font-size: 18px; width: 30px; height: 30px; border-radius: 6px; cursor: pointer; }
	.nav:hover { background: var(--surface-hover); color: var(--text); }
	.grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; }
	.dow { text-align: center; font-size: 10px; color: var(--text-faint); padding: 2px 0; }
	.d {
		position: relative;
		aspect-ratio: 1;
		border: 1px solid transparent;
		border-radius: 6px;
		background: transparent;
		color: var(--text-muted);
		font-size: 12px;
		cursor: pointer;
	}
	.d:hover:not(:disabled) { background: var(--surface-hover); color: var(--text); }
	.d:disabled { opacity: 0.25; cursor: default; }
	.d.has { color: var(--accent); font-weight: 700; }
	.d.has::after { content: ''; position: absolute; left: 50%; bottom: 3px; width: 4px; height: 4px; margin-left: -2px; border-radius: 50%; background: var(--accent); }
	.d.today { border-color: var(--border-strong); }
	.d.sel { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	.search { display: flex; align-items: center; gap: 8px; height: 38px; padding: 0 10px; border: 1px solid var(--border-strong); border-radius: var(--radius); background: var(--surface); }
	.search input { flex: 1; border: 0; background: none; color: var(--text); font: 14px var(--font-ui); outline: none; min-width: 0; }
	.prompt { color: var(--accent); }
	.count { font-size: 11px; color: var(--text-faint); }
	.list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; max-height: 40vh; overflow-y: auto; }
	.list button { all: unset; box-sizing: border-box; display: flex; flex-direction: column; gap: 2px; width: 100%; padding: 6px 8px; border-radius: 6px; cursor: pointer; }
	.list button:hover, .list button.sel { background: var(--surface-hover); }
	.dd { font-size: 12px; color: var(--text-muted); }
	.snip { font-size: 12px; color: var(--text-faint); line-height: 1.4; }
	.none { font-size: 12px; color: var(--text-faint); padding: 6px 8px; }
	.lockbtn { align-self: flex-start; }
	.main { flex: 1; min-width: 0; }
	.main header { display: flex; align-items: flex-end; gap: 10px; margin-bottom: 14px; }
	.main h1 { margin: 0; font-size: 26px; font-family: var(--font-scripture); font-weight: 600; }
	.sub { margin: 4px 0 0; font-size: 12px; color: var(--text-faint); }
	.grow { flex: 1; }
	.faint { color: var(--text-faint); }
	.main :global(.area .editor) { min-height: 50vh; max-height: none; font-family: var(--font-scripture); font-size: 17px; line-height: 1.7; }
	.link { margin-top: 10px; border: 0; background: none; color: var(--text-faint); font-size: 11px; cursor: pointer; padding: 4px 0; }
	.link:hover { color: var(--hl-promise); }
	@media (max-width: 900px) {
		.journal { flex-direction: column-reverse; padding: 16px 14px 90px; gap: 20px; }
		.side { width: auto; flex: none; }
		.main :global(.area .editor) { min-height: 40vh; }
	}
</style>
