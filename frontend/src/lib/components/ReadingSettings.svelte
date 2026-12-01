<script>
	import { reading, setPrefs, READING_DEFAULT } from '#lib/prefs.svelte.js';

	/** Text size, line spacing and column width for the readers. */
	let { compact = false } = $props();
	const r = $derived(reading());
	const set = (k, v) => setPrefs({ reading: { ...r, [k]: v } });
	const isDefault = $derived(r.size === READING_DEFAULT.size && r.leading === READING_DEFAULT.leading && r.width === READING_DEFAULT.width);
</script>

<div class="rs" class:compact>
	<label>
		<span class="lbl">Text size <span class="mono v">{r.size}px</span></span>
		<span class="ctl">
			<button type="button" class="step" aria-label="Smaller text" onclick={() => set('size', Math.max(14, r.size - 1))}>A−</button>
			<input type="range" min="14" max="30" step="1" value={r.size} oninput={(e) => set('size', Number(e.currentTarget.value))} aria-label="Text size" />
			<button type="button" class="step big" aria-label="Larger text" onclick={() => set('size', Math.min(30, r.size + 1))}>A+</button>
		</span>
	</label>
	<label>
		<span class="lbl">Line spacing <span class="mono v">{r.leading.toFixed(1)}</span></span>
		<span class="ctl"><input type="range" min="1.3" max="2.2" step="0.1" value={r.leading} oninput={(e) => set('leading', Number(e.currentTarget.value))} aria-label="Line spacing" /></span>
	</label>
	<label>
		<span class="lbl">Column width <span class="mono v">{r.width}px</span></span>
		<span class="ctl"><input type="range" min="520" max="1100" step="20" value={r.width} oninput={(e) => set('width', Number(e.currentTarget.value))} aria-label="Column width" /></span>
	</label>
	{#if !compact}
		<p class="preview" style="font-size:{r.size}px; line-height:{r.leading}; max-width:{r.width}px">
			And it came to pass that I, Nephi, said unto my father: I will go and do the things which the Lord hath commanded.
		</p>
	{/if}
	<button type="button" class="reset mono" disabled={isDefault} onclick={() => setPrefs({ reading: { ...READING_DEFAULT } })}>reset to default</button>
</div>

<style>
	.rs { display: flex; flex-direction: column; gap: 12px; }
	label { display: flex; flex-direction: column; gap: 6px; }
	.lbl { font-size: 13px; color: var(--text-muted); display: flex; justify-content: space-between; }
	.v { color: var(--text-faint); font-size: 11px; }
	.ctl { display: flex; align-items: center; gap: 8px; }
	input[type='range'] { flex: 1; accent-color: var(--accent); height: 28px; }
	.step { width: 36px; height: 32px; border: 1px solid var(--border-strong); border-radius: 6px; background: transparent; color: var(--text-muted); font: 600 12px var(--font-scripture); cursor: pointer; }
	.step.big { font-size: 15px; }
	.step:hover { color: var(--text); }
	.preview { font-family: var(--font-scripture); color: var(--text); margin: 4px 0 0; padding: 12px 14px; border: 1px dashed var(--border-strong); border-radius: 8px; }
	.reset { align-self: flex-start; border: 0; background: none; color: var(--text-faint); font-size: 11px; cursor: pointer; padding: 2px 0; }
	.reset:hover:not(:disabled) { color: var(--accent); }
	.reset:disabled { opacity: 0.4; cursor: default; }
</style>
