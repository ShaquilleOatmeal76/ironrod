<script>
	import { api } from '#lib/api.js';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import { cleanUsername, accountProblems } from '#lib/accountForm.js';

	let display_name = $state('');
	let username = $state('');
	let password = $state('');
	let confirm = $state('');
	let household = $state('');
	let error = $state('');
	let busy = $state(false);

	// suggest a username from the name
	let touched = $state(false);
	$effect(() => {
		if (!touched) username = display_name.trim().toLowerCase().split(/\s+/)[0]?.replace(/[^a-z0-9._-]/g, '') ?? '';
		username = cleanUsername(username);
	});

	let tried = $state(false);
	const problems = $derived(accountProblems({ display_name, username, password, confirm }));

	async function submit(e) {
		e.preventDefault();
		tried = true;
		const first = Object.values(problems)[0];
		if (first) return (error = first);
		busy = true;
		error = '';
		try {
			const body = { display_name: display_name.trim(), username: username.trim(), password, household: household.trim() || 'My household' };
			await api.setup(body);
			await api.login(body.username, password);
			window.location.href = '/';
		} catch (err) {
			error = err.message;
			busy = false;
		}
	}
</script>

<svelte:head><title>Set up · Iron Rod</title></svelte:head>

<AuthCard title="Set up Iron Rod" subtitle="Create the first account. It becomes the admin, and any notes, highlights and plans already here become yours.">
	<form onsubmit={submit} novalidate>
		<label>Your name<input bind:value={display_name} autocomplete="name" required maxlength="60" /></label>
		<label>
			Username
			<input value={username} oninput={(e) => { touched = true; username = e.currentTarget.value = cleanUsername(e.currentTarget.value); }} autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" maxlength="32" />
			<span class="hint">lowercase letters, numbers, . _ -</span>
		</label>
		<label>Household name<input bind:value={household} placeholder="e.g. The Bigelows" maxlength="60" /></label>
		<label>
			Password
			<input type="password" bind:value={password} autocomplete="new-password" />
			<span class="hint">at least 10 characters · {password.length}/10 · a short phrase works well</span>
		</label>
		<label>Confirm password<input type="password" bind:value={confirm} autocomplete="new-password" required /></label>
		{#if error}<p class="error" role="alert">{error}</p>{/if}
		<button type="submit" disabled={busy}>{busy ? 'Setting up…' : 'Create admin account'}</button>
	</form>
</AuthCard>
