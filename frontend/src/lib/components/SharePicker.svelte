<script>
	import { session } from '#lib/session.svelte.js';

	/**
	 * Who can see a note. Tick any mix of: your household, everyone on Iron Rod,
	 * and your groups. "Only me" clears the rest; "Everyone" already includes
	 * the others, so they're shown as covered.
	 * @type {{ value: { everyone: boolean, household: boolean, group_ids: number[] }, label?: string }}
	 */
	let { value = $bindable(), label = 'visible to' } = $props();

	const groups = $derived(session.me?.groups ?? []);
	const household = $derived(session.me?.household ?? 'My household');
	const nothing = $derived(!value.everyone && !value.household && value.group_ids.length === 0);

	function onlyMe() {
		value = { everyone: false, household: false, group_ids: [] };
	}
	function toggle(key) {
		value = { ...value, [key]: !value[key] };
	}
	function toggleGroup(id) {
		const ids = value.group_ids.includes(id) ? value.group_ids.filter((g) => g !== id) : [...value.group_ids, id];
		value = { ...value, group_ids: ids };
	}

	export function describe(v = value) {
		if (v.everyone) return 'everyone on Iron Rod';
		const parts = [];
		if (v.household) parts.push(household);
		for (const g of groups) if (v.group_ids.includes(g.id)) parts.push(g.name);
		return parts.length ? parts.join(' + ') : 'only you';
	}
</script>

<div class="share" role="group" aria-label="Who can see this">
	<span class="mono lbl">{label}</span>
	<button type="button" class="opt mono" class:on={nothing} aria-pressed={nothing} onclick={onlyMe}>🔒 Only me</button>
	<button type="button" class="opt mono" class:on={value.household && !value.everyone} class:covered={value.everyone}
		aria-pressed={value.household || value.everyone} disabled={value.everyone} onclick={() => toggle('household')}>🏠 {household}</button>
	<button type="button" class="opt mono" class:on={value.everyone} aria-pressed={value.everyone} onclick={() => toggle('everyone')}>🌐 Everyone</button>
	{#each groups as g (g.id)}
		<button type="button" class="opt grp mono" class:on={value.group_ids.includes(g.id) && !value.everyone} class:covered={value.everyone}
			aria-pressed={value.group_ids.includes(g.id) || value.everyone} disabled={value.everyone} onclick={() => toggleGroup(g.id)}>{g.name}</button>
	{/each}
	{#if !groups.length}<a class="mono make" href="/family">+ make a group</a>{/if}
	<span class="mono summary">→ {describe()}</span>
</div>

<style>
	.share { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
	.lbl { font-size: 11px; color: var(--text-faint); margin-right: 4px; }
	.opt {
		height: 26px;
		padding: 0 9px;
		border: 1px solid var(--border-strong);
		border-radius: 13px;
		background: transparent;
		color: var(--text-muted);
		font-size: 11px;
		cursor: pointer;
	}
	.opt:hover:not(:disabled) { color: var(--text); border-color: var(--text-faint); }
	.opt.on { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	.opt.grp.on { background: #1d2140; border-color: #3b4580; color: var(--hl-doctrine); }
	.opt.covered { opacity: 0.55; border-style: dashed; color: var(--accent); cursor: default; }
	.make { font-size: 11px; color: var(--text-faint); text-decoration: none; margin-left: 4px; }
	.make:hover { color: var(--accent); }
	.summary { flex-basis: 100%; font-size: 11px; color: var(--text-faint); margin-top: 2px; }
</style>
