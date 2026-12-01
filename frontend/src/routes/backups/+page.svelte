<script>
	import '#lib/panel.css';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { api } from '#lib/api.js';
	import { isAdmin } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';
	import { ago, parseTs } from '#lib/time.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	let info = $state(/** @type {any} */ (null));
	let error = $state('');
	let working = $state(false);
	let msg = $state('');
	// which backup is asking for the password, and what's typed
	let asking = $state(/** @type {string|null} */ (null));
	let password = $state('');
	let dlErr = $state('');
	let downloading = $state(false);

	async function load() {
		try {
			info = await api.backups();
		} catch (e) {
			error = e.message;
		}
	}

	onMount(() => {
		if (!isAdmin()) goto('/account');
		else load();
	});

	async function now() {
		working = true;
		msg = error = '';
		try {
			const m = await api.backupNow();
			msg = m.check === 'ok' ? `Done: ${m.name} (${size(m.size)}), checked and healthy.` : `Made ${m.name}, but the check said: ${m.check}`;
			await load();
		} catch (e) {
			error = e.message;
		} finally {
			working = false;
		}
	}

	async function download(e) {
		e.preventDefault();
		if (!asking) return;
		downloading = true;
		dlErr = '';
		try {
			await api.downloadBackup(asking, password);
			asking = null;
			password = '';
		} catch (err) {
			dlErr = err.message;
		} finally {
			downloading = false;
		}
	}

	function size(n) {
		if (n == null) return '';
		if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
		return `${(n / 1024 / 1024).toFixed(1)} MB`;
	}
	const full = (ts) => (ts ? parseTs(ts).toLocaleString() : '');
	const stale = $derived(info?.last && Date.now() - parseTs(info.last).getTime() > 36 * 3600 * 1000);
</script>

<svelte:head><title>Backups · Iron Rod</title></svelte:head>

<div class="page">
	<h1>Backups</h1>
	<p class="lede mono">a full copy of the database every {info?.every_hours ?? 24}h · kept {info?.keep_days ?? 14} days · /data/backups</p>

	{#if info && !info.enabled}
		<p class="warnbox">Automatic backups are turned off (IRONROD_BACKUPS=0). You can still make one by hand.</p>
	{:else if info && !info.last}
		<p class="warnbox">No backups yet. The first one runs a minute after Iron Rod starts, or make one now.</p>
	{:else if stale}
		<p class="warnbox">The last backup is more than a day and a half old. Check the server log: <span class="mono">docker compose logs ironrod | grep backup</span></p>
	{/if}

	<section class="panel">
		<h2>Status</h2>
		{#if info}
			<div class="facts">
				<div><span class="k mono">last</span><span title={full(info.last)}>{info.last ? ago(info.last) : 'never'}</span></div>
				<div><span class="k mono">next</span><span title={full(info.next)}>{info.next ? full(info.next) : 'soon'}</span></div>
				<div><span class="k mono">copies</span><span>{info.items.length}</span></div>
			</div>
		{/if}
		<div class="row" style="margin-top:14px">
			<button class="btn" onclick={now} disabled={working}>{working ? 'Backing up…' : 'Back up now'}</button>
		</div>
		{#if msg}<p class="ok">{msg}</p>{/if}
		{#if error}<p class="err" role="alert">{error}</p>{/if}
	</section>

	<section class="panel">
		<h2>Copies on the server</h2>
		<p class="help">
			These sit on the same disk as Iron Rod, so they protect against mistakes and bad updates but not a dead drive.
			Keep a copy somewhere else too: download one now and then, or set up the automatic pull in <span class="mono">docs/BACKUPS.md</span>.
		</p>
		<ul class="list">
			{#each info?.items ?? [] as b (b.name)}
				<li>
					<div class="main">
						<span class="mono name">{b.name}</span>
						<span class="meta">
							<span title={full(b.created)}>{ago(b.created)}</span> · {size(b.size)} · {b.reason}
							{#if b.counts?.notes != null}· {b.counts.notes} notes{/if}
							{#if b.check === 'ok'}<span class="good mono">✓ checked</span>{:else if b.check}<span class="bad mono">⚠ {b.check}</span>{/if}
						</span>
					</div>
					<button class="btn ghost sm" onclick={() => { asking = asking === b.name ? null : b.name; password = ''; dlErr = ''; }}>
						{asking === b.name ? 'Cancel' : 'Download'}
					</button>
					{#if asking === b.name}
						<form class="row ask" onsubmit={download}>
							<input type="text" autocomplete="username" hidden readonly />
							<label class="field">Your password (backups hold everyone's notes)
								<!-- svelte-ignore a11y_autofocus -->
								<input type="password" bind:value={password} autocomplete="current-password" required autofocus />
							</label>
							<button class="btn" type="submit" disabled={downloading || !password}>{downloading ? 'Downloading…' : 'Download'}</button>
						</form>
						{#if dlErr}<p class="err" role="alert">{dlErr}</p>{/if}
					{/if}
				</li>
			{:else}
				<li class="dim mono">// none yet</li>
			{/each}
		</ul>
	</section>

	<section class="panel">
		<h2>Restoring</h2>
		<p class="help">
			Restoring replaces everything with the copy, so it's done on the server, not here. In short: stop Iron Rod,
			unzip the copy over <span class="mono">data/ironrod.db</span>, delete <span class="mono">ironrod.db-wal</span> and
			<span class="mono">ironrod.db-shm</span>, start it again. Exact commands are in <span class="mono">docs/BACKUPS.md</span>.
		</p>
	</section>
</div>

<style>
	.warnbox { background: #2a1d0b; border: 1px solid #5a3a1a; color: #f3d6a8; border-radius: 8px; padding: 10px 14px; font-size: 14px; margin: -8px 0 18px; }
	.facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; }
	.facts div { display: flex; flex-direction: column; gap: 2px; font-size: 14px; color: var(--text-soft); }
	.k { font-size: 11px; color: var(--text-faint); }
	.list { list-style: none; margin: 0; padding: 0; }
	.list li { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 10px 0; border-top: 1px solid var(--border); }
	.list li:first-child { border-top: 0; }
	.main { flex: 1 1 260px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
	.name { font-size: 12.5px; color: var(--text); overflow-wrap: anywhere; }
	.meta { font-size: 12px; color: var(--text-faint); }
	.good { color: var(--accent); margin-left: 6px; }
	.bad { color: var(--hl-promise); margin-left: 6px; }
	.ask { flex-basis: 100%; }
	.dim { color: var(--text-faint); font-size: 12px; }
</style>
