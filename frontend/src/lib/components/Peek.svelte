<script>
	// A scripture reference opened in place: the verses slide up over the page
	// (beside it on a computer), with highlighting and a note right there.
	// Close it and you're exactly where you were. "Open chapter" goes there for real.
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, refHref } from '#lib/api.js';
	import { peek, closePeek } from '#lib/peek.svelte.js';
	import { labels, labelById, paint } from '#lib/highlights.svelte.js';
	import NoteEditor from './NoteEditor.svelte';

	let data = $state(/** @type {any} */ (null));
	let error = $state('');
	let writing = $state(false);
	let saved = $state('');
	/** @type {HTMLElement|undefined} */
	let sheet = $state();

	async function load() {
		error = '';
		try {
			data = await api.passage(peek.start, peek.end);
		} catch (e) {
			error = e.message;
		}
	}

	$effect(() => {
		if (!peek.open) return;
		peek.start;
		peek.end;
		data = null;
		writing = false;
		saved = '';
		load();
		queueMicrotask(() => sheet?.focus());
	});

	// any navigation closes it
	$effect(() => {
		page.url.pathname;
		closePeek();
	});

	const allSame = $derived(data?.verses.length ? data.verses.every((v) => v.highlight === data.verses[0].highlight) : false);
	const current = $derived(allSame ? data.verses[0].highlight : null);

	async function highlight(id) {
		const next = current === id ? null : id;
		for (const v of data.verses) v.highlight = next; // show it right away
		try {
			await api.setHighlight(peek.start, data.verses.at(-1).id, next);
		} catch (e) {
			error = e.message;
			load();
		}
	}

	async function addNote(html, share) {
		await api.createNote(html, peek.start, peek.end, share);
		writing = false;
		saved = 'Note saved';
		data.notes++;
	}

	function open() {
		const r = data?.ref;
		closePeek();
		if (r) goto(refHref(r));
	}
</script>

<svelte:window onkeydown={(e) => { if (peek.open && e.key === 'Escape' && !writing) closePeek(); }} />

{#if peek.open}
	<button class="scrim" aria-label="Close" onclick={closePeek}></button>
	<div class="peek" role="dialog" aria-modal="true" aria-labelledby="peek-title" tabindex="-1" bind:this={sheet}>
		<header>
			<div class="grab" aria-hidden="true"></div>
			<h2 id="peek-title">{data?.ref.label ?? peek.label}</h2>
			<button class="x" aria-label="Close" onclick={closePeek}>×</button>
		</header>

		<div class="body">
			{#if error}
				<p class="err" role="alert">{error}</p>
			{:else if !data}
				<p class="dim mono">loading…</p>
			{:else}
				<div class="verses">
					{#each data.verses as v, i (v.id)}
						{@const hl = v.highlight ? labelById(v.highlight) : null}
						{#if i > 0 && v.chapter !== data.verses[i - 1].chapter}<p class="chap mono">chapter {v.chapter}</p>{/if}
						<p class="v"><span class="n mono">{v.number}</span><span class:hl={!!hl} style={hl ? `--c:${paint(hl.color)}` : ''}>{v.text}</span></p>
					{/each}
					{#if data.truncated}<p class="dim mono">… open the chapter to read the rest</p>{/if}
				</div>
			{/if}
		</div>

		{#if data}
			<div class="tools">
				<div class="labels" role="group" aria-label="Highlight">
					{#each labels.list as h (h.id)}
						<button class="sw" class:on={current === h.id} style="--c:{paint(h.color)}" aria-pressed={current === h.id} title={h.name} aria-label="Highlight as {h.name}" onclick={() => highlight(h.id)}></button>
					{/each}
				</div>
				{#if writing}
					<NoteEditor onsave={addNote} oncancel={() => (writing = false)} autofocus saveLabel="Save note" sharing />
				{:else}
					<div class="row">
						<button class="btn ghost" onclick={() => ((writing = true), (saved = ''))}>✎ Note{#if data.notes} <span class="mono cnt">{data.notes}</span>{/if}</button>
						<span class="ok mono">{saved}</span>
						<span class="grow"></span>
						<button class="btn" onclick={open}>Open chapter →</button>
					</div>
				{/if}
			</div>
		{/if}
	</div>
{/if}

<style>
	.scrim { all: unset; position: fixed; inset: 0; z-index: 70; background: #0007; animation: fade 0.15s ease-out; }
	.peek {
		position: fixed;
		z-index: 71;
		right: 16px;
		top: calc(72px + env(safe-area-inset-top));
		bottom: 16px;
		width: min(460px, calc(100vw - 32px));
		display: flex;
		flex-direction: column;
		background: var(--surface);
		border: 1px solid var(--border-strong);
		border-radius: 14px;
		box-shadow: 0 24px 60px #000c;
		animation: slide 0.18s ease-out;
		outline: none;
	}
	@media (max-width: 760px) {
		.peek {
			left: 0;
			right: 0;
			top: auto;
			bottom: 0;
			width: auto;
			max-height: 78dvh;
			border-radius: 16px 16px 0 0;
			border-bottom: 0;
			padding-bottom: env(safe-area-inset-bottom);
			animation: up 0.2s ease-out;
		}
	}
	header { display: flex; align-items: center; gap: 8px; padding: 12px 12px 8px 18px; border-bottom: 1px solid var(--border); position: relative; }
	.grab { display: none; }
	@media (max-width: 760px) {
		.grab { display: block; position: absolute; left: 50%; top: 6px; transform: translateX(-50%); width: 36px; height: 4px; border-radius: 2px; background: var(--border-strong); }
		header { padding-top: 16px; }
	}
	h2 { margin: 0; flex: 1; font-family: var(--font-scripture); font-size: 20px; font-weight: 600; color: var(--text); }
	.x { all: unset; width: 36px; height: 36px; display: grid; place-items: center; font-size: 24px; color: var(--text-faint); cursor: pointer; border-radius: 8px; }
	.x:focus-visible { outline: 2px solid var(--accent); }
	.body { flex: 1; overflow-y: auto; padding: 12px 18px; min-height: 80px; }
	.verses { display: flex; flex-direction: column; gap: 10px; }
	.v { margin: 0; display: flex; gap: 10px; font-family: var(--font-scripture); font-size: 17px; line-height: 1.6; color: var(--text); }
	.n { flex: 0 0 22px; font-size: 11px; color: var(--text-faint); padding-top: 5px; text-align: right; }
	.hl { background: color-mix(in srgb, var(--c) 16%, transparent); box-shadow: inset 0 -2px 0 color-mix(in srgb, var(--c) 60%, transparent); border-radius: 2px; -webkit-box-decoration-break: clone; box-decoration-break: clone; }
	.chap { margin: 8px 0 0 32px; font-size: 11px; color: var(--text-faint); letter-spacing: 0.08em; }
	.dim { color: var(--text-faint); font-size: 12px; }
	.tools { border-top: 1px solid var(--border); padding: 10px 14px 12px; display: flex; flex-direction: column; gap: 10px; }
	.labels { display: flex; flex-wrap: wrap; gap: 8px; }
	.sw { all: unset; width: 30px; height: 30px; border-radius: 8px; background: color-mix(in srgb, var(--c) 30%, transparent); border: 2px solid transparent; cursor: pointer; }
	.sw.on { border-color: var(--c); background: var(--c); }
	.sw:focus-visible { outline: 2px solid var(--text); }
	.row { display: flex; align-items: center; gap: 8px; }
	.grow { flex: 1; }
	.btn { all: unset; padding: 9px 14px; border-radius: 8px; background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 14px; cursor: pointer; }
	.btn.ghost { background: transparent; border: 1px solid var(--border-strong); color: var(--text-muted); font-weight: 600; }
	.btn:focus-visible { outline: 2px solid var(--text); }
	.cnt { font-size: 11px; color: var(--hl-promise); }
	.ok { font-size: 12px; color: var(--accent); }
	@keyframes up { from { transform: translateY(24px); opacity: 0; } }
	@keyframes slide { from { transform: translateX(16px); opacity: 0; } }
	@keyframes fade { from { opacity: 0; } }
	@media (prefers-reduced-motion: reduce) { .peek, .scrim { animation: none; } }
</style>
