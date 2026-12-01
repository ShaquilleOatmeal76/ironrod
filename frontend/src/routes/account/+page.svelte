<script>
	import '#lib/panel.css';
	import { api } from '#lib/api.js';
	import { session, refreshMe, signOut } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';
	import TwoFactorPanel from '#lib/components/TwoFactorPanel.svelte';
	import DevicesPanel from '#lib/components/DevicesPanel.svelte';
	import SharePicker from '#lib/components/SharePicker.svelte';
	import LabelsPanel from '#lib/components/LabelsPanel.svelte';
	import ReadingSettings from '#lib/components/ReadingSettings.svelte';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	let name = $state(session.me?.name ?? '');

	// starting choice for who sees new notes
	let defShare = $state({ ...(session.me?.default_share ?? { everyone: false, household: true, group_ids: [] }) });
	let defMsg = $state('');
	let defErr = $state('');
	async function saveDefault() {
		defErr = '';
		try {
			await api.setDefaultShare($state.snapshot(defShare));
			await refreshMe();
			defMsg = 'Saved. New notes start with this.';
			setTimeout(() => (defMsg = ''), 2500);
		} catch (e) {
			defErr = e.message;
		}
	}
	let nameMsg = $state('');

	let current = $state('');
	let next = $state('');
	let confirm = $state('');
	let pwMsg = $state('');
	let pwErr = $state('');

	let rkPassword = $state('');
	let recovery = $state('');
	let rkErr = $state('');

	async function saveName(e) {
		e.preventDefault();
		await api.updateProfile(name.trim());
		await refreshMe();
		nameMsg = 'Saved';
		setTimeout(() => (nameMsg = ''), 2000);
	}

	async function changePw(e) {
		e.preventDefault();
		pwErr = pwMsg = '';
		if (next !== confirm) return (pwErr = 'The new passwords don’t match');
		try {
			await api.changePassword(current, next);
			current = next = confirm = '';
			pwMsg = 'Password changed. Other devices were signed out; your journal still opens with the new password.';
		} catch (err) {
			pwErr = err.message;
		}
	}

	async function newRecovery(e) {
		e.preventDefault();
		rkErr = '';
		try {
			recovery = (await api.journalRecovery(rkPassword)).recovery_key;
			rkPassword = '';
		} catch (err) {
			rkErr = err.message;
		}
	}
</script>

<svelte:head><title>Account · Iron Rod</title></svelte:head>

<div class="page">
	<h1>Account</h1>
	<p class="lede mono">@{session.me?.username} · {session.me?.household} · {session.me?.role}</p>
	{#if session.me?.role === 'admin' && !session.me?.two_factor?.enabled}
		<p class="nudge">🔐 You're an admin, and Iron Rod can be reached from the internet. Please turn on <strong>two-step sign-in</strong> below.</p>
	{/if}

	<section class="panel">
		<h2>Name</h2>
		<p class="help">What your family sees on your notes and comments.</p>
		<form class="row" onsubmit={saveName}>
			<label class="field">Display name<input bind:value={name} maxlength="60" required /></label>
			<button class="btn" type="submit" disabled={!name.trim() || name.trim() === session.me?.name}>Save</button>
		</form>
		{#if nameMsg}<p class="ok">{nameMsg}</p>{/if}
	</section>

	<LabelsPanel />

	<section class="panel" id="reading">
		<h2>Reading</h2>
		<p class="help">How scripture and talks look when you read. Saved to your account, so it's the same on every device.</p>
		<ReadingSettings />
	</section>

	<section class="panel">
		<h2>Default sharing</h2>
		<p class="help">Who sees your new notes unless you change it on the note. Pick any mix: your household, groups, or everyone on Iron Rod.</p>
		<SharePicker bind:value={defShare} label="new notes go to" />
		<div class="row" style="margin-top:12px"><button class="btn" onclick={saveDefault}>Save default</button></div>
		{#if defMsg}<p class="ok">{defMsg}</p>{/if}
		{#if defErr}<p class="err" role="alert">{defErr}</p>{/if}
	</section>

	<section class="panel">
		<h2>Password</h2>
		<p class="help">At least 10 characters. Changing it signs you out everywhere else.</p>
		<form class="row" onsubmit={changePw}>
			<input type="text" autocomplete="username" value={session.me?.username} hidden readonly />
			<label class="field">Current<input type="password" bind:value={current} autocomplete="current-password" required /></label>
			<label class="field">New<input type="password" bind:value={next} autocomplete="new-password" minlength="10" required /></label>
			<label class="field">Confirm new<input type="password" bind:value={confirm} autocomplete="new-password" required /></label>
			<button class="btn" type="submit">Change</button>
		</form>
		{#if pwMsg}<p class="ok">{pwMsg}</p>{/if}
		{#if pwErr}<p class="err" role="alert">{pwErr}</p>{/if}
	</section>

	<TwoFactorPanel />

	{#if session.me?.journal.set_up}
		<section class="panel">
			<h2>Journal recovery key</h2>
			<p class="help">If your password is ever reset, this key is the only way back into your journal. Lost it? Make a new one. The old key stops working.</p>
			{#if recovery}
				<div class="secret">{recovery}</div>

<style>
	.dl { display: inline-flex; align-items: center; text-decoration: none; }
	.nudge { background: #2a1d0b; border: 1px solid #5a3a1a; color: #f3d6a8; border-radius: 8px; padding: 10px 14px; font-size: 14px; margin: -8px 0 18px; }
</style>
				<p class="ok">Write this down or save it in a password manager now. It won't be shown again.</p>
			{:else}
				<form class="row" onsubmit={newRecovery}>
					<label class="field">Your password<input type="password" bind:value={rkPassword} autocomplete="current-password" required /></label>
					<button class="btn ghost" type="submit">Make a new recovery key</button>
				</form>
				{#if rkErr}<p class="err" role="alert">{rkErr}</p>{/if}
			{/if}
		</section>
	{/if}

	<DevicesPanel />

	<section class="panel" id="data">
		<h2>Your data</h2>
		<p class="help">
			Download everything you've written: notes, highlights, and your journal if it's unlocked right now.
			You get a zip of plain-text Markdown files that open anywhere (Notes, Word, Google Docs, Obsidian), plus a data file for moving to another app someday.
		</p>
		<div class="row">
			<a class="btn dl" href="/api/me/export" download>Download my notes</a>
			{#if session.me?.journal.set_up && !session.me?.journal.unlocked}
				<a class="btn ghost dl" href="/journal">Unlock journal first</a>
			{/if}
		</div>
	</section>
</div>

<style>
	.dl { display: inline-flex; align-items: center; text-decoration: none; }
	.nudge { background: #2a1d0b; border: 1px solid #5a3a1a; color: #f3d6a8; border-radius: 8px; padding: 10px 14px; font-size: 14px; margin: -8px 0 18px; }
</style>
