<script>
	import { onMount } from 'svelte';

	/**
	 * The notes/links panel beside the reader.
	 * - Computer: a column on the right, shown only while `open`; drag its left
	 *   edge (or focus the edge and use ← →) to resize. Double-click resets.
	 *   The width is remembered on this device.
	 * - Phone/tablet: a bottom sheet that slides up.
	 * @type {{ open: boolean, onclose?: () => void, label?: string, children: any }}
	 */
	let { open, onclose, label = 'Details', children } = $props();

	const KEY = 'ironrod:panel-width';
	const DEFAULT = 380;
	const MIN = 300;
	let width = $state(DEFAULT);
	let dragging = $state(false);

	const max = () => Math.max(MIN, Math.min(760, Math.round(window.innerWidth * 0.55)));
	const clamp = (w) => Math.max(MIN, Math.min(max(), Math.round(w)));

	onMount(() => {
		try {
			const saved = Number(localStorage.getItem(KEY));
			if (saved) width = clamp(saved);
		} catch {
			/* storage off */
		}
	});

	function save() {
		try {
			localStorage.setItem(KEY, String(width));
		} catch {
			/* storage off */
		}
	}

	function down(e) {
		e.preventDefault();
		dragging = true;
		/** @type {HTMLElement} */ (e.currentTarget).setPointerCapture(e.pointerId);
	}
	function move(e) {
		if (dragging) width = clamp(window.innerWidth - e.clientX);
	}
	function up() {
		if (!dragging) return;
		dragging = false;
		save();
	}
	function key(e) {
		if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
			e.preventDefault();
			width = clamp(width + (e.key === 'ArrowLeft' ? 24 : -24));
			save();
		}
	}
	function reset() {
		width = clamp(DEFAULT);
		save();
	}
</script>

<aside class="side" class:open class:dragging style="--w: {width}px" aria-label={label} aria-hidden={!open}>
	<!-- a focusable splitter is the standard pattern for resizable panes -->
	<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
	<div
		class="grip"
		role="separator"
		aria-orientation="vertical"
		aria-label="Resize panel"
		aria-valuenow={width}
		aria-valuemin={MIN}
		tabindex="0"
		title="Drag to resize · double-click to reset"
		onpointerdown={down}
		onpointermove={move}
		onpointerup={up}
		onpointercancel={up}
		ondblclick={reset}
		onkeydown={key}
	></div>
	{#if open}{@render children()}{/if}
</aside>

{#if open && onclose}
	<!-- tap outside the sheet to close it (phones only; hidden on computers) -->
	<button class="scrim" aria-label="Close panel" tabindex="-1" onclick={onclose}></button>
{/if}

<style>
	.side {
		position: relative;
		display: none;
		flex: 0 0 var(--w);
		width: var(--w);
		min-height: 0;
		border-left: 1px solid var(--border);
		background: var(--bg-raised);
	}
	.side.open { display: block; }
	.grip {
		position: absolute;
		left: -4px;
		top: 0;
		bottom: 0;
		width: 8px;
		z-index: 5;
		cursor: col-resize;
		touch-action: none;
	}
	.grip::after {
		content: '';
		position: absolute;
		left: 3px;
		top: 0;
		bottom: 0;
		width: 2px;
		background: transparent;
		transition: background 0.15s;
	}
	.grip:hover::after, .grip:focus-visible::after, .dragging .grip::after { background: var(--accent-line); }
	.grip:focus-visible { outline: none; }
	.dragging { user-select: none; }
	.scrim { display: none; }

	/* Below desktop width the panel becomes a bottom sheet. */
	@media (max-width: 1100px) {
		.side {
			display: block;
			position: fixed; left: 0; right: 0; bottom: var(--mobile-nav-h); z-index: 40;
			width: auto; height: min(72dvh, 640px, calc(100dvh - var(--mobile-nav-h) - 80px));
			border-left: 0; border-top: 1px solid var(--border-strong);
			border-radius: 16px 16px 0 0; overflow: hidden;
			box-shadow: 0 -16px 40px rgba(0, 0, 0, 0.5);
			transform: translateY(105%); transition: transform 0.2s ease;
			visibility: hidden;
		}
		.side.open { transform: none; visibility: visible; }
		.grip { display: none; }
		.scrim { display: block; position: fixed; inset: 0; z-index: 39; border: 0; background: #0006; }
	}
</style>
