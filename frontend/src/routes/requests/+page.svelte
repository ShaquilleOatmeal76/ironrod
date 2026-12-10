<script>
	// Access requests from the landing page (theironrodproject.com).
	// Approve → a single-use invite link for that person, ready to text or email.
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

	let tab = $state('pending');
	let items = $state(/** @type {any[]|null} */ (null));
	let homes = $state(/** @type {any[]} */ ([]));
	let error = $state('');
	// the request being approved, and where they'll go
	let open = $state(/** @type {number|null} */ (null));
	let home = $state('');
	let newHome = $state('');
	let working = $state(false);
	// approved just now: { id, name, contact, link }
	let made = $state(/** @type {any} */ (null));
	let copied = $state(false);

	async function load() {
		error = '';
		try {
			items = await api.accessRequests(tab);
		} catch (e) {
			error = e.message;
		}
	}
	onMount(async () => {
		if (!isAdmin()) return goto('/account');
		homes = await api.people().catch(() => []);
		load();
	});
	$effect(() => {
		tab;
		items = null;
		load();
	});

	function start(r) {
		open = open === r.id ? null : r.id;
		home = '';
		newHome = r.name.split(' ').slice(-1)[0] ? `${r.name.split(' ').slice(-1)[0]}s` : '';
		made = null;
	}

	async function approve(r) {
		working = true;
		error = '';
		try {
			let hid = Number(home);
			if (home === 'new') {
				const h = await api.createHousehold(newHome.trim());
				hid = h.id;
				homes = await api.people();
			}
			const res = await api.approveAccess(r.id, hid);
			made = { ...res, id: r.id, link: `${location.origin}${res.path}` };
			copied = false;
			open = null;
			items = items?.filter((x) => x.id !== r.id) ?? null;
		} catch (e) {
			error = e.message;
		} finally {
			working = false;
		}
	}
	async function decline(r) {
		if (!confirm(`Decline ${r.name}'s request?`)) return;
		try {
			await api.declineAccess(r.id);
			items = items?.filter((x) => x.id !== r.id) ?? null;
		} catch (e) {
			error = e.message;
		}
	}
	async function forget(r) {
		if (!confirm(`Delete ${r.name}'s request and contact details for good?`)) return;
		await api.forgetAccess(r.id).catch((e) => (error = e.message));
		items = items?.filter((x) => x.id !== r.id) ?? null;
	}
	async function copy() {
		try {
			await navigator.clipboard.writeText(made.link);
			copied = true;
		} catch {
			/* select it by hand */
		}
	}
	const isEmail = (c) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(c);
	const isPhone = (c) => /^[+\d][\d\s().-]{6,}$/.test(c);
	const msgText = (m) => `Hi ${m.name.split(' ')[0]}! Here's your invite to Iron Rod (open within 7 days): ${m.link}`;
	const full = (ts) => (ts ? parseTs(ts).toLocaleString() : '');
</script>

<svelte:head><title>Access requests · Iron Rod</title></svelte:head>

<div class="page">
	<h1>Access requests</h1>
	<p class="lede mono">from the request form on theironrodproject.com · approving makes a one-use invite link</p>

	{#if made}
		<section class="panel made">
			<h2>Invite for {made.name}</h2>
			<p class="help">Send this to {made.contact}. It works once and expires in 7 days.</p>
			<div class="secret">{made.link}</div>
			<div class="row" style="margin-top:12px">
				<button class="btn" onclick={copy}>{copied ? 'Copied' : 'Copy link'}</button>
				{#if isEmail(made.contact)}
					<a class="btn ghost linkbtn" href="mailto:{made.contact}?subject={encodeURIComponent('Your Iron Rod invite')}&body={encodeURIComponent(msgText(made))}">Email it</a>
				{:else if isPhone(made.contact)}
					<a class="btn ghost linkbtn" href="sms:{made.contact.replace(/[^\d+]/g, '')}?&body={encodeURIComponent(msgText(made))}">Text it</a>
				{/if}
				<button class="btn ghost" onclick={() => (made = null)}>Done</button>
			</div>
		</section>
	{/if}

	<div class="tabs" role="tablist">
		{#each [['pending', 'Waiting'], ['approved', 'Approved'], ['declined', 'Declined']] as [k, label]}
			<button role="tab" aria-selected={tab === k} class:on={tab === k} onclick={() => (tab = k)}>{label}</button>
		{/each}
	</div>

	{#if error}<p class="err" role="alert">{error}</p>{/if}

	{#if items === null}
		<p class="dim mono">loading…</p>
	{:else}
		<ul class="reqs">
			{#each items as r (r.id)}
				<li class="panel">
					<div class="who">
						<span class="name">{r.name}</span>
						<span class="mono when" title={full(r.created_at)}>{ago(r.created_at)}</span>
					</div>
					<div class="mono contact">{r.contact}</div>
					{#if r.relation}<p class="rel"><span class="k mono">knows you as</span> {r.relation}</p>{/if}
					{#if r.message}<p class="msg">“{r.message}”</p>{/if}

					{#if tab === 'pending'}
						<div class="row actions">
							<button class="btn sm" onclick={() => start(r)}>{open === r.id ? 'Cancel' : 'Approve…'}</button>
							<button class="btn danger sm" onclick={() => decline(r)}>Decline</button>
						</div>
						{#if open === r.id}
							<div class="row approve">
								<label class="field">Which family do they join?
									<select bind:value={home}>
										<option value="" disabled>Choose…</option>
										{#each homes as h (h.id)}<option value={String(h.id)}>{h.name}</option>{/each}
										<option value="new">+ New family…</option>
									</select>
								</label>
								{#if home === 'new'}
									<label class="field">New family name<input bind:value={newHome} maxlength="60" /></label>
								{/if}
								<button class="btn" disabled={working || !home || (home === 'new' && !newHome.trim())} onclick={() => approve(r)}>
									{working ? 'Making invite…' : 'Approve & make invite'}
								</button>
							</div>
						{/if}
					{:else}
						<div class="row actions">
							<span class="mono dim">{tab} {ago(r.decided_at)}</span>
							<button class="btn ghost sm" onclick={() => forget(r)}>Delete details</button>
						</div>
					{/if}
				</li>
			{:else}
				<li class="dim mono none">// {tab === 'pending' ? 'no one waiting' : `nothing ${tab}`}</li>
			{/each}
		</ul>
	{/if}
</div>

<style>
	.tabs { display: flex; gap: 6px; margin-bottom: 14px; }
	.tabs button { height: 32px; padding: 0 14px; border-radius: 16px; border: 1px solid var(--border); background: none; color: var(--text-muted); font-size: 13px; cursor: pointer; }
	.tabs button.on { border-color: var(--accent-line); background: var(--accent-dim); color: var(--accent); }
	.reqs { list-style: none; margin: 0; padding: 0; }
	.reqs li.panel { margin-bottom: 10px; display: flex; flex-direction: column; gap: 6px; }
	.who { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
	.name { font-size: 17px; color: var(--text); font-weight: 600; }
	.when { font-size: 11px; color: var(--text-faint); }
	.contact { font-size: 13px; color: var(--accent); overflow-wrap: anywhere; }
	.rel, .msg { margin: 0; font-size: 14px; color: var(--text-soft); line-height: 1.5; }
	.msg { white-space: pre-wrap; }
	.k { font-size: 11px; color: var(--text-faint); margin-right: 4px; }
	.actions { margin-top: 6px; align-items: center; }
	.approve { margin-top: 6px; padding-top: 12px; border-top: 1px solid var(--border); }
	.made { border-color: var(--accent-line); }
	.linkbtn { display: inline-flex; align-items: center; text-decoration: none; }
	.dim { color: var(--text-faint); font-size: 12px; }
	.none { padding: 10px 4px; }
</style>
