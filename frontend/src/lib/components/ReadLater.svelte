<script>
	// "Read this week" for one talk/lesson (docId) or one chapter (href).
	//   variant="top":  + read this week  /  ✓ this week · mark read  /  ✓ read
	//   variant="foot": only shows "Mark as read" when it's on your list and unread
	import { api } from '#lib/api.js';
	import { readingList, changed } from '#lib/readinglist.svelte.js';

	/** @type {{ docId?: number, href?: string, variant?: 'top' | 'foot' }} */
	let { docId, href, variant = 'top' } = $props();

	let item = $state(/** @type {any} */ (null));
	let busy = $state(false);
	let error = $state('');

	$effect(() => {
		const d = docId;
		const h = href;
		readingList.version; // reload when another button changed it
		const load = d
			? api.readingForDoc(d).then((r) => r.item)
			: api.readingList().then((l) => [...l.this_week, ...l.later, ...l.done].find((i) => i.href === h) ?? null);
		load.then((i) => (item = i), () => {});
	});

	async function run(fn) {
		busy = true;
		error = '';
		try {
			item = await fn();
			changed();
		} catch (e) {
			error = e.message;
		} finally {
			busy = false;
		}
	}
	const add = () => run(() => api.addReading(docId ? { doc_id: docId } : { href }));
	const markRead = (done = true) => run(() => api.updateReading(item.id, { done }));
	const toThisWeek = () => run(() => api.updateReading(item.id, { week: 'this' }));
</script>

{#if variant === 'foot'}
	{#if item && !item.done}
		<div class="foot">
			<button class="done" disabled={busy} onclick={() => markRead(true)}>✓ Mark as read</button>
			<span class="mono dim">it's on your <a href="/reading">read this week</a> list</span>
		</div>
	{:else if item?.done}
		<div class="foot"><span class="mono ok">✓ read · <a href="/reading">your list</a></span></div>
	{/if}
{:else}
	<span class="rl mono">
		{#if !item}
			<button class="add" disabled={busy} onclick={add} title="Add to your read-this-week list">+ read this week</button>
		{:else if item.done}
			<a class="ok" href="/reading">✓ read</a>
			<button class="mini" disabled={busy} onclick={() => markRead(false)} title="Mark as not read">undo</button>
		{:else if item.week === 'later'}
			<a class="on" href="/reading">in Later</a>
			<button class="mini" disabled={busy} onclick={toThisWeek}>move to this week</button>
		{:else}
			<a class="on" href="/reading">✓ this week</a>
			<button class="mini" disabled={busy} onclick={() => markRead(true)}>mark read</button>
		{/if}
		{#if error}<span class="err">{error}</span>{/if}
	</span>
{/if}

<style>
	.rl { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; }
	.add { border: 1px dashed var(--accent-line); background: none; color: var(--accent); border-radius: 12px; padding: 3px 10px; font: inherit; cursor: pointer; }
	.add:hover { background: var(--accent-dim); }
	.on, .ok { color: var(--accent); text-decoration: none; border: 1px solid var(--accent-line); background: var(--accent-dim); border-radius: 12px; padding: 3px 10px; }
	.ok { color: var(--text-muted); border-color: var(--border); background: none; }
	.mini { border: 0; background: none; color: var(--text-faint); font: inherit; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; padding: 0; }
	.mini:hover { color: var(--text); }
	.err { color: var(--hl-promise); }
	.foot { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin: 28px 0 8px; padding-top: 18px; border-top: 1px solid var(--border); }
	.done { height: 40px; padding: 0 18px; border-radius: var(--radius); border: 0; background: var(--accent); color: var(--accent-ink); font-weight: 600; font-size: 14px; cursor: pointer; }
	.dim { color: var(--text-faint); font-size: 12px; }
	.dim a, .ok a { color: var(--accent); }
	button:disabled { opacity: 0.5; cursor: default; }
</style>
