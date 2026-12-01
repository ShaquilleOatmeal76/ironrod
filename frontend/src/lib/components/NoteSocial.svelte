<script>
	import { untrack } from 'svelte';
	import { api } from '#lib/api.js';
	import { ago } from '#lib/time.js';
	import { session } from '#lib/session.svelte.js';

	/** Reactions and the comment thread under a note. */
	/** @type {{ note: any, startOpen?: boolean }} */
	let { note, startOpen = false } = $props();

	let reactions = $state(untrack(() => note.reactions ?? []));
	let count = $state(untrack(() => note.comments ?? 0));
	let open = $state(untrack(() => startOpen));
	let thread = $state(/** @type {any[] | null} */ (null));
	let draft = $state('');
	let error = $state('');
	let posting = $state(false);

	$effect(() => {
		if (open && thread === null) load();
	});

	async function load() {
		try {
			thread = await api.comments(note.id);
			count = thread.length;
		} catch (e) {
			error = e.message;
		}
	}

	async function react(emoji) {
		// update right away, then trust the server's answer
		reactions = reactions.map((r) => (r.emoji === emoji ? { ...r, mine: !r.mine, count: r.count + (r.mine ? -1 : 1) } : r));
		try {
			reactions = await api.react(note.id, emoji);
		} catch (e) {
			error = e.message;
		}
	}

	async function post(e) {
		e.preventDefault();
		const body = draft.trim();
		if (!body || posting) return;
		posting = true;
		error = '';
		try {
			const c = await api.addComment(note.id, body);
			thread = [...(thread ?? []), { ...c, at: null }];
			count = thread.length;
			draft = '';
		} catch (err) {
			error = err.message;
		} finally {
			posting = false;
		}
	}

	async function remove(c) {
		await api.deleteComment(c.id);
		thread = (thread ?? []).filter((x) => x.id !== c.id);
		count = thread.length;
	}
</script>

<div class="social">
	<div class="bar">
		{#each reactions as r (r.emoji)}
			<button class="react" class:on={r.mine} aria-pressed={r.mine} aria-label="React {r.emoji}" onclick={() => react(r.emoji)}>
				<span>{r.emoji}</span>{#if r.count}<span class="mono n">{r.count}</span>{/if}
			</button>
		{/each}
		<span class="grow"></span>
		<button class="talk mono" aria-expanded={open} onclick={() => (open = !open)}>
			{count ? `${count} comment${count === 1 ? '' : 's'}` : 'comment'}
		</button>
	</div>

	{#if open}
		<div class="thread">
			{#each thread ?? [] as c (c.id)}
				<div class="c">
					<span class="who mono" class:me={c.author.id === session.me?.id}>{c.author.name}</span>
					{#if c.at}<span class="when mono">{ago(c.at)}</span>{/if}
					{#if c.mine || note.mine}<button class="x mono" aria-label="Delete comment" onclick={() => remove(c)}>×</button>{/if}
					<p>{c.body}</p>
				</div>
			{/each}
			<form onsubmit={post}>
				<input bind:value={draft} placeholder="Write a comment…" maxlength="2000" aria-label="Comment" />
				<button type="submit" disabled={!draft.trim() || posting}>Post</button>
			</form>
			{#if error}<p class="error" role="alert">{error}</p>{/if}
		</div>
	{/if}
</div>

<style>
	.social { margin-top: 10px; border-top: 1px solid var(--border); padding-top: 8px; }
	.bar { display: flex; align-items: center; gap: 4px; }
	.grow { flex: 1; }
	.react {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		height: 28px;
		padding: 0 8px;
		border: 1px solid transparent;
		border-radius: 14px;
		background: transparent;
		font-size: 14px;
		cursor: pointer;
		filter: grayscale(0.7);
		opacity: 0.75;
	}
	.react:hover { background: var(--surface-hover); filter: none; opacity: 1; }
	.react.on { filter: none; opacity: 1; border-color: var(--accent-line); background: var(--accent-dim); }
	.n { font-size: 11px; color: var(--text-muted); }
	.talk {
		border: 0;
		background: none;
		color: var(--text-faint);
		font-size: 11px;
		padding: 6px 8px;
		border-radius: 4px;
		cursor: pointer;
	}
	.talk:hover { color: var(--text); background: var(--surface-hover); }
	.thread { display: flex; flex-direction: column; gap: 10px; padding: 8px 0 2px; }
	.c { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
	.c p { flex-basis: 100%; margin: 0; font-size: 14px; line-height: 1.5; color: var(--text-soft); white-space: pre-wrap; overflow-wrap: anywhere; }
	.who { font-size: 12px; font-weight: 600; color: var(--hl-doctrine); }
	.who.me { color: var(--accent); }
	.when { font-size: 11px; color: var(--text-faint); }
	.x { border: 0; background: none; color: var(--text-faint); cursor: pointer; font-size: 13px; padding: 0 4px; }
	.x:hover { color: var(--hl-promise); }
	form { display: flex; gap: 6px; }
	input {
		flex: 1;
		height: 36px;
		padding: 0 10px;
		border-radius: var(--radius);
		border: 1px solid var(--border-strong);
		background: var(--bg);
		color: var(--text);
		font: 14px var(--font-ui);
		min-width: 0;
	}
	input:focus { outline: none; border-color: var(--accent-line); }
	form button {
		height: 36px;
		padding: 0 14px;
		border: 0;
		border-radius: var(--radius);
		background: var(--accent);
		color: var(--accent-ink);
		font-weight: 700;
		cursor: pointer;
	}
	form button:disabled { opacity: 0.4; cursor: default; }
	.error { color: var(--hl-promise); font-size: 12px; margin: 0; }
</style>
