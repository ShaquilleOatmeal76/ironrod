<script>
	/** Centered card used by the sign-in, first-run and join pages. */
	/** @type {{ title: string, subtitle?: string, children: any }} */
	let { title, subtitle = '', children } = $props();
</script>

<div class="wrap">
	<div class="card">
		<div class="brand">
			<svg width="34" height="34" viewBox="0 0 26 26" aria-hidden="true"><rect x="1" y="1" width="24" height="24" rx="5" fill="none" stroke="var(--accent)" stroke-width="1.6" /><path d="M13 6v14" stroke="var(--accent)" stroke-width="2.2" stroke-linecap="round" /><circle cx="13" cy="6" r="1.8" fill="var(--accent)" /></svg>
			<span class="mono">ironrod</span>
		</div>
		<h1>{title}</h1>
		{#if subtitle}<p class="sub">{subtitle}</p>{/if}
		{@render children()}
	</div>
</div>

<style>
	.wrap {
		min-height: 100dvh;
		display: grid;
		place-items: center;
		padding: calc(24px + env(safe-area-inset-top)) 16px calc(24px + env(safe-area-inset-bottom));
		box-sizing: border-box;
		background:
			radial-gradient(600px 300px at 50% 0%, #0f2a2855, transparent),
			linear-gradient(var(--border) 1px, transparent 1px) 0 0 / 32px 32px,
			linear-gradient(90deg, var(--border) 1px, transparent 1px) 0 0 / 32px 32px,
			var(--bg);
		background-blend-mode: normal, soft-light, soft-light, normal;
	}
	.card {
		width: min(420px, 100%);
		min-width: 0;
		background: var(--bg-raised);
		border: 1px solid var(--border-strong);
		border-radius: 12px;
		padding: 28px 28px 24px;
		box-shadow: 0 24px 60px #000a;
	}
	.brand { display: flex; align-items: center; gap: 10px; font-weight: 600; letter-spacing: 0.04em; margin-bottom: 20px; }
	h1 { font-size: 22px; margin: 0 0 6px; }
	.sub { color: var(--text-muted); font-size: 14px; line-height: 1.5; margin: 0 0 20px; }
	.card :global(form) { display: flex; flex-direction: column; gap: 14px; }
	.card :global(label) { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--text-muted); }
	.card :global(input) {
		height: 42px;
		padding: 0 12px;
		border-radius: var(--radius);
		border: 1px solid var(--border-strong);
		background: var(--surface);
		color: var(--text);
		font: 15px var(--font-ui);
		width: 100%;
		min-width: 0;
	}
	.card :global(input:focus) { outline: none; border-color: var(--accent); }
	.card :global(.hint) { font-size: 12px; color: var(--text-faint); }
	.card :global(button[type='submit']) {
		height: 44px;
		margin-top: 4px;
		border: 0;
		border-radius: var(--radius);
		background: var(--accent);
		color: var(--accent-ink);
		font-size: 15px;
		font-weight: 700;
		cursor: pointer;
	}
	.card :global(button[type='submit']:disabled) { opacity: 0.5; cursor: default; }
	.card :global(.error) { color: var(--hl-promise); font-size: 13px; margin: 0; }
</style>
