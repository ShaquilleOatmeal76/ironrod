<script>
	// A small "+" that puts a talk on your read-this-week list without opening it.
	import { api } from '#lib/api.js';
	import { readingList, loadListed, changed } from '#lib/readinglist.svelte.js';

	/** docId for something in Iron Rod; url for a Gospel Library/BYU page that isn't (it gets imported)
	 * @type {{ docId?: number, url?: string, title?: string }} */
	let { docId, url, title = '' } = $props();

	loadListed();
	let added = $state(/** @type {number | null} */ (null));   // the doc a url became
	const on = $derived(readingList.listed.has(docId ?? added ?? -1));
	let busy = $state(false);
	let failed = $state(false);

	async function add(e) {
		e.preventDefault();
		e.stopPropagation();
		if (on || busy) return;
		busy = true;
		failed = false;
		try {
			const item = await api.addReading(docId ? { doc_id: docId } : { url });
			added = item.doc_id;
			readingList.listed = new Set([...readingList.listed, item.doc_id]);
			changed();
		} catch {
			failed = true;
		} finally {
			busy = false;
		}
	}
</script>

{#if on}
	<a class="qa on mono" href="/reading" title="On your read-this-week list" aria-label="“{title}” is on your read-this-week list">✓</a>
{:else}
	<button class="qa mono" class:failed class:busy disabled={busy} onclick={add} title={failed ? 'Couldn’t add it. Try again, or open it and use + read this week.' : url ? 'Read this week (brings it into Iron Rod)' : 'Read this week'} aria-label="Add “{title}” to read this week">{busy ? '…' : failed ? '!' : '+'}</button>
{/if}

<style>
	.qa { flex: 0 0 34px; width: 34px; height: 34px; display: inline-grid; place-items: center; border-radius: 50%; border: 1px dashed var(--accent-line);
		background: none; color: var(--accent); font-size: 17px; line-height: 1; cursor: pointer; text-decoration: none; }
	.qa:hover:not(:disabled) { background: var(--accent-dim); }
	.qa.on { border-style: solid; background: var(--accent-dim); font-size: 14px; }
	.qa.failed { color: var(--hl-promise); border-color: var(--hl-promise); }
	.qa:disabled { opacity: 0.5; }
</style>
