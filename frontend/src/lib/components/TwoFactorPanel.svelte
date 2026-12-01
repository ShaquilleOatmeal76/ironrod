<script>
	import QRCode from 'qrcode';
	import { api } from '#lib/api.js';
	import { session, refreshMe } from '#lib/session.svelte.js';

	/** Turn two-step sign-in on/off, and manage recovery codes. Uses the shared panel.css classes. */
	const tf = $derived(session.me?.two_factor ?? { enabled: false, recovery_left: 0 });

	// 'idle' → 'password' → 'scan' → 'codes'
	let stage = $state('idle');
	let password = $state('');
	let code = $state('');
	let secret = $state('');
	let qr = $state('');
	let codes = $state(/** @type {string[]} */ ([]));
	let err = $state('');
	let busy = $state(false);
	let showSecret = $state(false);
	let action = $state(/** @type {'' | 'disable' | 'codes'} */ (''));

	function reset() {
		stage = 'idle';
		action = '';
		password = code = secret = qr = err = '';
		showSecret = false;
	}

	async function start(e) {
		e.preventDefault();
		busy = true;
		err = '';
		try {
			const r = await api.twoFactorStart(password);
			secret = r.secret;
			qr = await QRCode.toString(r.uri, { type: 'svg', margin: 1, color: { dark: '#0b0d10', light: '#ffffff' } });
			password = '';
			stage = 'scan';
		} catch (x) {
			err = x.message;
		} finally {
			busy = false;
		}
	}

	async function confirm(e) {
		e.preventDefault();
		busy = true;
		err = '';
		try {
			codes = (await api.twoFactorEnable(code.trim())).recovery_codes;
			code = '';
			stage = 'codes';
			await refreshMe();
		} catch (x) {
			err = x.message;
		} finally {
			busy = false;
		}
	}

	async function disable(e) {
		e.preventDefault();
		busy = true;
		err = '';
		try {
			await api.twoFactorDisable(password, code.trim());
			await refreshMe();
			reset();
		} catch (x) {
			err = x.message;
		} finally {
			busy = false;
		}
	}

	async function newCodes(e) {
		e.preventDefault();
		busy = true;
		err = '';
		try {
			codes = (await api.twoFactorNewCodes(password)).recovery_codes;
			password = '';
			stage = 'codes';
			action = '';
			await refreshMe();
		} catch (x) {
			err = x.message;
		} finally {
			busy = false;
		}
	}

	function download() {
		const text = `Iron Rod recovery codes for ${session.me?.username}\nEach code works once, if you can't use your authenticator app.\n\n${codes.join('\n')}\n`;
		const a = document.createElement('a');
		a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
		a.download = 'iron-rod-recovery-codes.txt';
		a.click();
		URL.revokeObjectURL(a.href);
	}

	let copied = $state(false);
	async function copy() {
		try {
			await navigator.clipboard.writeText(codes.join('\n'));
			copied = true;
		} catch {
			/* select manually */
		}
	}
</script>

<section class="panel">
	<h2>Two-step sign-in {tf.enabled ? '· on' : ''}</h2>

	{#if stage === 'codes'}
		<p class="help"><strong>Save these recovery codes now.</strong> If you lose your phone, each one gets you in once. They won't be shown again.</p>
		<div class="codes mono">{#each codes as c}<span>{c}</span>{/each}</div>
		<div class="row" style="margin-top:12px">
			<button class="btn" onclick={download}>Download .txt</button>
			<button class="btn ghost" onclick={copy}>{copied ? 'Copied ✓' : 'Copy'}</button>
			<button class="btn ghost" onclick={reset}>I saved them</button>
		</div>
	{:else if !tf.enabled}
		<p class="help">
			Adds a 6-digit code from an app on your phone each time you sign in on a new device. Even if someone learns your
			password, they can't get in without your phone. Works with any authenticator app: Google Authenticator, Microsoft
			Authenticator, 1Password, Authy, or the iPhone's built-in Passwords app.
		</p>
		{#if stage === 'idle'}
			<button class="btn" onclick={() => (stage = 'password')}>Turn on two-step sign-in</button>
		{:else if stage === 'password'}
			<form class="row" onsubmit={start}>
				<input type="text" autocomplete="username" value={session.me?.username} hidden readonly />
				<label class="field">Confirm your password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
				<button class="btn" type="submit" disabled={busy}>Next</button>
				<button class="btn ghost" type="button" onclick={reset}>Cancel</button>
			</form>
		{:else if stage === 'scan'}
			<ol class="steps">
				<li>Open your authenticator app and add a new account (usually a <strong>+</strong> button).</li>
				<li>Scan this code with it.{' '}
					<button class="linkish" type="button" onclick={() => (showSecret = !showSecret)}>{showSecret ? 'Hide' : 'Can’t scan? Type a key instead'}</button>
				</li>
				<li>Type the 6-digit code the app shows.</li>
			</ol>
			<div class="scan">
				<!-- the SVG is generated locally from the otpauth:// link; nothing leaves this page -->
				<div class="qr">{@html qr}</div>
				{#if showSecret}<div class="secret key">{secret.match(/.{1,4}/g)?.join(' ')}</div>{/if}
			</div>
			<form class="row" onsubmit={confirm}>
				<label class="field">Code from the app<input bind:value={code} inputmode="numeric" autocomplete="one-time-code" maxlength="7" placeholder="123456" required /></label>
				<button class="btn" type="submit" disabled={busy}>Turn on</button>
				<button class="btn ghost" type="button" onclick={reset}>Cancel</button>
			</form>
		{/if}
	{:else}
		<p class="help">
			Signing in on a new device asks for a code from your authenticator app. You have <strong>{tf.recovery_left}</strong>
			recovery code{tf.recovery_left === 1 ? '' : 's'} left{tf.recovery_left <= 3 ? ', so make new ones soon' : ''}.
		</p>
		{#if action === ''}
			<div class="row">
				<button class="btn ghost" onclick={() => (action = 'codes')}>New recovery codes</button>
				<button class="btn danger" onclick={() => (action = 'disable')}>Turn off</button>
			</div>
		{:else if action === 'codes'}
			<form class="row" onsubmit={newCodes}>
				<input type="text" autocomplete="username" value={session.me?.username} hidden readonly />
				<label class="field">Confirm your password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
				<button class="btn" type="submit" disabled={busy}>Make new codes</button>
				<button class="btn ghost" type="button" onclick={reset}>Cancel</button>
			</form>
		{:else}
			<form class="row" onsubmit={disable}>
				<input type="text" autocomplete="username" value={session.me?.username} hidden readonly />
				<label class="field">Password<input type="password" bind:value={password} autocomplete="current-password" required /></label>
				<label class="field">Code from the app<input bind:value={code} inputmode="numeric" autocomplete="one-time-code" maxlength="9" required /></label>
				<button class="btn danger" type="submit" disabled={busy}>Turn off</button>
				<button class="btn ghost" type="button" onclick={reset}>Cancel</button>
			</form>
		{/if}
	{/if}
	{#if err}<p class="err" role="alert">{err}</p>{/if}
</section>

<style>
	.steps { margin: 0 0 14px; padding-left: 20px; color: var(--text-soft); font-size: 14px; line-height: 1.7; }
	.scan { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; margin-bottom: 14px; }
	.qr { width: 180px; height: 180px; background: #fff; border-radius: 8px; padding: 6px; }
	.qr :global(svg) { width: 100%; height: 100%; display: block; }
	.key { font-size: 14px; }
	.codes { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 6px; }
	.codes span { padding: 8px 10px; border-radius: 6px; background: var(--bg); border: 1px dashed var(--accent-line); color: var(--accent); font-size: 14px; text-align: center; user-select: all; }
	.linkish { all: unset; color: var(--accent); cursor: pointer; }
	.linkish:hover { text-decoration: underline; }
</style>
