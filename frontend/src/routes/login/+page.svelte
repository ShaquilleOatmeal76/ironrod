<script>
	import { page } from '$app/state';
	import { api } from '#lib/api.js';
	import { safeNext } from '#lib/session.svelte.js';
	import AuthCard from '#lib/components/AuthCard.svelte';

	let username = $state('');
	let password = $state('');
	let error = $state('');
	let busy = $state(false);

	async function submit(e) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			await api.login(username.trim().toLowerCase(), password);
			// full load so the whole app starts fresh as this person
			window.location.href = safeNext(page.url.searchParams.get('next'));
		} catch (err) {
			error = err.message;
			busy = false;
		}
	}
</script>

<svelte:head><title>Sign in · Iron Rod</title></svelte:head>

<AuthCard title="Sign in" subtitle="Welcome back.">
	<form onsubmit={submit}>
		<label>Username<input bind:value={username} autocomplete="username" autocapitalize="none" spellcheck="false" required /></label>
		<label>Password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
		{#if error}<p class="error" role="alert">{error}</p>{/if}
		<button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
		<p class="hint">Forgot your password? Ask whoever runs your Iron Rod to reset it.</p>
	</form>
</AuthCard>
