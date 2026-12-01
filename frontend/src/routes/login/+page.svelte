<script>
	import { page } from '$app/state';
	import { api } from '#lib/api.js';
	import { safeNext } from '#lib/session.svelte.js';
	import AuthCard from '#lib/components/AuthCard.svelte';

	let username = $state('');
	let password = $state('');
	let error = $state('');
	let busy = $state(false);

	// step two, when the account has two-factor on
	let ticket = $state('');
	let code = $state('');
	let useRecovery = $state(false);
	let codeInput = $state();

	const done = () => (window.location.href = safeNext(page.url.searchParams.get('next')));

	async function submit(e) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			const r = await api.login(username.trim().toLowerCase(), password);
			if (r.two_factor) {
				ticket = r.ticket;
				password = '';
				busy = false;
				setTimeout(() => codeInput?.focus(), 0);
				return;
			}
			done(); // full load so the whole app starts fresh as this person
		} catch (err) {
			error = err.message;
			busy = false;
		}
	}

	async function submitCode(e) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			await api.loginCode(ticket, code.trim());
			done();
		} catch (err) {
			error = err.message;
			code = '';
			busy = false;
			if (/Sign in again/.test(err.message)) ticket = "";
		}
	}

	// authenticator codes: submit as soon as 6 digits are in
	$effect(() => {
		if (ticket && !useRecovery && /^\d{6}$/.test(code) && !busy) submitCode(new Event('submit'));
	});
</script>

<svelte:head><title>Sign in · Iron Rod</title></svelte:head>

{#if !ticket}
	<AuthCard title="Sign in" subtitle="Welcome back.">
		<form onsubmit={submit}>
			<label>Username<input bind:value={username} autocomplete="username" autocapitalize="none" spellcheck="false" required /></label>
			<label>Password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
			{#if error}<p class="error" role="alert">{error}</p>{/if}
			<button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
			<p class="hint">Forgot your password? Ask whoever runs your Iron Rod to reset it.</p>
		</form>
	</AuthCard>
{:else}
	<AuthCard
		title="Two-step check"
		subtitle={useRecovery
			? 'Type one of the recovery codes you saved when you turned on two-step sign-in. Each one works once.'
			: 'Open your authenticator app and type the 6-digit code for Iron Rod.'}
	>
		<form onsubmit={submitCode}>
			{#if useRecovery}
				<label>Recovery code<input bind:this={codeInput} bind:value={code} placeholder="abcd-efgh" autocomplete="off" autocapitalize="none" spellcheck="false" required /></label>
			{:else}
				<label>
					Code
					<input
						bind:this={codeInput}
						bind:value={code}
						inputmode="numeric"
						autocomplete="one-time-code"
						pattern="[0-9 ]*"
						maxlength="7"
						placeholder="123456"
						class="code"
						required
					/>
				</label>
			{/if}
			{#if error}<p class="error" role="alert">{error}</p>{/if}
			<button type="submit" disabled={busy}>{busy ? 'Checking…' : 'Continue'}</button>
			<p class="hint">
				<button type="button" class="linkish" onclick={() => { useRecovery = !useRecovery; code = ''; error = ''; setTimeout(() => codeInput?.focus(), 0); }}>
					{useRecovery ? 'Use my authenticator app instead' : 'Lost your phone? Use a recovery code'}
				</button>
				· <button type="button" class="linkish" onclick={() => { ticket = ''; code = ''; error = ''; }}>start over</button>
			</p>
		</form>
	</AuthCard>
{/if}

<style>
	.code { font-family: var(--font-mono) !important; font-size: 24px !important; letter-spacing: 0.3em; width: 100%; min-width: 0; text-align: center; height: 52px !important; }
	.linkish { all: unset; color: var(--accent); cursor: pointer; font-size: 12px; }
	.linkish:hover { text-decoration: underline; }
</style>
