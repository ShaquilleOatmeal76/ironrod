<script>
	import '#lib/panel.css';
	import { onMount } from 'svelte';
	import { api } from '#lib/api.js';
	import { session, isAdmin, refreshMe } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	let households = $state(/** @type {any[]} */ ([]));
	let groups = $state(/** @type {any[]} */ ([]));
	let invites = $state(/** @type {any[]} */ ([]));
	let error = $state('');
	let loaded = $state(false);

	const everyone = $derived(households.flatMap((h) => h.members.filter((m) => m.active).map((m) => ({ ...m, household: h.name }))));

	async function load() {
		error = '';
		try {
			[households, groups] = await Promise.all([api.people(), api.groups()]);
			if (isAdmin()) invites = await api.invites();
			loaded = true;
		} catch (e) {
			error = e.message;
		}
	}
	onMount(load);

	// ---- invites (admin) ----
	let invHousehold = $state(/** @type {number|string} */ (''));
	let newHouseholdName = $state('');
	let invUses = $state(5);
	let invNote = $state('');
	let invLink = $state('');
	let copied = $state(false);
	$effect(() => {
		if (invHousehold === '' && session.me) invHousehold = session.me.household_id;
	});

	async function createInvite(e) {
		e.preventDefault();
		error = '';
		try {
			let hid = invHousehold;
			if (hid === 'new') {
				hid = (await api.createHousehold(newHouseholdName.trim())).id;
				newHouseholdName = '';
				invHousehold = hid;
			}
			const r = await api.createInvite(Number(hid), Number(invUses), invNote.trim() || null);
			invLink = `${window.location.origin}${r.path}`;
			copied = false;
			invNote = '';
			await load();
		} catch (err) {
			error = err.message;
		}
	}

	async function copy() {
		try {
			await navigator.clipboard.writeText(invLink);
			copied = true;
		} catch {
			/* clipboard blocked; the link is selectable */
		}
	}

	async function revoke(id) {
		await api.revokeInvite(id);
		await load();
	}

	// ---- households (admin) ----
	let renaming = $state(/** @type {number|null} */ (null));
	let renameTo = $state('');
	// problems with households/people show inside the People box, where you're looking
	let peopleErr = $state('');
	let peopleMsg = $state('');
	async function attempt(fn, done = '') {
		peopleErr = peopleMsg = '';
		try {
			await fn();
			peopleMsg = done;
			await load();
			await refreshMe();
			return true;
		} catch (e) {
			peopleErr = e.message;
			return false;
		}
	}
	async function rename(h) {
		if (await attempt(() => api.renameHousehold(h.id, renameTo.trim()))) renaming = null;
	}
	let adding = $state(false);
	let newName = $state('');
	async function addHousehold(e) {
		e.preventDefault();
		const name = newName.trim();
		if (await attempt(() => api.createHousehold(name), `Made “${name}”. Move people into it, or send an invite for it below.`)) {
			adding = false;
			newName = '';
		}
	}
	async function removeHousehold(h) {
		if (!confirm(`Delete the empty household “${h.name}”? Any unused invite links for it stop working.`)) return;
		await attempt(() => api.deleteHousehold(h.id), `Deleted “${h.name}”.`);
	}
	async function move(m, from, select) {
		const to = households.find((o) => o.id === Number(select.value));
		if (!to || to.id === from.id) return;
		const who = m.id === session.me?.id ? 'yourself' : m.name;
		const ok = confirm(
			`Move ${who} from “${from.name}” to “${to.name}”?\n\n` +
				`• Notes shared with “household” will be seen by ${to.name} instead of ${from.name}, both ways.\n` +
				`• Notes shared with everyone or with groups don't change. Journals are never shared.`
		);
		if (!ok) {
			select.value = String(from.id);
			return;
		}
		if (!(await attempt(() => api.adminUpdateUser(m.id, { household_id: to.id }), `Moved ${m.name} to ${to.name}.`))) select.value = String(from.id);
	}

	// ---- people (admin) ----
	let tempPw = $state(/** @type {{ name: string, pw: string } | null} */ (null));
	async function adminSet(m, body) {
		error = '';
		try {
			await api.adminUpdateUser(m.id, body);
			await load();
		} catch (e) {
			error = e.message;
		}
	}
	async function resetPw(m) {
		if (!confirm(`Reset ${m.name}'s password? They'll need their journal recovery key to open their journal afterward.`)) return;
		const r = await api.adminResetPassword(m.id);
		tempPw = { name: m.name, pw: r.temporary_password };
	}

	async function reset2fa(m) {
		if (!confirm(`Turn off two-step sign-in for ${m.name}? Use this if they lost their phone and their recovery codes. They can sign in with just their password, then turn it back on.`)) return;
		error = '';
		try {
			await api.adminResetTwoFactor(m.id);
			await load();
		} catch (e) {
			error = e.message;
		}
	}

	// ---- groups ----
	let editing = $state(/** @type {any} */ (null)); // { id?, name, member_ids: Set }
	function startGroup(g = null) {
		editing = g
			? { id: g.id, name: g.name, member_ids: g.members.map((m) => m.id) }
			: { id: null, name: '', member_ids: [session.me.id] };
	}
	function toggleMember(id) {
		const ids = editing.member_ids;
		editing.member_ids = ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id];
	}
	async function saveGroup(e) {
		e.preventDefault();
		error = '';
		try {
			if (editing.id) await api.updateGroup(editing.id, editing.name.trim(), editing.member_ids);
			else await api.createGroup(editing.name.trim(), editing.member_ids);
			editing = null;
			await load();
			await refreshMe(); // the note editor's group list comes from "me"
		} catch (err) {
			error = err.message;
		}
	}
	async function removeGroup(g) {
		if (!confirm(`Delete the group "${g.name}"? Notes shared only with it become private.`)) return;
		await api.deleteGroup(g.id);
		await load();
		await refreshMe();
	}
	const canEdit = (g) => g.created_by === session.me?.id || isAdmin();
</script>

<svelte:head><title>Family · Iron Rod</title></svelte:head>

<div class="page">
	<h1>Family</h1>
	<p class="lede mono">households see each other's shared notes · groups reach across households{#if isAdmin()} · <a href="/security">security log →</a>{/if}</p>

	{#if error}<p class="err" role="alert">{error}</p>{/if}

	{#if tempPw}
		<section class="panel">
			<h2>Temporary password for {tempPw.name}</h2>
			<p class="help">Give this to them in person or by text. They should change it under Account after signing in, then unlock their journal with their recovery key.</p>
			<div class="secret">{tempPw.pw}</div>
			<div class="row" style="margin-top:10px"><button class="btn ghost sm" onclick={() => (tempPw = null)}>Done</button></div>
		</section>
	{/if}

	<section class="panel">
		<div class="hh-top">
			<h2 style="margin:0">People</h2>
			<span class="grow"></span>
			{#if isAdmin() && !adding}<button class="btn ghost sm" onclick={() => { adding = true; peopleMsg = peopleErr = ''; }}>+ New household</button>{/if}
		</div>
		<p class="help">Notes set to your household are visible to everyone in it. Your journal is never shared.{#if isAdmin()}{" "}As admin you can add households and move people between them under <strong>manage</strong>.{/if}</p>
		{#if adding}
			<form class="row newhh" onsubmit={addHousehold}>
				<label class="field">New household name
					<!-- svelte-ignore a11y_autofocus -->
					<input bind:value={newName} placeholder="e.g. Mom & Dad" maxlength="60" required autofocus />
				</label>
				<button class="btn" type="submit" disabled={!newName.trim()}>Create</button>
				<button class="btn ghost" type="button" onclick={() => { adding = false; newName = ''; }}>Cancel</button>
			</form>
		{/if}
		{#if peopleErr}<p class="err" role="alert">{peopleErr}</p>{/if}
		{#if peopleMsg}<p class="ok" role="status">{peopleMsg}</p>{/if}
		{#each households as h (h.id)}
			<div class="hh">
				<div class="hh-top">
					{#if renaming === h.id}
						<input class="inp" bind:value={renameTo} maxlength="60" aria-label="Household name" />
						<button class="btn sm" disabled={!renameTo.trim()} onclick={() => rename(h)}>Save</button>
						<button class="btn ghost sm" onclick={() => (renaming = null)}>Cancel</button>
					{:else}
						<span class="hh-name">{h.name}</span>
						{#if h.id === session.me?.household_id}<span class="badge mono">yours</span>{/if}
						<span class="grow"></span>
						{#if isAdmin()}
							<button class="link mono" onclick={() => { renaming = h.id; renameTo = h.name; }}>rename</button>
							{#if h.empty}<button class="link mono danger" onclick={() => removeHousehold(h)}>delete</button>{/if}
						{/if}
					{/if}
				</div>
				{#if !h.members.length}<p class="help mono">// no one yet. move someone in, or send an invite for this household</p>{/if}
				<ul class="members">
					{#each h.members as m (m.id)}
						<li class:inactive={!m.active}>
							<span class="av mono" class:me={m.id === session.me?.id}>{m.initials}</span>
							<span class="nm">{m.name}{m.id === session.me?.id ? ' (you)' : ''}</span>
							<span class="mono faint">@{m.username}</span>
							{#if m.role === 'admin'}<span class="badge mono">admin</span>{/if}
							{#if m.two_factor}<span class="badge mono" title="Two-step sign-in is on">2-step</span>{/if}
							{#if !m.active}<span class="badge off mono">deactivated</span>{/if}
							<span class="grow"></span>
							{#if isAdmin()}
								<details class="actions">
									<summary class="link mono">manage</summary>
									<div class="menu">
										<label class="field">Move to household
											<select value={h.id} onchange={(e) => move(m, h, e.currentTarget)}>
												{#each households as o (o.id)}<option value={o.id}>{o.name}</option>{/each}
											</select>
										</label>
										{#if m.id !== session.me?.id}
										<button class="btn ghost sm" onclick={() => adminSet(m, { role: m.role === 'admin' ? 'member' : 'admin' })}>{m.role === 'admin' ? 'Remove admin' : 'Make admin'}</button>
										<button class="btn ghost sm" onclick={() => resetPw(m)}>Reset password</button>
										{#if m.two_factor}<button class="btn ghost sm" onclick={() => reset2fa(m)}>Turn off 2-step (lost phone)</button>{/if}
										<button class="btn danger sm" onclick={() => adminSet(m, { active: !m.active })}>{m.active ? 'Deactivate' : 'Reactivate'}</button>
										{/if}
									</div>
								</details>
							{/if}
						</li>
					{/each}
				</ul>
			</div>
		{/each}
	</section>

	{#if isAdmin()}
		<section class="panel">
			<h2>Invite someone</h2>
			<p class="help">Make a link and send it by text. Whoever opens it picks their own username and password and joins the household you choose. Links expire in 7 days.</p>
			<form class="row" onsubmit={createInvite}>
				<label class="field">Joins household
					<select bind:value={invHousehold}>
						{#each households as h (h.id)}<option value={h.id}>{h.name}</option>{/each}
						<option value="new">+ New household…</option>
					</select>
				</label>
				{#if invHousehold === 'new'}
					<label class="field">New household name<input bind:value={newHouseholdName} placeholder="e.g. Grandma & Grandpa" maxlength="60" required /></label>
				{/if}
				<label class="field" style="flex:0 1 110px">Uses<input type="number" min="1" max="50" bind:value={invUses} /></label>
				<label class="field">Note (only you see it)<input bind:value={invNote} placeholder="for Sarah" maxlength="80" /></label>
				<button class="btn" type="submit" disabled={!loaded}>Make link</button>
			</form>
			{#if invLink}
				<div class="invite">
					<div class="secret">{invLink}</div>
					<div class="row" style="margin-top:8px">
						<button class="btn sm" onclick={copy}>{copied ? 'Copied ✓' : 'Copy link'}</button>
						<span class="help" style="margin:0">Shown once. They need to be on your Tailscale network (or wherever Iron Rod is reachable) to open it.</span>
					</div>
				</div>
			{/if}
			{#if invites.length}
				<table class="invites mono">
					<thead><tr><th>household</th><th>note</th><th>used</th><th>expires</th><th></th></tr></thead>
					<tbody>
						{#each invites as i (i.id)}
							<tr>
								<td>{i.household}</td><td>{i.note ?? '—'}</td><td>{i.uses}/{i.max_uses}</td><td>{i.expires_at.slice(0, 10)}</td>
								<td><button class="link" onclick={() => revoke(i.id)}>revoke</button></td>
							</tr>
						{/each}
					</tbody>
				</table>
			{/if}
		</section>
	{/if}

	<section class="panel">
		<h2>Groups</h2>
		<p class="help">Share a note with a group, like "Siblings" or "Book of Mormon class", and only its members see it. Groups can include people from any household.</p>

		{#each groups as g (g.id)}
			<div class="group">
				<div class="hh-top">
					<span class="hh-name">{g.name}</span>
					<span class="mono faint">{g.members.length} {g.members.length === 1 ? 'person' : 'people'}</span>
					<span class="grow"></span>
					{#if canEdit(g)}
						<button class="link mono" onclick={() => startGroup(g)}>edit</button>
						<button class="link mono danger" onclick={() => removeGroup(g)}>delete</button>
					{/if}
				</div>
				<div class="chips">{#each g.members as m (m.id)}<span class="chip">{m.name}</span>{/each}</div>
			</div>
		{/each}

		{#if editing}
			<form class="group edit" onsubmit={saveGroup}>
				<label class="field">Group name<input bind:value={editing.name} maxlength="60" required placeholder="e.g. Siblings" /></label>
				<div class="pick" role="group" aria-label="Members">
					{#each everyone as p (p.id)}
						<label class="pickrow">
							<input type="checkbox" checked={editing.member_ids.includes(p.id)} onchange={() => toggleMember(p.id)} />
							<span>{p.name}</span><span class="mono faint">{p.household}</span>
						</label>
					{/each}
				</div>
				<div class="row">
					<button class="btn" type="submit" disabled={!editing.name.trim()}>{editing.id ? 'Save group' : 'Create group'}</button>
					<button class="btn ghost" type="button" onclick={() => (editing = null)}>Cancel</button>
				</div>
			</form>
		{:else}
			<button class="btn ghost" onclick={() => startGroup()}>+ New group</button>
		{/if}
	</section>
</div>

<style>
	.hh, .group { border-top: 1px solid var(--border); padding: 12px 0; }
	.hh:first-of-type, .group:first-of-type { border-top: 0; }
	.hh-top { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
	.hh-name { font-weight: 600; }
	.grow { flex: 1; }
	.faint { color: var(--text-faint); font-size: 12px; }
	.badge { font-size: 10px; padding: 1px 7px; border-radius: 10px; border: 1px solid var(--accent-line); color: var(--accent); }
	.badge.off { border-color: #5a3a1a; color: var(--hl-promise); }
	.members { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
	.members li { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
	.members li.inactive { opacity: 0.55; }
	.av { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font-size: 10px; font-weight: 700; background: #1a2034; color: var(--hl-doctrine); border: 1px solid #2c3658; }
	.av.me { background: var(--accent-dim); color: var(--accent); border-color: var(--accent-line); }
	.link { border: 0; background: none; color: var(--text-faint); font: 12px var(--font-mono); cursor: pointer; padding: 4px 6px; border-radius: 4px; }
	.link:hover { color: var(--text); background: var(--surface-hover); }
	.link.danger:hover { color: var(--hl-promise); }
	.actions { position: relative; }
	.actions summary { list-style: none; }
	.actions summary::-webkit-details-marker { display: none; }
	.actions .menu {
		position: absolute;
		right: 0;
		top: 30px;
		z-index: 10;
		width: 220px;
		display: flex;
		flex-direction: column;
		gap: 6px;
		padding: 10px;
		background: var(--bg-raised);
		border: 1px solid var(--border-strong);
		border-radius: 8px;
		box-shadow: 0 12px 32px #0008;
	}
	.invite { margin-top: 14px; }
	.newhh { margin: 4px 0 10px; align-items: flex-end; }
	.invites { width: 100%; margin-top: 16px; border-collapse: collapse; font-size: 12px; }
	.invites th { text-align: left; color: var(--text-faint); font-weight: 500; padding: 4px 6px; border-bottom: 1px solid var(--border); }
	.invites td { padding: 6px; color: var(--text-muted); border-bottom: 1px solid var(--border); }
	.chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 8px; }
	.chip { font-size: 12px; padding: 2px 9px; border-radius: 10px; background: #1a2034; color: var(--hl-doctrine); }
	.edit { display: flex; flex-direction: column; gap: 12px; }
	.pick { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 4px; max-height: 260px; overflow-y: auto; }
	.pickrow { display: flex; align-items: center; gap: 8px; font-size: 14px; padding: 6px 8px; border-radius: 6px; cursor: pointer; }
	.pickrow:hover { background: var(--surface-hover); }
	.pickrow input { accent-color: var(--accent); width: 16px; height: 16px; }
</style>
