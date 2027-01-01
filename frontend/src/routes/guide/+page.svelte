<script>
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { reader, install, openInstall } from '#lib/reader.svelte.js';
	import { session, isAdmin } from '#lib/session.svelte.js';
	import { api } from '#lib/api.js';
	import { openPalette } from '#lib/commands.svelte.js';

	$effect(() => {
		reader.current = null;
		reader.verse = null;
	});

	// Show phone or computer steps. Guess from screen size; the reader can switch.
	let device = $state(/** @type {'phone' | 'computer'} */ ('computer'));
	let active = $state('start');
	const welcome = $derived(page.url.searchParams.has('welcome'));
	const phone = $derived(device === 'phone');

	const sections = [
		['start', 'Getting started'],
		['read', 'Reading'],
		['highlight', 'Highlighting'],
		['notes', 'Notes'],
		['links', 'Linking verses'],
		['talks', 'Talks & split view'],
		['plans', 'Reading plans'],
		['family', 'Family & sharing'],
		['journal', 'Your journal'],
		['search', 'Finding anything'],
		['keys', 'Keyboard shortcuts'],
		['help', 'Questions & fixes'],
		['admin', 'For admins']
	];

	onMount(() => {
		if (session.me && !session.me.guide_seen) {
			session.me.guide_seen = true;
			api.markGuideSeen().catch(() => {});
		}
		try {
			const saved = localStorage.getItem('ironrod.guide.device');
			device = saved === 'phone' || saved === 'computer' ? saved : window.innerWidth <= 900 ? 'phone' : 'computer';
		} catch {
			device = window.innerWidth <= 900 ? 'phone' : 'computer';
		}
		if (page.url.hash) document.getElementById(page.url.hash.slice(1))?.scrollIntoView();

		// highlight the section you're reading in the contents list
		const obs = new IntersectionObserver(
			(entries) => {
				for (const e of entries) if (e.isIntersecting) active = e.target.id;
			},
			{ rootMargin: '-20% 0px -70% 0px' }
		);
		for (const [id] of sections) {
			const el = document.getElementById(id);
			if (el) obs.observe(el);
		}
		return () => obs.disconnect();
	});

	function setDevice(d) {
		device = d;
		try {
			localStorage.setItem('ironrod.guide.device', d);
		} catch {
			/* storage off */
		}
	}

	function jump(e, id) {
		e.preventDefault();
		document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
		history.replaceState(history.state, '', `#${id}`);
	}

	const firstFive = [
		[['⌘', 'K'], 'Open the search box (on Windows: Ctrl K). Works everywhere.'],
		[['j'], 'Next verse (k goes back).'],
		[['1'], 'Highlight the selected verse. 1–9 are your highlight labels.'],
		[['n'], 'Write a note on the selected verse.'],
		[['?'], 'Show every shortcut. Press esc to close.']
	];

	const allKeys = [
		{
			title: 'Anywhere',
			rows: [
				['⌘K or Ctrl K', 'open the search box (works even while typing)'],
				['/', 'open the search box'],
				['?', 'list of all shortcuts'],
				['g then f', 'family feed'],
				['g then j', 'journal'],
				['g then n', 'all notes'],
				['g then m', 'my highlights'],
				['g then p', 'plans & today’s reading'],
				['g then t', 'talks & lessons'],
				['g then v', 'split view'],
				['g then g', 'study graph'],
				['g then s', 'search page'],
				['g then r', 'back to where you were reading'],
				['g then h', 'this guide'],
				['b', 'show / hide the sidebar (computer)']
			]
		},
		{
			title: 'While reading',
			rows: [
				['j or ↓', 'select the next verse'],
				['k or ↑', 'select the previous verse'],
				[']', 'next chapter'],
				['[', 'previous chapter'],
				['m', 'mark this chapter as read'],
				['esc', 'unselect the verse']
			]
		},
		{
			title: 'With a verse selected',
			rows: [
				['1 … 9', 'highlight with your labels, in your order'],
				['same number again', 'remove the highlight'],
				['shift + j', 'add the next verse to the selection'],
				['shift + k', 'add the previous verse'],
				['n', 'write a note'],
				['l', 'link to another verse'],
				['y', 'copy the verse with its reference']
			]
		},
		{
			title: 'Writing a note or journal entry',
			rows: [
				['@', 'insert a verse, e.g. @alma 32:21'],
				['#', 'add a tag, e.g. #faith'],
				['⌘↵ or Ctrl ↵', 'save'],
				['esc', 'cancel editing']
			]
		},
		{
			title: 'Inside the search box',
			rows: [
				['↑ ↓', 'move through results'],
				['↵ (Enter)', 'open the result'],
				['tab', 'switch: all · verses · notes · commands'],
				['> at the start', 'show commands only'],
				['# at the start', 'search tags only'],
				['esc', 'close']
			]
		},
		{
			title: 'Talks & split view',
			rows: [
				['s', '(reading a talk) open it next to scripture'],
				['click', 'select a verse or paragraph'],
				['shift + click', 'select several verses in a row'],
				['↵ (Enter)', 'link what you selected']
			]
		}
	];
</script>

<svelte:head><title>Guide · Iron Rod</title></svelte:head>

{#snippet keys(list)}{#each list as k, i}{#if i}<span class="plus">+</span>{/if}<kbd>{k}</kbd>{/each}{/snippet}
{#snippet try_(href, label)}<a class="try mono" {href}>{label} →</a>{/snippet}

<div class="guide">
	<nav class="toc" aria-label="Guide contents">
		<div class="toc-title mono">CONTENTS</div>
		{#each sections as [id, label]}
			{#if id !== 'admin' || isAdmin()}
				<a href="#{id}" class:on={active === id} onclick={(e) => jump(e, id)}>{label}</a>
			{/if}
		{/each}
	</nav>

	<article class="body">
		<header class="hero">
			{#if welcome}
				<div class="welcome">
					<p class="mono hi">// welcome{session.me ? `, ${session.me.name.split(' ')[0]}` : ''}! your account is ready</p>
					<p>Take a few minutes with this guide first. You can come back any time from <strong>Guide &amp; help</strong> in the menu, or by pressing <kbd>g</kbd> then <kbd>h</kbd>.</p>
					<div class="welcome-go">
						<a class="go" href="#start" onclick={(e) => jump(e, 'start')}>Start the tour ↓</a>
						<a class="skip mono" href="/read/bofm/1-ne/1">skip for now, start reading →</a>
					</div>
				</div>
			{/if}
			<h1>How to use Iron Rod</h1>
			<p class="lede">
				Iron Rod is our family's scripture study app. Read the standard works, mark what stands out, write notes,
				share them with family, and keep a private journal. This page walks through all of it. You don't need to read it
				in one go; jump to whatever you need.
			</p>
			<div class="device" role="radiogroup" aria-label="Show steps for">
				<span class="mono">show steps for</span>
				<button role="radio" aria-checked={phone} class:on={phone} onclick={() => setDevice('phone')}>📱 Phone or tablet</button>
				<button role="radio" aria-checked={!phone} class:on={!phone} onclick={() => setDevice('computer')}>💻 Computer</button>
			</div>
		</header>

		<!-- ───────────────────────── getting started -->
		<section id="start">
			<h2><span class="num mono">01</span>Getting started</h2>
			<h3>Signing in</h3>
			<p>
				You made a username and password when you opened your invite link. Use those to sign in. You'll stay signed in on
				that device for about two months. If you forget your password, ask {isAdmin() ? 'another admin (or reset it yourself from Family)' : 'the family admin'} to reset it.
			</p>
			<h3>Two-step sign-in (recommended)</h3>
			<p>
				Because Iron Rod can be reached from the internet, turn on <strong>two-step sign-in</strong> under
				<a href="/account">Account</a>. After that, signing in on a new device also asks for a 6-digit code from an
				authenticator app on your phone (Google Authenticator, Microsoft Authenticator, 1Password, or the iPhone's
				Passwords app). Even if someone guessed your password, they couldn't get in without your phone.
			</p>
			<ul class="steps">
				<li>Account → <strong>Turn on two-step sign-in</strong> → type your password.</li>
				<li>In your authenticator app, add an account and scan the square code{phone ? ' (or tap “Can’t scan?” and type the key)' : ''}.</li>
				<li>Type the 6-digit code the app shows, then <strong>save the recovery codes</strong> it gives you. They get you in if you lose your phone.</li>
			</ul>
			<h3>Put it on your home screen</h3>
			<p>Iron Rod can be installed like an app, with its own icon, full screen, no browser bars.</p>
			{#if install.installed}
				<p class="ok-line">✓ You're using the installed app right now.</p>
			{:else}
				<p><button class="install-btn" onclick={openInstall}>↓ Install Iron Rod</button></p>
				<p class="dim">The button knows which phone and browser you're on and shows the exact steps for it (or installs it in one tap, on Android and computers).</p>
			{/if}
			<div class="note">
				<strong>Can't reach the page?</strong> Iron Rod runs on a computer at our house. Our address is
				<code>app.theironrodproject.com</code>. If an old Iron Rod icon on your phone stopped working, delete it, open that
				address, sign in and install again. Your notes and highlights are all still there.
			</div>
			<h3>Finding your way around</h3>
			{#if phone}
				<p>The bar at the bottom has the places you'll use every day: <strong>Read</strong>, <strong>Plans</strong>, <strong>Feed</strong> (what your family is writing) and <strong>Journal</strong>.
					<strong>More</strong> opens everything else: Notes, Highlights, Library, Split view, Family, Account and this guide. The <strong>magnifying glass</strong> (top right) searches.
					The <strong>☰</strong> button (top left) opens the full list of books. You can rearrange that list with <strong>⚙ customize sidebar</strong> at its bottom. Your <strong>initials</strong> (top right) open your account menu.</p>
			{:else}
				<p>The left side lists every book of scripture, with links to the feed, journal, plans, talks and notes above it.
					It's grouped into <strong>Study</strong>, <strong>Mine</strong> and <strong>Family</strong>. Make it yours with
					<strong>⚙ customize sidebar</strong> at the bottom: drag things into your order (scripture volumes too), or hide what you don't use. It's saved to your account.
					Want more room to read? Hide it with the <strong>☰</strong> button at the top left (or press <kbd>b</kbd>), and bring it back the same way.
					The box at the top is search, and your <strong>initials</strong> (top right) open your account menu.</p>
			{/if}
		</section>

		<!-- ───────────────────────── reading -->
		<section id="read">
			<h2><span class="num mono">02</span>Reading</h2>
			<ul class="steps">
				{#if phone}
					<li>Tap <strong>☰</strong>, pick a volume (like Book of Mormon), then a book, then a chapter number.</li>
					<li>Or tap the <strong>magnifying glass</strong> (top right) and type a reference like <code>alma 32</code>.</li>
				{:else}
					<li>Click a volume on the left, then a book, then a chapter number.</li>
					<li>Or press {@render keys(['/'])} and type a reference like <code>alma 32</code>, then Enter.</li>
				{/if}
				<li>The next and previous chapter buttons are at the bottom of every chapter{#if !phone} (or press <kbd>]</kbd> and <kbd>[</kbd>){/if}.</li>
				<li>When you finish a chapter, tap <strong>Mark as read</strong> at the bottom{#if !phone} (or press <kbd>m</kbd>){/if}. That's what builds your streak and moves your reading plan along.</li>
			</ul>
			<p>The <strong>Read</strong> button always takes you back to where you left off.</p>
			{@render try_('/read/bofm/1-ne/1', 'Open 1 Nephi 1')}
		</section>

		<!-- ───────────────────────── highlights -->
		<section id="highlight">
			<h2><span class="num mono">03</span>Highlighting</h2>
			<p>{phone ? 'Tap' : 'Click'} any verse to select it. A row of buttons appears under it: your <strong>highlight labels</strong>. Highlights have a <em>meaning</em>, not just a color, so later you can find every promise or every question you marked.</p>
			<p>Everyone starts with these eight{#if !phone}, on number keys <kbd>1</kbd>–<kbd>8</kbd>{/if}:</p>
			<div class="swatches">
				{#each [['amber', 'Promise', 'blessings the Lord promises'], ['teal', 'Christ', 'about the Savior'], ['blue', 'Doctrine', 'teachings & principles'], ['purple', 'Question', 'something to ponder or ask'], ['red', 'Commandment', 'things the Lord asks us to do'], ['green', 'Prophecy', 'foretold events'], ['sky', 'Covenant', 'promises we make with God'], ['pink', 'Favorite', 'verses you love']] as [c, n, d]}
					<div><span class="sw" style="background:var(--pal-{c})"></span><strong>{n}</strong><span>{d}</span></div>
				{/each}
			</div>
			<p><strong>Make them yours:</strong> <a href="/account#labels">Account → Highlight labels</a> (or the <strong>✎</strong> at the end of the highlight buttons). Rename any label, pick from 12 colors, drag them into your order (the first nine get number keys), add your own up to nine, or delete one. When you delete a label that's in use, it asks whether to move those highlights to another label or remove them.</p>
			<p>Choose the same label again to remove it. Your highlights and labels are <strong>only yours</strong>. Nobody else sees them.</p>
			<h3>Highlight just a few words</h3>
			<p>{phone ? 'Press and hold on a word, then drag the handles' : 'Click and drag across the words'} you want, even across verses. A bar of your label colors appears at the bottom; tap one. Only those words are marked (a drag that stops mid-word takes the whole word). To remove word highlights, {phone ? 'tap' : 'click'} the verse and choose <strong>Clear word highlights</strong>, or highlight the whole verse instead.</p>
			<h3>Your highlights, all in one place</h3>
			<p>The <a href="/highlights">Highlights</a> page{#if !phone} (<kbd>g</kbd> then <kbd>m</kbd>){/if} lists every verse you've marked, in scripture order or newest first. Tap a label to see only those, like every <em>Promise</em> or every <em>Question</em> you've written down to ask about. Narrow it to one book, search the words, change a label, or <strong>copy list</strong> to paste into a lesson or a text.</p>
			<h3>Several verses at once</h3>
			{#if phone}
				<p>Tap the first verse, tap <strong>Select more</strong>, then tap the last verse. Highlight, note, link or copy then applies to all of them.</p>
			{:else}
				<p>Click the first verse, then <kbd>shift</kbd>-click the last one (or press <kbd>shift</kbd> + <kbd>j</kbd> / <kbd>k</kbd>). There's also a <strong>Select more</strong> button. Highlight, note, link or copy then applies to the whole selection.</p>
			{/if}
			<p>The same row has <strong>Note</strong>, <strong>Link</strong> and <strong>Copy</strong> (copies the verses with their reference, ready to paste into a text).</p>
			<h3>Easier reading</h3>
			<p>Tap <strong>Aa</strong> at the top of any chapter to make the text bigger or smaller, space the lines out, or make the column wider. It's saved to your account, so it's the same on every device. Also under <a href="/account#reading">Account → Reading</a>.</p>
		</section>

		<!-- ───────────────────────── notes -->
		<section id="notes">
			<h2><span class="num mono">04</span>Notes</h2>
			<ul class="steps">
				<li>Select a verse and choose <strong>Note</strong>{#if !phone} (or press <kbd>n</kbd>){/if}. A panel opens {phone ? 'from the bottom' : 'on the right'} with the verse's notes and a writing box.{#if !phone} Drag the panel's left edge to make it wider or narrower, and close it with <strong>×</strong> or <kbd>esc</kbd>.{/if}</li>
				<li>Verses that already have notes or links show a small <strong>note</strong> / <strong>link</strong> tag. {phone ? 'Tap' : 'Click'} the tag to open them.</li>
				<li>Write your thought. The small toolbar does <strong>bold</strong>, <em>italic</em>, headings, lists and quotes.</li>
				<li>Type <kbd>@</kbd> and start a reference, like <code>@moroni 10:4</code>, then pick it from the list. It becomes a link that opens that verse, and the note shows up on <em>both</em> verses.</li>
				<li>Type <kbd>#</kbd> to add a tag like <code>#faith</code> or <code>#prayer</code>. Later you can see every note with that tag on the Notes page.</li>
				<li>Choose <strong>who can see it</strong> (next section), then <strong>Save note</strong>{#if !phone} (or {@render keys(['⌘', '↵'])}){/if}.</li>
			</ul>
			<h3>Who can see a note</h3>
			<p>Under the writing box is <span class="mono">visible to</span>. Tap as many as you like. A line underneath says exactly who will see it.</p>
			<table class="tbl">
				<tbody>
					<tr><td><span class="chip">🔒 Only me</span></td><td>Private. Just you. Tapping it clears everything else.</td></tr>
					<tr><td><span class="chip on">🏠 {session.me?.household ?? 'Your household'}</span></td><td>Everyone in your household.</td></tr>
					<tr><td><span class="chip">🌐 Everyone</span></td><td>Everyone with an account on our Iron Rod, in every household (new people included automatically).</td></tr>
					<tr><td><span class="chip">Group names</span></td><td>Only the people in that group, like "Siblings". Make groups on the <a href="/family">Family</a> page.</td></tr>
				</tbody>
			</table>
			<p>Mix them: for example <strong>household + Siblings</strong> reaches both. Change it later with the note's <strong>edit</strong> button. Only you can edit or delete your own notes.</p>
			<p><strong>Your default:</strong> new notes start with your household. To change that, for example to always share with everyone, go to <a href="/account">Account</a> → <strong>Default sharing</strong>.</p>
			<p>Notes don't have to be on a verse. On the <a href="/notes">Notes</a> page you can write a free-standing note, search all notes, filter by tag, and switch between <strong>Everyone</strong>, <strong>Mine</strong> and <strong>Family</strong>.</p>
		</section>

		<!-- ───────────────────────── links -->
		<section id="links">
			<h2><span class="num mono">05</span>Linking verses</h2>
			<p>Notice two verses that teach the same thing? Connect them.</p>
			<ul class="steps">
				<li>Select a verse, choose <strong>Link</strong>{#if !phone} (or press <kbd>l</kbd>){/if}.</li>
				<li>Type the other reference, like <code>ether 12:6</code>, and pick how they relate (<em>related</em>, <em>same principle</em>, <em>expands on</em>, <em>contrast</em>, <em>fulfillment</em> or <em>example</em>).</li>
				<li>Save. Now each verse shows the other under its <strong>Links</strong> tab, so you can hop back and forth.</li>
			</ul>
			<p>Links are shared with your household. The <a href="/graph">Graph</a> page shows everything you've connected as a web you can explore.</p>
		</section>

		<!-- ───────────────────────── talks -->
		<section id="talks">
			<h2><span class="num mono">06</span>Talks &amp; split view</h2>
			<p>The <a href="/library">Library</a> has General Conference talks, Come Follow Me lessons, study helps (Guide to the Scriptures, Bible Dictionary, Topical Guide), hymns, Church books like <cite>Preach My Gospel</cite>, and BYU speeches. You can highlight and note their paragraphs just like verses.</p>
			<p>The box at the top finds anything by title or speaker ("bednar", "faith", or a hymn number). Below it: this week's lesson with your progress, what you read last, and a shelf for each kind. Tap a shelf chip to see just that kind. A lesson manual opens at the current week, hymns show their numbers, and study helps have an A–Z bar.</p>
			<p><strong>Read this week.</strong> When a talk or BYU speech comes up that you want to get to but not right now, tap <span class="mono">+ read this week</span> at the top of it (chapters have it too), or paste its link on the <a href="/reading">reading list</a> page; a link to something not in Iron Rod yet gets brought in for you. Check things off as you read them. Each week starts clean: whatever you didn't get to moves to <em>Later</em>, and you can pull it back any time. Only you see your list.</p>
			<h3>Reading references without losing your place</h3>
			<ul>
				<li><strong>Tap a blue reference</strong> in a talk, lesson, hymn or study help (or a footnote chip under a paragraph). The verses slide up over the page; highlight or note them right there, then close it and you're exactly where you were. <strong>Open chapter</strong> goes there for real.</li>
				<li><strong>← back chip:</strong> after following links (lesson → talk → chapter), a chip at the top takes you back to the exact spot you left, one step at a time.</li>
				<li><strong>This week's study:</strong> a Come Follow Me lesson lists its chapters and talks with checkmarks. <strong>Start</strong> puts a bar at the bottom: <strong>Next ›</strong> checks off what you just read and opens the next one. Tap the middle of the bar to see the whole list.</li>
				<li><strong>Cited in:</strong> select a verse and its panel lists the study helps, talks and hymns that point to it.</li>
			</ul>
			<h3>Split view</h3>
			<p>Open scripture on one side and a talk on the other. Great when a talk quotes a verse.</p>
			<ul class="steps">
				<li>While reading a talk, choose <strong>Split view</strong>{#if !phone} (or press <kbd>s</kbd>){/if}.</li>
				<li>Select a verse{#if !phone} (shift-click to select several){/if} on one side and a paragraph on the other.</li>
				<li>Press <strong>Link</strong>{#if !phone} (or Enter){/if} to connect them.</li>
			</ul>
			{#if phone}<p class="dim">Split view works best on a tablet or computer, where there's room for two columns.</p>{/if}
		</section>

		<!-- ───────────────────────── plans -->
		<section id="plans">
			<h2><span class="num mono">07</span>Reading plans</h2>
			<p>On <a href="/plans">Plans</a>, start one of two kinds:</p>
			<ul class="steps">
				<li><strong>Read by a date:</strong> e.g. "Book of Mormon by Easter". Iron Rod works out how many chapters a day and adjusts if you fall behind or get ahead.</li>
				<li><strong>Follow Come Follow Me:</strong> each week's reading, matching the Church's schedule.</li>
			</ul>
			<p>The <strong>Today</strong> list shows what to read. Tap an item to open it, and mark chapters read as you finish. You'll see your <strong>streak</strong> (days in a row), a weekly goal, and a six-month calendar of your reading.</p>
			<p>Finishing a book, a plan, or hitting a 7, 30, 100 or 365-day streak shows up in the family feed so everyone can cheer you on.</p>
		</section>

		<!-- ───────────────────────── family -->
		<section id="family">
			<h2><span class="num mono">08</span>Family &amp; sharing</h2>
			<h3>The family feed</h3>
			<p>
				The <a href="/feed">Family feed</a> is where you see what everyone's been studying: shared notes, verse links and
				milestones, newest first.
			</p>
			<ul class="steps">
				<li><strong>React</strong> with ❤️ 🙏 💡 👍 under any note. Tap again to undo.</li>
				<li>Tap <strong>comment</strong> to start a conversation under a note. You can delete your own comments, and people can remove comments on their notes.</li>
			</ul>
			<h3>Households and groups</h3>
			<p>
				A <strong>household</strong> is a family unit, like your home, or Grandma &amp; Grandpa's. Notes shared with
				your household go to everyone in yours, <em>not</em> to other households. To reach everybody, pick
				<strong>🌐 Everyone</strong>. A <strong>group</strong> is any set of people you choose, from any household,
				for example all the siblings or a Sunday School class. Make one on the <a href="/family">Family</a> page with
				<strong>+ New group</strong>, then tap it when you share a note.
			</p>
			<div class="note"><strong>Always private:</strong> your highlights, reading plans and journal are never shared with anyone.</div>
		</section>

		<!-- ───────────────────────── journal -->
		<section id="journal">
			<h2><span class="num mono">09</span>Your journal</h2>
			<p>
				The <a href="/journal">Journal</a> is a private diary with one entry per day. It's for impressions, prayers, what
				you learned. It's <strong>encrypted</strong>: scrambled so it's unreadable to anyone but you, including whoever runs
				the server.
			</p>
			<ul class="steps">
				<li>Open Journal and choose <strong>Turn on journal</strong>. Type your password to confirm.</li>
				<li>You'll be shown a <strong>recovery key</strong>, a code like <code>ABCDE-FGHIJ-…</code>. <strong>Save it now</strong> (see the warning below).</li>
				<li>Write today's entry and press <strong>Save</strong>{#if !phone} ({@render keys(['⌘', '↵'])}){/if}. Use the calendar to go back to other days. Days with an entry have a dot.</li>
				<li>The search box above the list searches your entries.</li>
				<li><strong>Lock journal</strong> closes it until you type your password again. It also locks when you sign out.</li>
			</ul>
			<div class="warn">
				<strong>Keep your recovery key safe.</strong> Put it in a password manager, or write it down somewhere you keep
				important papers. If your password ever gets reset, the recovery key is the <em>only</em> way back into your
				journal. Nobody, not even the admin, can open it without one of the two. Lost it? Make a new one any time under
				<a href="/account">Account</a>.
			</div>
		</section>

		<!-- ───────────────────────── search -->
		<section id="search">
			<h2><span class="num mono">10</span>Finding anything</h2>
			<p>
				The search box {phone ? '(the Search tab, or the magnifying glass at the top)' : 'at the top (or press ⌘K / Ctrl K, or /)'} looks through scripture, talks, your notes and tags all at once. It also runs commands.
			</p>
			<table class="tbl">
				<tbody>
					<tr><td><code>alma 32:21</code></td><td>jump straight to a verse. Abbreviations work: <code>1 ne 3:7</code>, <code>dc 4</code>, <code>heb 11</code></td></tr>
					<tr><td><code>faith hope charity</code></td><td>verses, talks and notes containing those words</td></tr>
					<tr><td><code>#prayer</code></td><td>notes with that tag</td></tr>
					<tr><td><code>&gt; journal</code></td><td>commands only, like "My journal", "Start a reading plan", "Sign out"</td></tr>
				</tbody>
			</table>
			<button class="try mono as-btn" onclick={() => openPalette()}>Open the search box now →</button>
		</section>

		<!-- ───────────────────────── keys -->
		<section id="keys">
			<h2><span class="num mono">11</span>Keyboard shortcuts</h2>
			{#if phone}
				<div class="note">
					<strong>On a phone you can skip this section.</strong> Shortcuts are for computers with a keyboard. Everything
					they do also has a button you can tap. (They do work on a tablet with a keyboard attached.)
				</div>
			{/if}
			<h3>What's a shortcut?</h3>
			<p>
				A shortcut is a key you press instead of clicking around. They're completely optional, just faster once you
				know a few. Some rules:
			</p>
			<ul class="steps">
				<li><strong>They don't work while you're typing</strong> in a box (a note, search, a form). Otherwise pressing <kbd>n</kbd> would do something while you're writing the word "and". Click outside the box or press <kbd>esc</kbd> first.</li>
				<li><strong>{@render keys(['⌘', 'K'])}</strong> means hold <kbd>⌘</kbd> (Command, on a Mac) and tap <kbd>K</kbd>. On Windows use <kbd>Ctrl</kbd> instead of ⌘.</li>
				<li><strong><kbd>g</kbd> then <kbd>f</kbd></strong> means press <kbd>g</kbd>, let go, then press <kbd>f</kbd> within a second. Think "<strong>g</strong>o to <strong>f</strong>eed". All the "go to" shortcuts start with g.</li>
				<li><strong>Many need a selected verse.</strong> Click a verse (or press <kbd>j</kbd>) first, then <kbd>1</kbd> highlights it, <kbd>n</kbd> starts a note.</li>
				<li><strong>Forgot one?</strong> Press <kbd>?</kbd> anywhere to see the list. Or open search: every command shows its shortcut next to it.</li>
			</ul>

			<h3>Start with these five</h3>
			<div class="five">
				{#each firstFive as [k, what]}
					<div class="five-row"><span class="five-k">{@render keys(k)}</span><span>{what}</span></div>
				{/each}
			</div>
			<p class="dim">A good first try: open a chapter, press <kbd>j</kbd> a few times to walk down the verses, press <kbd>2</kbd> on one that's about the Savior, then <kbd>n</kbd> to write why.</p>

			<h3>Every shortcut</h3>
			<div class="allkeys">
				{#each allKeys as g}
					<div class="kgroup">
						<div class="kg-title mono">{g.title}</div>
						<table>
							<tbody>
								{#each g.rows as [k, what]}
									<tr><td class="kc">{#each k.split(' ') as part}{#if ['then', 'or', 'at', 'the', 'start', 'same', 'number', 'again', '+'].includes(part)}<span class="word">{part}</span>{:else}<kbd>{part}</kbd>{/if}{/each}</td><td>{what}</td></tr>
								{/each}
							</tbody>
						</table>
					</div>
				{/each}
			</div>
		</section>

		<!-- ───────────────────────── help -->
		<section id="help">
			<h2><span class="num mono">12</span>Questions &amp; fixes</h2>
			<dl class="faq">
				<dt>I forgot my password.</dt>
				<dd>Ask the family admin to reset it. They'll give you a temporary password; change it under <a href="/account">Account</a>. Then open your journal with your new password <em>and</em> your recovery key (just once).</dd>
				<dt>I lost my phone (two-step sign-in).</dt>
				<dd>Sign in with your password and choose <strong>Lost your phone? Use a recovery code</strong>. No codes either? Ask the family admin to turn two-step off for you, then turn it back on with your new phone.</dd>
				<dt>A device I don't recognize is signed in.</dt>
				<dd>Account → <strong>Your devices</strong> → sign it out, then change your password (and turn on two-step sign-in if it's off).</dd>
				<dt>Can the admin read my journal or private notes?</dt>
				<dd>Not your journal. It's encrypted with your password. "Only me" notes aren't shown to anyone else in the app. (Whoever runs the server can technically see the database that private notes are stored in, the same as any website you use; the journal is the part that's locked even from them.)</dd>
				<dt>The page won't load / says offline.</dt>
				<dd>Check your internet, and if you use Tailscale, make sure it's connected. Chapters and talks you've already opened still work offline. Saving notes needs a connection.</dd>
				<dt>Someone's note I expected to see isn't there.</dt>
				<dd>They may have shared it with only their household or a group you're not in. Notes only show to the people they're shared with.</dd>
				<dt>I'm using a shared computer.</dt>
				<dd>Sign out when you're done (your initials → <strong>Sign out</strong>). That also clears the saved offline copy of your data from that computer.</dd>
				<dt>How do I change my name?</dt>
				<dd>Your initials → <a href="/account">Account</a>. That's also where you change your password or make a new recovery key.</dd>
				<dt>Can I keep a copy of everything I've written?</dt>
				<dd>Yes. <a href="/account#data">Account → Your data</a> → <strong>Download my notes</strong> gives you a zip of plain-text files (notes, highlights, and your journal if it's unlocked) that open in any notes app or word processor. The server also backs everything up every night.</dd>
			</dl>
		</section>

		<!-- ───────────────────────── admin -->
		{#if isAdmin()}
			<section id="admin">
				<h2><span class="num mono">13</span>For admins</h2>
				<p class="dim">Only admins see this section.</p>
				<ul class="steps">
					<li><strong>Invite someone:</strong> <a href="/family">Family</a> → Invite someone → pick or create their household → <strong>Make link</strong> → copy and text it. Links last 7 days and are shown once.</li>
					<li><strong>Reset a password:</strong> Family → <strong>manage</strong> next to the person → Reset password. Give them the temporary password privately, and remind them they'll need their recovery key for the journal.</li>
					<li><strong>Move someone</strong> to another household, make them an admin, or deactivate them from the same <strong>manage</strong> menu.</li>
					<li><strong>Lost phone (two-step):</strong> Family → <strong>manage</strong> → Turn off 2-step. People with two-step on show a <span class="mono">2-step</span> tag.</li>
					<li><strong>Security log:</strong> your initials → <strong>Security log</strong> shows every sign-in, failed attempt, and account change, with where it came from (🌐 internet, 🔒 tailnet, 🏠 home). A few failures from family is normal typing. Lots from one unknown address is someone guessing.</li>
					<li><strong>Backups:</strong> your initials → <strong>Backups</strong>. Iron Rod copies the whole database every night and keeps two weeks. <strong>Back up now</strong> before anything risky. Those copies live on the server's own disk, so pull them to another machine too (<span class="mono">docs/BACKUPS.md</span> has the script and the restore steps).</li>
					<li><strong>Import talks, books and study helps:</strong> <a href="/content">Add content</a> (account menu, or More on a phone). For any book, paste its Gospel Library link. Only admins can import; everyone can read what's there.</li>
					<li><strong>Sending invites to people outside the house:</strong> they need a way to reach the server (Tailscale for now). Make the link from the same address they'll use.</li>
				</ul>
			</section>
		{/if}

		<footer class="end mono">// that's everything. press <kbd>?</kbd> any time for shortcuts, or come back to this guide from your initials → Guide</footer>
	</article>
</div>

<style>
	.guide { display: flex; gap: 40px; max-width: 1080px; margin: 0 auto; padding: 32px 28px 100px; }
	.toc { position: sticky; top: 24px; align-self: flex-start; width: 180px; flex: 0 0 180px; display: flex; flex-direction: column; gap: 2px; }
	.toc-title { font-size: 11px; color: var(--text-faint); letter-spacing: 0.08em; margin-bottom: 8px; }
	.toc a { font-size: 13px; color: var(--text-muted); text-decoration: none; padding: 5px 10px; border-left: 2px solid var(--border); }
	.toc a:hover { color: var(--text); }
	.toc a.on { color: var(--accent); border-left-color: var(--accent); }
	.body { flex: 1; min-width: 0; max-width: 720px; }
	.hero { margin-bottom: 36px; }
	.hi { color: var(--accent); font-size: 13px; margin: 0 0 6px; }
	.welcome { border: 1px solid var(--accent-line); background: var(--accent-dim); border-radius: 10px; padding: 16px 18px; margin-bottom: 26px; }
	.welcome p { margin: 0 0 12px; color: var(--text-soft); }
	.welcome-go { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; }
	.go { display: inline-flex; align-items: center; height: 38px; padding: 0 16px; border-radius: var(--radius); background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 14px; text-decoration: none; }
	.skip { font-size: 12px; color: var(--text-muted); text-decoration: none; }
	.skip:hover { color: var(--text); }
	h1 { font-size: 32px; margin: 0 0 12px; letter-spacing: -0.01em; }
	.lede { font-size: 16px; line-height: 1.6; color: var(--text-muted); margin: 0 0 20px; }
	.device { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
	.device span { font-size: 11px; color: var(--text-faint); margin-right: 4px; }
	.device button {
		height: 34px;
		padding: 0 14px;
		border: 1px solid var(--border-strong);
		border-radius: 17px;
		background: transparent;
		color: var(--text-muted);
		font-size: 13px;
		cursor: pointer;
	}
	.device button.on { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	section { padding: 28px 0; border-top: 1px solid var(--border); scroll-margin-top: 16px; }
	h2 { display: flex; align-items: baseline; gap: 12px; font-size: 22px; margin: 0 0 14px; }
	.num { font-size: 12px; color: var(--accent); font-weight: 500; }
	h3 { font-size: 15px; margin: 22px 0 8px; color: var(--text); }
	p, li, dd { font-size: 15px; line-height: 1.65; color: var(--text-soft); }
	p { margin: 0 0 12px; }
	.dim { color: var(--text-faint); font-size: 14px; }
	a { color: var(--accent); }
	code { font-family: var(--font-mono); font-size: 13px; background: var(--surface); border: 1px solid var(--border); border-radius: 4px; padding: 1px 6px; color: var(--hl-doctrine); }
	kbd {
		display: inline-block;
		min-width: 22px;
		padding: 1px 6px;
		margin: 0 1px;
		border: 1px solid var(--border-strong);
		border-bottom-width: 2px;
		border-radius: 5px;
		background: var(--surface);
		font: 600 12px var(--font-mono);
		color: var(--text);
		text-align: center;
		line-height: 1.6;
	}
	.plus { color: var(--text-faint); font-size: 11px; margin: 0 2px; }
	.steps { margin: 0 0 14px; padding-left: 20px; display: flex; flex-direction: column; gap: 8px; }
	.steps li::marker { color: var(--accent); }
	.note, .warn { border-radius: 8px; padding: 12px 16px; font-size: 14px; line-height: 1.6; margin: 14px 0; }
	.note { background: var(--surface); border: 1px solid var(--border-strong); color: var(--text-muted); }
	.warn { background: #2a1d0b; border: 1px solid #5a3a1a; color: #f3d6a8; }
	.warn strong { color: var(--hl-promise); }
	.swatches { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 8px; margin: 6px 0 16px; }
	.swatches div { display: flex; align-items: center; gap: 10px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; font-size: 14px; flex-wrap: wrap; }
	.swatches span:last-child { color: var(--text-faint); font-size: 13px; }
	.sw { width: 14px; height: 14px; border-radius: 3px; flex: 0 0 14px; }
	.tbl { width: 100%; border-collapse: collapse; margin: 4px 0 14px; }
	.tbl td { padding: 10px 8px; border-bottom: 1px solid var(--border); font-size: 14px; color: var(--text-soft); vertical-align: top; line-height: 1.5; }
	.tbl td:first-child { white-space: nowrap; width: 1%; padding-right: 18px; }
	.chip { font: 12px var(--font-mono); border: 1px solid var(--border-strong); border-radius: 12px; padding: 2px 10px; color: var(--text-muted); }
	.chip.on { background: var(--accent-dim); border-color: var(--accent-line); color: var(--accent); }
	.try { display: inline-block; margin-top: 4px; font-size: 13px; text-decoration: none; color: var(--accent); }
	.try:hover { text-decoration: underline; }
	.as-btn { border: 0; background: none; padding: 0; cursor: pointer; }
	.five { display: flex; flex-direction: column; gap: 6px; margin: 4px 0 12px; }
	.five-row { display: flex; align-items: center; gap: 14px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; font-size: 14px; color: var(--text-soft); }
	.five-k { flex: 0 0 74px; }
	.allkeys { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
	.kgroup { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }
	.kg-title { font-size: 11px; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); margin-bottom: 8px; }
	.kgroup table { width: 100%; border-collapse: collapse; }
	.kgroup td { padding: 5px 0; font-size: 13px; color: var(--text-muted); vertical-align: middle; }
	.kc { white-space: nowrap; padding-right: 14px !important; width: 1%; }
	.word { font-size: 11px; color: var(--text-faint); margin: 0 4px; font-family: var(--font-mono); }
	.faq dt { font-weight: 600; font-size: 15px; margin-top: 16px; }
	.faq dd { margin: 4px 0 0; color: var(--text-muted); }
	.end { margin-top: 30px; padding-top: 22px; border-top: 1px solid var(--border); font-size: 12px; color: var(--text-faint); line-height: 1.8; }
	@media (max-width: 900px) {
		.guide { padding: 20px 16px 100px; }
		.toc { display: none; }
		h1 { font-size: 26px; }
		.tbl td:first-child { white-space: normal; }
	}
	.install-btn { all: unset; background: var(--accent); color: var(--accent-ink); font-weight: 700; font-size: 15px; padding: 10px 18px; border-radius: 10px; cursor: pointer; }
	.install-btn:focus-visible { outline: 2px solid var(--text); outline-offset: 2px; }
	.ok-line { color: var(--accent); }
</style>
