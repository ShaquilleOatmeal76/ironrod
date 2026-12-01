<script>
	import '#lib/panel.css';
	import { api } from '#lib/api.js';
	import { session, refreshMe, signOut } from '#lib/session.svelte.js';
	import { reader } from '#lib/reader.svelte.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	let name = $state(session.me?.name ?? '');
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

	<section class="panel">
		<h2>Name</h2>
		<p class="help">What your family sees on your notes and comments.</p>
		<form class="row" onsubmit={saveName}>
			<label class="field">Display name<input bind:value={name} maxlength="60" required /></label>
			<button class="btn" type="submit" disabled={!name.trim() || name.trim() === session.me?.name}>Save</button>
		</form>
		{#if nameMsg}<p class="ok">{nameMsg}</p>{/if}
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

	{#if session.me?.journal.set_up}
		<section class="panel">
			<h2>Journal recovery key</h2>
			<p class="help">If your password is ever reset, this key is the only way back into your journal. Lost it? Make a new one. The old key stops working.</p>
			{#if recovery}
				<div class="secret">{recovery}</div>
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

	<section class="panel">
		<h2>Session</h2>
		<p class="help">Signing out also clears the offline copy of your data on this device.</p>
		<button class="btn ghost" onclick={signOut}>Sign out</button>
	</section>
</div>
