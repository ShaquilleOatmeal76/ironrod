<script>
	// Shown while you're studying a lesson and on one of its pages:
	//   ‹  3 / 18 · Micah 3  ✓   Next ›
	// The middle goes back to the lesson's list.
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { lesson, itemIndex, go, next, setDone, endLesson, syncLesson } from '#lib/lesson.svelte.js';
	import { quietly } from '#lib/trail.svelte.js';

	const here = $derived(itemIndex(page.url.pathname));
	const a = $derived(lesson.active);
	const item = $derived(a && here >= 0 ? a.items[here] : null);
	const upNext = $derived(a && here >= 0 ? a.items[here + 1] : null);

	// pick up checkmarks from other devices when the bar first shows
	let synced = false;
	$effect(() => {
		if (item && !synced) {
			synced = true;
			syncLesson();
		}
	});

	function toList() {
		quietly();
		goto(`/doc/${a?.docId}`);
	}
</script>

{#if a && item}
	<nav class="lbar" aria-label="Lesson: {a.title}">
		<button class="nav" aria-label="Previous" disabled={here === 0} onclick={() => go(here - 1)}>‹</button>
		<button class="mid" onclick={toList} title="Back to the lesson list">
			<span class="mono pos">{here + 1}/{a.items.length}</span>
			<span class="t">{item.title}</span>
		</button>
		<button class="done" class:on={item.done} role="checkbox" aria-checked={item.done} aria-label="Done" onclick={() => setDone(here, !item.done)}>✓</button>
		{#if upNext}
			<button class="next" onclick={() => next(here)}>Next{#if upNext.external} ↗{/if} ›</button>
		{:else}
			<button class="next" onclick={() => { if (!item.done) setDone(here, true); toList(); }}>Finish ✓</button>
		{/if}
		<button class="x" aria-label="Stop studying this lesson" title="Stop" onclick={endLesson}>×</button>
	</nav>
{/if}

<style>
	.lbar {
		display: flex;
		align-items: center;
		gap: 6px;
		padding: 6px max(10px, env(safe-area-inset-left));
		border-top: 1px solid var(--accent-line);
		background: color-mix(in srgb, var(--accent-dim) 70%, var(--bg-raised));
		flex: 0 0 auto;
	}
	button { all: unset; cursor: pointer; border-radius: 8px; -webkit-tap-highlight-color: transparent; }
	button:focus-visible { outline: 2px solid var(--accent); }
	button:disabled { opacity: 0.3; cursor: default; }
	.nav { width: 40px; height: 40px; display: grid; place-items: center; font-size: 24px; color: var(--text-soft); }
	.mid { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; height: 40px; padding: 0 6px; }
	.pos { font-size: 11px; color: var(--accent); flex: 0 0 auto; }
	.t { font-size: 14px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
	.done { width: 34px; height: 34px; display: grid; place-items: center; border: 1.5px solid var(--border-strong); color: var(--text-faint); font-weight: 800; }
	.done.on { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
	.next { background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 14px; padding: 0 14px; height: 38px; display: grid; place-items: center; white-space: nowrap; }
	.x { width: 32px; height: 32px; display: grid; place-items: center; font-size: 20px; color: var(--text-faint); }
</style>
