<script>
	import QuickAdd from './QuickAdd.svelte';
	// On a Come Follow Me lesson: everything the week covers, in order, with checkmarks.
	import { api } from '#lib/api.js';
	import { lesson, startLesson, setPlan, setDone, go } from '#lib/lesson.svelte.js';

	/** @type {{ docId: number }} */
	let { docId } = $props();

	let plan = $state(/** @type {any} */ (null));
	let showAll = $state(false);
	let error = $state('');

	$effect(() => {
		const id = docId;
		plan = null;
		api.lessonPlan(id).then(
			(p) => {
				if (id === docId) {
					plan = p;
					setPlan(p);
				}
			},
			(e) => (error = e.message)
		);
	});

	const active = $derived(lesson.active?.docId === docId);
	const items = $derived(active ? lesson.active.items : (plan?.items ?? []));
	const done = $derived(items.filter((i) => i.done).length);
	// where "Continue" goes: the first thing not done after the lesson itself
	const nextIndex = $derived.by(() => {
		const i = items.findIndex((it, n) => n > 0 && !it.done);
		return i < 0 ? 1 : i;
	});
	const visible = $derived(showAll || items.length <= 7 ? items : items.slice(0, 6));

	function begin(i) {
		if (!active) startLesson({ ...plan, items });
		go(i);
	}
	async function toggle(i) {
		if (!active) startLesson({ ...plan, items });
		await setDone(i, !items[i].done);
	}

	const ICON = { lesson: '◆', chapter: '§', talk: '❝', page: '▤' };
</script>

{#if error}
	<p class="err">{error}</p>
{:else if plan}
	<section class="lesson" aria-labelledby="lesson-h">
		<div class="head">
			<div>
				<h2 id="lesson-h" class="mono">THIS WEEK'S STUDY</h2>
				<p class="count">{done} of {items.length} done</p>
			</div>
			{#if items.length > 1}
				<button class="go" onclick={() => begin(nextIndex)}>{done > 0 ? 'Continue' : 'Start'} →</button>
			{/if}
		</div>
		<div class="bar" aria-hidden="true"><div style="width:{items.length ? (100 * done) / items.length : 0}%"></div></div>
		<ol class="items">
			{#each visible as it, i (it.key)}
				<li class:done={it.done}>
					<button class="check" role="checkbox" aria-checked={it.done} aria-label="{it.done ? 'Done' : 'Not done'}: {it.title}" onclick={() => toggle(i)}>{it.done ? '✓' : ''}</button>
					{#if i === 0}
						<span class="title"><span class="ic" aria-hidden="true">{ICON[it.kind]}</span>Read the lesson below</span>
					{:else}
						<button class="title link" onclick={() => begin(i)}>
							<span class="ic" aria-hidden="true">{ICON[it.kind] ?? '•'}</span>{it.title}
							{#if it.sub}<span class="sub">{it.sub}</span>{/if}
							{#if it.external}<span class="sub">↗</span>{/if}
						</button>
						{#if it.kind !== 'chapter' && it.href?.startsWith('/doc/')}<QuickAdd docId={Number(it.href.slice(5))} title={it.title} />{:else if it.external && it.kind === 'talk'}<QuickAdd url={it.href} title={it.title} />{/if}
					{/if}
				</li>
			{/each}
		</ol>
		{#if items.length > 7}
			<button class="more mono" onclick={() => (showAll = !showAll)}>{showAll ? 'show less' : `show all ${items.length}`}</button>
		{/if}
		<p class="tip">Start puts a bar at the bottom of the screen: <strong>Next ›</strong> checks off what you just read and opens the next one.</p>
	</section>
{/if}

<style>
	.lesson { margin: 22px 0 6px; padding: 14px 16px; border: 1px solid var(--accent-line); border-radius: 12px; background: color-mix(in srgb, var(--accent-dim) 60%, transparent); }
	.head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
	h2 { margin: 0; font-size: 11px; letter-spacing: 0.14em; color: var(--accent); font-weight: 600; }
	.count { margin: 2px 0 0; font-size: 14px; color: var(--text-soft); }
	.go { all: unset; background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 14px; padding: 9px 16px; border-radius: 8px; cursor: pointer; white-space: nowrap; }
	.go:focus-visible { outline: 2px solid var(--text); }
	.bar { height: 4px; border-radius: 2px; background: var(--border); margin: 10px 0 8px; overflow: hidden; }
	.bar div { height: 100%; background: var(--accent); transition: width 0.3s; }
	.items { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
	.items li { display: flex; align-items: center; gap: 10px; min-height: 40px; border-top: 1px solid var(--border); }
	.items li:first-child { border-top: 0; }
	.check { all: unset; width: 22px; height: 22px; flex: 0 0 22px; display: grid; place-items: center; border-radius: 6px; border: 1.5px solid var(--border-strong); color: var(--accent-ink); font-size: 13px; font-weight: 800; cursor: pointer; }
	.done .check { background: var(--accent); border-color: var(--accent); }
	.check:focus-visible { outline: 2px solid var(--accent); }
	.title { flex: 1; font-size: 14.5px; color: var(--text); display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 8px; }
	.title.link { all: unset; flex: 1; display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 8px; font-size: 14.5px; color: var(--text); cursor: pointer; padding: 8px 0; }
	.title.link:hover { color: var(--accent); }
	.title.link:focus-visible { outline: 2px solid var(--accent); border-radius: 4px; }
	.done .title { color: var(--text-faint); }
	.ic { width: 14px; color: var(--text-faint); font-size: 12px; }
	.sub { font-size: 12px; color: var(--text-faint); }
	.more { all: unset; font-size: 12px; color: var(--text-faint); cursor: pointer; padding: 6px 0 0 32px; }
	.tip { margin: 8px 0 0; font-size: 12px; color: var(--text-faint); }
</style>
