<script>
	import { onMount } from 'svelte';
	import { api } from '#lib/api.js';
	import { signOut } from '#lib/session.svelte.js';
	import { ago } from '#lib/time.js';

	/** Where you're signed in, with a way to sign any of them out. */
	let list = $state(/** @type {any[]} */ ([]));
	let err = $state('');

	const load = async () => {
		try {
			list = await api.sessions();
		} catch (x) {
			err = x.message;
		}
	};
	onMount(load);

	async function end(d) {
		await api.endSession(d.id);
		await load();
	}
	async function endOthers() {
		if (!confirm('Sign out every other device? They’ll need your password (and code) again.')) return;
		await api.endOtherSessions();
		await load();
	}
</script>

<section class="panel">
	<h2>Your devices</h2>
	<p class="help">Everywhere you're signed in. Don't recognize one? Sign it out, then change your password.</p>
	<ul class="devs">
		{#each list as d (d.id)}
			<li>
				<span class="dot" class:me={d.current} aria-hidden="true"></span>
				<span class="what">
					<strong>{d.device}</strong>{#if d.current}<span class="this mono">this device</span>{/if}
					<span class="mono meta">{d.last_seen ? `active ${ago(d.last_seen)}` : `signed in ${ago(d.created_at)}`}{d.ip ? ` · ${d.ip}` : ''}</span>
				</span>
				{#if d.current}
					<button class="btn ghost sm" onclick={signOut}>Sign out</button>
				{:else}
					<button class="btn ghost sm" onclick={() => end(d)}>Sign out</button>
				{/if}
			</li>
		{/each}
	</ul>
	{#if list.length > 1}<button class="btn ghost" onclick={endOthers}>Sign out all other devices</button>{/if}
	<p class="help" style="margin-top:12px">Signing out also clears the offline copy of your data on that device.</p>
	{#if err}<p class="err" role="alert">{err}</p>{/if}
</section>

<style>
	.devs { list-style: none; margin: 0 0 12px; padding: 0; display: flex; flex-direction: column; gap: 4px; }
	.devs li { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--border); }
	.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--text-faint); flex: 0 0 8px; }
	.dot.me { background: var(--accent); box-shadow: 0 0 0 3px var(--accent-dim); }
	.what { flex: 1; display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 8px; font-size: 14px; min-width: 0; }
	.this { font-size: 10px; color: var(--accent); border: 1px solid var(--accent-line); border-radius: 10px; padding: 0 6px; }
	.meta { flex-basis: 100%; font-size: 11px; color: var(--text-faint); }
</style>
