<script>
	// "← Lesson: He Delighteth in Mercy" — one tap back to where you came from,
	// on the same paragraph. Shows only on reading pages, only when there's somewhere to go back to.
	import { page } from '$app/state';
	import { trail, isReading, goBack, clearTrail } from '#lib/trail.svelte.js';

	const top = $derived(trail.stack.at(-1));
	const show = $derived(!!top && isReading(page.url.pathname) && top.href.split('?')[0] !== page.url.pathname);
	const more = $derived(trail.stack.length - 1);
</script>

{#if show && top}
	<div class="trail">
		<button class="back" onclick={goBack} title="Back to where you were">
			<span aria-hidden="true">←</span>
			<span class="t">{top.label}</span>
			{#if more > 0}<span class="mono n" title="{more} more step{more === 1 ? '' : 's'} back">+{more}</span>{/if}
		</button>
		<button class="x" aria-label="Clear the way back" onclick={clearTrail}>×</button>
	</div>
{/if}

<style>
	.trail {
		display: flex;
		align-items: center;
		gap: 2px;
		padding: 4px max(8px, env(safe-area-inset-left));
		border-bottom: 1px solid var(--border);
		background: var(--bg-raised);
		flex: 0 0 auto;
	}
	button { all: unset; cursor: pointer; border-radius: 8px; -webkit-tap-highlight-color: transparent; }
	button:focus-visible { outline: 2px solid var(--accent); }
	.back { display: flex; align-items: center; gap: 8px; min-width: 0; max-width: 100%; padding: 6px 10px; font-size: 13px; color: var(--hl-doctrine); }
	.back:hover { background: var(--surface-hover); }
	.t { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
	.n { font-size: 10px; color: var(--text-faint); border: 1px solid var(--border-strong); border-radius: 8px; padding: 1px 5px; }
	.x { width: 28px; height: 28px; display: grid; place-items: center; color: var(--text-faint); font-size: 16px; }
</style>
