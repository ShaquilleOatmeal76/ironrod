<script>
	import '#lib/panel.css';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { api } from '#lib/api.js';
	import { isAdmin } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';
	import { ago, parseTs } from '#lib/time.js';
	import { eventName, eventDetail, VIA } from '#lib/events.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	let items = $state(/** @type {any[]} */ ([]));
	let summary = $state(/** @type {any} */ (null));
	let next = $state(/** @type {number|null} */ (null));
	let outcome = $state('');
	let q = $state('');
	let loading = $state(false);
	let error = $state('');
	let timer;

	async function load(more = false) {
		loading = true;
		error = '';
		try {
			const r = await api.securityLog({ outcome, q: q.trim(), before: more ? next : null, limit: 100 });
			items = more ? [...items, ...r.items] : r.items;
			next = r.next;
			summary = r.summary;
		} catch (e) {
			error = e.message;
		} finally {
			loading = false;
		}
	}

	onMount(() => {
		if (!isAdmin()) goto('/account');
		else load();
	});

	$effect(() => {
		outcome;
		q;
		clearTimeout(timer);
		timer = setTimeout(() => isAdmin() && load(), 250);
	});

	const who = (e) => e.user_name ?? (e.username ? `“${e.username}”` : '—');
	const full = (ts) => parseTs(ts).toLocaleString();
</script>

<svelte:head><title>Security log · Iron Rod</title></svelte:head>

<div class="page wide">
	<h1>Security log</h1>
	<p class="lede mono">sign-ins, failures and account changes · kept 180 days · also in /data/logs/security.jsonl · <a href="/backups">backups →</a></p>

	{#if summary}
		<div class="stats">
			<div class="stat" class:warn={summary.failed_24h > 10}>
				<span class="n mono">{summary.failed_24h}</span><span>failed sign-ins, last 24h</span>
			</div>
			<div class="stat" class:warn={summary.blocked_24h > 0}>
				<span class="n mono">{summary.blocked_24h}</span><span>blocked (too many tries), last 24h</span>
			</div>
			<div class="stat">
				<span class="n mono">{summary.internet_signins_7d}</span><span>sign-ins from the internet, last 7 days</span>
			</div>
		</div>
		{#if summary.addresses_failing_24h.length}
			<p class="help">
				Most failures today from:
				{#each summary.addresses_failing_24h as a, i}{i ? ', ' : ' '}<button class="ipbtn mono" onclick={() => (q = a.ip)}>{a.ip}</button> ({a.count}){/each}.
				A handful from your family's addresses is normal typos. Many from one unknown address is someone guessing, and the limits are slowing them down.
			</p>
		{/if}
	{/if}

	<div class="filters">
		<div class="seg" role="radiogroup" aria-label="Show">
			{#each [['', 'Everything'], ['problems', 'Problems only'], ['ok', 'Successes']] as [v, label]}
				<button class="mono" class:on={outcome === v} role="radio" aria-checked={outcome === v} onclick={() => (outcome = v)}>{label}</button>
			{/each}
		</div>
		<input class="inp" type="search" bind:value={q} placeholder="filter by username, address or event…" aria-label="Filter" />
	</div>

	{#if error}<p class="err" role="alert">{error}</p>{/if}

	<div class="tablewrap">
		<table class="log">
			<thead><tr><th>when</th><th>what</th><th>who</th><th>result</th><th>from</th></tr></thead>
			<tbody>
				{#each items as e (e.id)}
					<tr class={e.outcome}>
						<td class="mono when" title={full(e.at)}>{ago(e.at)}</td>
						<td>
							<strong>{eventName(e.event)}</strong>
							{#if eventDetail(e)}<span class="det">{eventDetail(e)}</span>{/if}
							{#if e.actor_name && e.actor_id !== e.user_id}<span class="det">by {e.actor_name}</span>{/if}
						</td>
						<td>{who(e)}</td>
						<td><span class="badge mono {e.outcome}">{e.outcome}</span></td>
						<td class="from">
							<span class="mono">{VIA[e.via] ?? e.via ?? ''}</span>
							<span class="mono dim">{e.ip ?? ''}</span>
							<span class="dim">{e.device}</span>
						</td>
					</tr>
				{:else}
					{#if !loading}<tr><td colspan="5" class="dim mono">// nothing here</td></tr>{/if}
				{/each}
			</tbody>
		</table>
	</div>
	{#if next}<button class="btn ghost" style="margin-top:12px" disabled={loading} onclick={() => load(true)}>Load older</button>{/if}
</div>

<style>
	.wide { max-width: 1040px; }
	.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; margin-bottom: 14px; }
	.stat { display: flex; flex-direction: column; gap: 4px; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; font-size: 13px; color: var(--text-muted); }
	.stat .n { font-size: 26px; color: var(--text); font-weight: 600; }
	.stat.warn { border-color: #5a3a1a; }
	.stat.warn .n { color: var(--hl-promise); }
	.ipbtn { all: unset; color: var(--accent); cursor: pointer; }
	.filters { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 6px 0 12px; }
	.filters .inp { flex: 1 1 240px; }
	.seg { display: flex; gap: 4px; }
	.seg button { height: 32px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: 16px; background: transparent; color: var(--text-muted); font-size: 12px; cursor: pointer; }
	.seg button.on { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	.tablewrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; }
	.log { width: 100%; border-collapse: collapse; font-size: 13px; min-width: 720px; }
	.log th { text-align: left; font: 500 11px var(--font-mono); color: var(--text-faint); padding: 10px 12px; border-bottom: 1px solid var(--border); background: var(--bg-raised); }
	.log td { padding: 9px 12px; border-bottom: 1px solid var(--border); vertical-align: top; color: var(--text-soft); }
	.log tr.fail td, .log tr.blocked td { background: #1d150c55; }
	.when { white-space: nowrap; color: var(--text-muted); font-size: 12px; }
	.det { display: block; font-size: 12px; color: var(--text-faint); }
	.from { display: flex; flex-direction: column; gap: 1px; font-size: 12px; }
	.dim { color: var(--text-faint); }
	.badge { font-size: 10px; padding: 1px 8px; border-radius: 10px; border: 1px solid var(--border-strong); }
	.badge.ok { color: var(--accent); border-color: var(--accent-line); }
	.badge.fail { color: var(--hl-promise); border-color: #5a3a1a; }
	.badge.blocked { color: #ff8a8a; border-color: #5a2323; }
</style>
