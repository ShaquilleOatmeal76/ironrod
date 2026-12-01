<script>
	import { api } from '#lib/api.js';
	import { labels, setLabels, paint } from '#lib/highlights.svelte.js';
	import { sortable, moved } from '#lib/sortable.js';

	/** Your highlight labels: rename, recolor, reorder, add, delete. Uses panel.css classes. */
	let err = $state('');
	let colorFor = $state(/** @type {number|null} */ (null)); // which label's color picker is open
	let newName = $state('');
	let newColor = $state('');
	let removing = $state(/** @type {any} */ (null)); // label being deleted (asks what to do)
	let moveTo = $state(/** @type {number|null} */ (null));
	let order = $state(/** @type {any[]} */ ([]));

	$effect(() => {
		order = [...labels.list];
	});
	const unusedColor = $derived(labels.palette.find((c) => !labels.list.some((l) => l.color === c)) ?? labels.palette[0]);

	async function run(fn) {
		err = '';
		try {
			setLabels(await fn());
		} catch (e) {
			err = e.message;
		}
	}

	function rename(l, value) {
		const name = value.trim();
		if (!name || name === l.name) return;
		run(() => api.editLabel(l.id, { name }));
	}
	function recolor(l, color) {
		colorFor = null;
		if (color !== l.color) run(() => api.editLabel(l.id, { color }));
	}
	function saveOrder() {
		run(() => api.orderLabels(order.map((l) => l.id)));
	}
	function nudge(i, d) {
		const j = i + d;
		if (j < 0 || j >= order.length) return;
		order = moved(order, i, j);
		saveOrder();
	}
	async function add(e) {
		e.preventDefault();
		if (!newName.trim()) return;
		await run(() => api.addLabel(newName.trim(), newColor || unusedColor));
		if (!err) {
			newName = '';
			newColor = '';
		}
	}
	function askDelete(l) {
		if (!l.count) return run(() => api.deleteLabel(l.id));
		removing = l;
		moveTo = labels.list.find((x) => x.id !== l.id)?.id ?? null;
	}
	async function confirmDelete(keep) {
		const l = removing;
		removing = null;
		await run(() => api.deleteLabel(l.id, keep ? moveTo : null));
	}
</script>

<section class="panel" id="labels">
	<h2>Highlight labels</h2>
	<p class="help">
		Your own highlight meanings, up to {labels.max}. The first nine get number keys. Renaming or recoloring updates every
		verse you've marked with it. Only you see your highlights.
	</p>

	<ul class="labels" use:sortable={{ onmove: (a, b) => (order = moved(order, a, b)), ondone: saveOrder }}>
		{#each order as l, i (l.id)}
			<li data-sort-index={i}>
				<span class="handle" data-sort-handle title="Drag to reorder" aria-hidden="true">⋮⋮</span>
				<span class="key mono">{l.key ?? '·'}</span>
				<button class="swatch" style="--c:{paint(l.color)}" aria-label="Color for {l.name}: {l.color}. Change" aria-expanded={colorFor === l.id}
					onclick={() => (colorFor = colorFor === l.id ? null : l.id)}></button>
				<input class="inp name" value={l.name} maxlength="24" aria-label="Label name"
					onblur={(e) => rename(l, e.currentTarget.value)}
					onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
				{#if l.count}<a class="count mono" href="/highlights?label={l.id}">{l.count} highlight{l.count === 1 ? '' : 's'} →</a>{:else}<span class="count mono">unused</span>{/if}
				<span class="moves">
					<button class="mini" aria-label="Move {l.name} up" disabled={i === 0} onclick={() => nudge(i, -1)}>↑</button>
					<button class="mini" aria-label="Move {l.name} down" disabled={i === order.length - 1} onclick={() => nudge(i, 1)}>↓</button>
					<button class="mini del" aria-label="Delete {l.name}" onclick={() => askDelete(l)}>✕</button>
				</span>
				{#if colorFor === l.id}
					<div class="palette" role="group" aria-label="Pick a color for {l.name}">
						{#each labels.palette as c}
							<button class="pc" class:on={c === l.color} style="--c:{paint(c)}" aria-label={c} aria-pressed={c === l.color} onclick={() => recolor(l, c)}></button>
						{/each}
					</div>
				{/if}
			</li>
		{/each}
	</ul>

	{#if removing}
		<div class="ask" role="alertdialog" aria-labelledby="ask-t">
			<p id="ask-t"><strong>{removing.count} highlight{removing.count === 1 ? '' : 's'}</strong> use “{removing.name}”. What should happen to them?</p>
			<div class="row">
				<label class="field" style="flex:0 1 220px">Move them to
					<select bind:value={moveTo}>
						{#each labels.list.filter((x) => x.id !== removing.id) as x (x.id)}<option value={x.id}>{x.name}</option>{/each}
					</select>
				</label>
				<button class="btn" disabled={!moveTo} onclick={() => confirmDelete(true)}>Move & delete label</button>
				<button class="btn danger" onclick={() => confirmDelete(false)}>Remove those highlights</button>
				<button class="btn ghost" onclick={() => (removing = null)}>Cancel</button>
			</div>
		</div>
	{/if}

	{#if labels.list.length < labels.max}
		<form class="row add" onsubmit={add}>
			<label class="field">New label<input bind:value={newName} maxlength="24" placeholder="e.g. Temple, Faith, To share" /></label>
			<div class="palette inline" role="group" aria-label="Color for the new label">
				{#each labels.palette as c}
					<button type="button" class="pc" class:on={(newColor || unusedColor) === c} style="--c:{paint(c)}" aria-label={c} aria-pressed={(newColor || unusedColor) === c} onclick={() => (newColor = c)}></button>
				{/each}
			</div>
			<button class="btn" type="submit" disabled={!newName.trim()}>Add</button>
		</form>
	{:else}
		<p class="help mono">// {labels.max} is the most. rename or delete one to make room</p>
	{/if}
	{#if err}<p class="err" role="alert">{err}</p>{/if}
</section>

<style>
	.labels { list-style: none; margin: 0 0 14px; padding: 0; display: flex; flex-direction: column; gap: 4px; }
	.labels li { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 8px; background: var(--bg); border: 1px solid var(--border); }
	.labels li:global(.sorting) { border-color: var(--accent-line); box-shadow: 0 6px 18px #0008; }
	.handle { cursor: grab; color: var(--text-faint); font-size: 14px; padding: 4px 2px; touch-action: none; user-select: none; letter-spacing: -2px; }
	.key { width: 14px; text-align: center; font-size: 12px; color: var(--text-faint); }
	.swatch { width: 26px; height: 26px; border-radius: 6px; border: 2px solid transparent; background: var(--c); cursor: pointer; }
	.swatch:hover, .swatch[aria-expanded='true'] { border-color: var(--text); }
	.name { flex: 1 1 140px; height: 34px !important; }
	.count { font-size: 11px; color: var(--text-faint); min-width: 70px; }
	.moves { display: flex; gap: 2px; }
	.mini { width: 30px; height: 30px; border: 1px solid var(--border-strong); border-radius: 6px; background: transparent; color: var(--text-muted); cursor: pointer; }
	.mini:disabled { opacity: 0.3; cursor: default; }
	.mini.del:hover { color: var(--hl-promise); border-color: #5a3a1a; }
	.palette { flex-basis: 100%; display: flex; flex-wrap: wrap; gap: 6px; padding: 6px 0 2px 52px; }
	.palette.inline { flex-basis: auto; padding: 0; align-self: center; }
	.pc { width: 24px; height: 24px; border-radius: 50%; border: 2px solid transparent; background: var(--c); cursor: pointer; }
	.pc.on { border-color: var(--text); box-shadow: 0 0 0 2px var(--bg); }
	.ask { border: 1px solid #5a3a1a; background: #2a1d0b55; border-radius: 8px; padding: 12px 14px; margin-bottom: 14px; }
	.ask p { margin: 0 0 10px; font-size: 14px; color: var(--text-soft); }
	.add { align-items: center; }
	@media (max-width: 600px) { .palette { padding-left: 0; } .count { min-width: 0; } }
</style>
