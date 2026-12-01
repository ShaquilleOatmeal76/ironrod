<script>
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { api } from '#lib/api.js';
	import { session, signOut } from '#lib/session.svelte.js';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import { cleanUsername, accountProblems } from '#lib/accountForm.js';

	const token = page.params.token;
	let info = $state(/** @type {any} */ (null));
	let problem = $state('');
	let display_name = $state('');
	let username = $state('');
	let password = $state('');
	let confirm = $state('');
	let error = $state('');
	let busy = $state(false);
	let tried = $state(false);
	const problems = $derived(accountProblems({ display_name, username, password, confirm }));

	onMount(async () => {
		try {
			info = await api.inviteInfo(token);
		} catch (e) {
			problem = e.message;
		}
	});

	async function submit(e) {
		e.preventDefault();
		tried = true;
		error = '';
		if (Object.keys(problems).length) {
			error = 'Fix the highlighted field' + (Object.keys(problems).length > 1 ? 's' : '') + ' above.';
			/** @type {HTMLElement | null} */ (document.querySelector('[aria-invalid="true"]'))?.focus();
			return;
		}
		busy = true;
		try {
			// joining signs you in, so go straight to the guide
			await api.join(token, { display_name: display_name.trim(), username, password });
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
		<form onsubmit={submit} novalidate>
			<label>Your name
				<input bind:value={display_name} autocomplete="name" maxlength="60" aria-invalid={tried && !!problems.display_name} />
				{#if tried && problems.display_name}<span class="field-err">{problems.display_name}</span>{/if}
			</label>
			<label>
				Username
				<input
					value={username}
					oninput={(e) => (username = e.currentTarget.value = cleanUsername(e.currentTarget.value))}
					autocomplete="username"
					autocapitalize="none"
					autocorrect="off"
					spellcheck="false"
					maxlength="32"
					aria-invalid={tried && !!problems.username}
				/>
				{#if tried && problems.username}<span class="field-err">{problems.username}</span>
				{:else}<span class="hint">what you'll type to sign in · lowercase, no spaces</span>{/if}
			</label>
			<label>
				Password
				<input type="password" bind:value={password} autocomplete="new-password" aria-invalid={tried && !!problems.password} />
				{#if tried && problems.password}<span class="field-err">{problems.password}</span>
				{:else}<span class="hint" class:good={password.length >= 10}>{password.length >= 10 ? '✓ long enough' : `at least 10 characters · ${password.length}/10`}</span>{/if}
			</label>
			<label>Confirm password
				<input type="password" bind:value={confirm} autocomplete="new-password" aria-invalid={tried && !!problems.confirm} />
				{#if tried && problems.confirm}<span class="field-err">{problems.confirm}</span>{/if}
			</label>
			{#if error}<p class="error" role="alert">{error}</p>{/if}
			<button type="submit" disabled={busy}>{busy ? 'Creating your account…' : 'Create my account'}</button>
		</form>
	</AuthCard>
{/if}

<style>
	:global(.card input[aria-invalid='true']) { border-color: var(--hl-promise) !important; }
	.field-err { color: var(--hl-promise); font-size: 12px; }
	.good { color: var(--accent) !important; }
</style>
