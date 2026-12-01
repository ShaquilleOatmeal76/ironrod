<script>
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '#lib/api.js';
	import { session, signOut } from '#lib/session.svelte.js';
	import AuthCard from '#lib/components/AuthCard.svelte';

	const token = page.params.token;
	let info = $state(/** @type {any} */ (null));
	let problem = $state('');
	let display_name = $state('');
	let username = $state('');
	let password = $state('');
	let confirm = $state('');
	let error = $state('');
	let busy = $state(false);

	onMount(async () => {
		try {
			info = await api.inviteInfo(token);
		} catch (e) {
			problem = e.message;
		}
	});

	async function submit(e) {
		e.preventDefault();
		if (password !== confirm) return (error = 'The passwords don’t match');
		busy = true;
		error = '';
		try {
			const u = username.trim().toLowerCase();
			await api.join(token, { display_name: display_name.trim(), username: u, password });
			await api.login(u, password);
			window.location.href = '/guide?welcome';
		} catch (err) {
			error = err.message;
			busy = false;
		}
	}
</script>

<svelte:head><title>Join · Iron Rod</title></svelte:head>

{#if problem}
	<AuthCard title="Invite link not valid" subtitle={problem}>
		<a href="/login">Go to sign in</a>
	</AuthCard>
{:else if !info}
	<AuthCard title="Checking invite…"><span></span></AuthCard>
{:else if session.me}
	<AuthCard title="You're already signed in" subtitle="You're signed in as {session.me.name}. To make a new account with this invite, sign out first.">
		<form onsubmit={(e) => { e.preventDefault(); signOut(); }}><button type="submit">Sign out</button></form>
	</AuthCard>
{:else}
	<AuthCard title="Join {info.household}" subtitle="{info.invited_by} invited you to study together on Iron Rod.">
		<form onsubmit={submit}>
			<label>Your name<input bind:value={display_name} autocomplete="name" required maxlength="60" /></label>
			<label>
				Username
				<input bind:value={username} autocomplete="username" autocapitalize="none" spellcheck="false" required pattern="[a-z0-9][a-z0-9._\-]{'{'}1,31{'}'}" />
				<span class="hint">what you'll type to sign in: lowercase letters, numbers, . _ -</span>
			</label>
			<label>
				Password
				<input type="password" bind:value={password} autocomplete="new-password" required minlength="10" />
				<span class="hint">at least 10 characters</span>
			</label>
			<label>Confirm password<input type="password" bind:value={confirm} autocomplete="new-password" required /></label>
			{#if error}<p class="error" role="alert">{error}</p>{/if}
			<button type="submit" disabled={busy}>{busy ? 'Creating…' : 'Create my account'}</button>
		</form>
	</AuthCard>
{/if}
