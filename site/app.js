// Iron Rod landing page: the demo reader and the request-access form.
(() => {
	const $ = (s, el = document) => el.querySelector(s);
	const $$ = (s, el = document) => [...el.querySelectorAll(s)];
	const year = String(new Date().getFullYear());
	$('#year').textContent = year;
	$('#year2').textContent = year;

	// ───────────── demo reader ─────────────
	const reader = $('#reader');
	const verses = $$('.verses li', reader);
	const side = { empty: $('#side-empty'), verse: $('#side-verse'), ref: $('#side-ref'), note: $('#side-note') };
	const COLORS = ['christ', 'promise', 'doctrine', 'question'];
	let current = null;

	function select(li) {
		verses.forEach((v) => v.classList.toggle('sel', v === li));
		current = li;
		side.empty.hidden = true;
		side.verse.hidden = false;
		side.ref.textContent = `1 NEPHI 8:${li.dataset.n}`;
		const color = COLORS.find((c) => li.classList.contains(`hl-${c}`)) ?? '';
		$$('#swatches .sw').forEach((b) => b.classList.toggle('on', !!color && b.dataset.c === color));
		side.note.innerHTML = li.dataset.n === '24'
			? '<p class="who mono">Dad · 2 days ago</p><p>The ones who made it didn\'t just touch the rod, they kept holding it the whole way through the mist.</p>'
			: '<p class="who mono">no notes yet</p><p>In the app, anyone in the family can add one here.</p>';
	}
	verses.forEach((li) => li.addEventListener('click', (e) => {
		if (e.target.closest('.ref')) return;
		if (!getSelection().isCollapsed) return; // selecting words, not tapping
		select(li);
	}));
	$$('#swatches .sw').forEach((b) => b.addEventListener('click', () => {
		if (!current) return;
		COLORS.forEach((c) => current.classList.remove(`hl-${c}`));
		current.classList.toggle('hl', !!b.dataset.c);
		if (b.dataset.c) current.classList.add(`hl-${b.dataset.c}`);
		select(current);
	}));

	// select a few words → a little bar to mark just those
	const bar = $('#wordbar');
	let range = null;
	document.addEventListener('selectionchange', () => {
		const sel = getSelection();
		if (sel.isCollapsed || !sel.rangeCount) {
			bar.hidden = true;
			return;
		}
		const r = sel.getRangeAt(0);
		const a = r.startContainer.parentElement?.closest('.verses .text');
		const b = r.endContainer.parentElement?.closest('.verses .text');
		if (!a || a !== b || !r.toString().trim()) {
			bar.hidden = true;
			return;
		}
		range = r.cloneRange();
		const box = r.getBoundingClientRect();
		const host = reader.getBoundingClientRect();
		bar.hidden = false;
		bar.style.left = `${Math.max(8, Math.min(box.left - host.left, host.width - 200))}px`;
		bar.style.top = `${Math.max(44, box.top - host.top - 46)}px`;
	});
	$$('#wordbar .sw').forEach((btn) => btn.addEventListener('mousedown', (e) => e.preventDefault()));
	$$('#wordbar .sw').forEach((btn) => btn.addEventListener('click', () => {
		if (!range) return;
		const mark = document.createElement('mark');
		mark.className = `w hl-${btn.dataset.w}`;
		try {
			mark.appendChild(range.extractContents());
			range.insertNode(mark);
		} catch { /* odd selection: ignore */ }
		getSelection().removeAllRanges();
		bar.hidden = true;
		range = null;
	}));

	// peek a reference without leaving your place
	const peek = $('#peek');
	$$('.ref', reader).forEach((r) => r.addEventListener('click', (e) => {
		e.stopPropagation();
		peek.hidden = false;
	}));
	$('#peek-close').addEventListener('click', () => (peek.hidden = true));
	document.addEventListener('keydown', (e) => { if (e.key === 'Escape') peek.hidden = true; });

	// ───────────── request access ─────────────
	const cfg = window.IRONROD ?? {};
	const form = $('#request');
	const msg = $('#form-msg');
	const send = $('#send');
	let tsToken = '';

	if (cfg.turnstileSiteKey) {
		window.onTurnstileLoad = () => window.turnstile.render('#ts', {
			sitekey: cfg.turnstileSiteKey, theme: 'dark',
			callback: (t) => (tsToken = t), 'expired-callback': () => (tsToken = '')
		});
		const s = document.createElement('script');
		s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=onTurnstileLoad';
		s.async = true;
		document.head.appendChild(s);
	}

	const say = (text, kind) => { msg.textContent = text; msg.className = `form-msg ${kind ?? ''}`; };

	form.addEventListener('submit', async (e) => {
		e.preventDefault();
		const data = Object.fromEntries(new FormData(form));
		if (!data.name.trim() || data.contact.trim().length < 3) return say('Add your name and an email or phone number.', 'err');
		if (cfg.turnstileSiteKey && !tsToken) return say('One moment, checking you\'re a person…', 'err');
		send.disabled = true;
		say('Sending…');
		try {
			const res = await fetch(`${cfg.api}/api/access-requests`, {
				method: 'POST',
				headers: { 'content-type': 'application/json', 'x-ironrod': '1' },
				body: JSON.stringify({ ...data, turnstile: tsToken || null })
			});
			if (!res.ok) {
				const body = await res.json().catch(() => ({}));
				throw new Error(typeof body.detail === 'string' ? body.detail : 'Something went wrong. Try again in a bit.');
			}
			form.classList.add('done');
			form.innerHTML = '<p class="form-msg ok">Got it, thanks! I\'ll be in touch soon with your invite.</p>';
		} catch (err) {
			say(err.message === 'Failed to fetch' ? 'Couldn\'t reach Iron Rod right now. Try again in a little while.' : err.message, 'err');
			window.turnstile?.reset();
			tsToken = '';
		} finally {
			send.disabled = false;
		}
	});
})();
