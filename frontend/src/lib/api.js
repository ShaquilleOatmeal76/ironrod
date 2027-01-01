// Small wrapper around the Iron Rod API.

/**
 * @param {typeof fetch} f
 * @param {string} path
 * @param {{ method?: string, body?: any }} [opts]
 */
async function request(f, path, { method = 'GET', body = undefined } = {}) {
	const headers = { 'x-ironrod': '1' };
	if (body !== undefined) headers['content-type'] = 'application/json';
	const res = await f(`/api${path}`, {
		method,
		headers,
		body: body !== undefined ? JSON.stringify(body) : undefined,
		credentials: 'same-origin'
	});
	if (res.status === 401 && !path.startsWith('/auth/') && typeof window !== 'undefined') {
		// signed out (or the session expired): go sign in, then come back here
		const here = window.location.pathname + window.location.search + window.location.hash;
		if (!window.location.pathname.startsWith('/login')) window.location.href = `/login?next=${encodeURIComponent(here)}`;
	}
	if (!res.ok) {
		let detail = res.statusText;
		try {
			const j = await res.json();
			detail = typeof j.detail === 'string' ? j.detail : detail;
		} catch {
			/* not JSON */
		}
		const err = new Error(detail);
		// @ts-ignore
		err.status = res.status;
		throw err;
	}
	return res.status === 204 ? null : res.json();
}

const get = (f, path) => request(f, path);

/** Today's date on this device, YYYY-MM-DD. */
export function localToday() {
	const d = new Date();
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
const qs = (params) => new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== '')).toString();

export const api = {
	// library
	volumes: (f = fetch) => get(f, '/volumes'),
	chapter: (volume, book, chapter, f = fetch) => get(f, `/read/${volume}/${book}/${chapter}`),
	health: (f = fetch) => get(f, '/health'),

	// accounts
	authStatus: (f = fetch) => get(f, '/auth/status'),
	setup: (body) => request(fetch, '/auth/setup', { method: 'POST', body }),
	login: (username, password) => request(fetch, '/auth/login', { method: 'POST', body: { username, password } }),
	logout: () => request(fetch, '/auth/logout', { method: 'POST', body: {} }),
	me: () => get(fetch, '/me'),
	loginCode: (ticket, code) => request(fetch, '/auth/login/verify', { method: 'POST', body: { ticket, code } }),
	twoFactorStart: (password) => request(fetch, '/me/2fa/setup', { method: 'POST', body: { password } }),
	twoFactorEnable: (code) => request(fetch, '/me/2fa/enable', { method: 'POST', body: { code } }),
	twoFactorDisable: (password, code) => request(fetch, '/me/2fa/disable', { method: 'POST', body: { password, code } }),
	twoFactorNewCodes: (password) => request(fetch, '/me/2fa/recovery-codes', { method: 'POST', body: { password } }),
	sessions: () => get(fetch, '/me/sessions'),
	endSession: (id) => request(fetch, `/me/sessions/${id}`, { method: 'DELETE' }),
	endOtherSessions: () => request(fetch, '/me/sessions/sign-out-others', { method: 'POST', body: {} }),
	adminResetTwoFactor: (id) => request(fetch, `/admin/users/${id}/reset-2fa`, { method: 'POST', body: {} }),
	securityLog: (params = {}) => get(fetch, `/admin/security-log?${qs(params)}`),
	mySecurityLog: () => get(fetch, '/me/security-log'),
	backups: () => get(fetch, '/admin/backups'),
	backupNow: () => request(fetch, '/admin/backups', { method: 'POST', body: {} }),
	/** Downloads need the password again, so it's a POST; we save the reply as a file. */
	async downloadBackup(name, password) {
		const res = await fetch(`/api/admin/backups/${encodeURIComponent(name)}/download`, {
			method: 'POST',
			headers: { 'x-ironrod': '1', 'content-type': 'application/json' },
			body: JSON.stringify({ password }),
			credentials: 'same-origin'
		});
		if (!res.ok) {
			let detail = res.statusText;
			try {
				detail = (await res.json()).detail ?? detail;
			} catch {
				/* not JSON */
			}
			throw new Error(detail);
		}
		const url = URL.createObjectURL(await res.blob());
		const a = Object.assign(document.createElement('a'), { href: url, download: name });
		document.body.append(a);
		a.click();
		a.remove();
		setTimeout(() => URL.revokeObjectURL(url), 30_000);
	},
	highlightLabels: () => get(fetch, '/highlight-labels'),
	myHighlights: (params = {}) => get(fetch, `/highlights?${qs(params)}`),
	addLabel: (name, color) => request(fetch, '/highlight-labels', { method: 'POST', body: { name, color } }),
	editLabel: (id, body) => request(fetch, `/highlight-labels/${id}`, { method: 'PATCH', body }),
	orderLabels: (ids) => request(fetch, '/highlight-labels/order', { method: 'PUT', body: { ids } }),
	deleteLabel: (id, moveTo = null) => request(fetch, `/highlight-labels/${id}${moveTo ? `?move_to=${moveTo}` : ''}`, { method: 'DELETE' }),
	savePrefs: (prefs) => request(fetch, '/me/prefs', { method: 'PATCH', body: prefs }),
	markGuideSeen: () => request(fetch, '/me/guide-seen', { method: 'POST', body: {} }),
	updateProfile: (display_name) => request(fetch, '/me', { method: 'PATCH', body: { display_name } }),
	changePassword: (current, next) => request(fetch, '/me/password', { method: 'POST', body: { current, new: next } }),
	people: () => get(fetch, '/people'),
	createHousehold: (name) => request(fetch, '/households', { method: 'POST', body: { name } }),
	renameHousehold: (id, name) => request(fetch, `/households/${id}`, { method: 'PATCH', body: { name } }),
	deleteHousehold: (id) => request(fetch, `/households/${id}`, { method: 'DELETE' }),
	accessRequests: (status = 'pending') => get(fetch, `/access-requests?${qs({ status })}`),
	accessCount: () => get(fetch, '/access-requests/count'),
	approveAccess: (id, household_id) => request(fetch, `/access-requests/${id}/approve`, { method: 'POST', body: { household_id } }),
	declineAccess: (id) => request(fetch, `/access-requests/${id}/decline`, { method: 'POST' }),
	forgetAccess: (id) => request(fetch, `/access-requests/${id}`, { method: 'DELETE' }),
	invites: () => get(fetch, '/invites'),
	createInvite: (household_id, max_uses = 5, note = null) => request(fetch, '/invites', { method: 'POST', body: { household_id, max_uses, note } }),
	revokeInvite: (id) => request(fetch, `/invites/${id}`, { method: 'DELETE' }),
	inviteInfo: (token) => get(fetch, `/join/${token}`),
	join: (token, body) => request(fetch, `/join/${token}`, { method: 'POST', body }),
	adminUpdateUser: (id, body) => request(fetch, `/admin/users/${id}`, { method: 'PATCH', body }),
	adminResetPassword: (id) => request(fetch, `/admin/users/${id}/reset-password`, { method: 'POST', body: {} }),
	groups: () => get(fetch, '/groups'),
	createGroup: (name, member_ids) => request(fetch, '/groups', { method: 'POST', body: { name, member_ids } }),
	updateGroup: (id, name, member_ids) => request(fetch, `/groups/${id}`, { method: 'PUT', body: { name, member_ids } }),
	deleteGroup: (id) => request(fetch, `/groups/${id}`, { method: 'DELETE' }),

	// sharing & feed
	setNoteSharing: (id, share) => request(fetch, `/notes/${id}`, { method: 'PATCH', body: { share } }),
	setDefaultShare: (default_share) => request(fetch, '/me', { method: 'PATCH', body: { default_share } }),
	feed: (before = null) => get(fetch, `/feed?${qs({ before })}`),
	comments: (noteId) => get(fetch, `/notes/${noteId}/comments`),
	addComment: (noteId, body) => request(fetch, `/notes/${noteId}/comments`, { method: 'POST', body: { body } }),
	deleteComment: (id) => request(fetch, `/comments/${id}`, { method: 'DELETE' }),
	react: (noteId, emoji) => request(fetch, `/notes/${noteId}/reactions`, { method: 'POST', body: { emoji } }),

	// journal
	journalSetup: (password) => request(fetch, '/journal/setup', { method: 'POST', body: { password } }),
	journalUnlock: (password, recovery_key = null) => request(fetch, '/journal/unlock', { method: 'POST', body: { password, recovery_key } }),
	journalLock: () => request(fetch, '/journal/lock', { method: 'POST', body: {} }),
	journalRecovery: (password) => request(fetch, '/journal/recovery-key', { method: 'POST', body: { password } }),
	journalDays: (month = null) => get(fetch, `/journal/days?${qs({ month })}`),
	journalEntry: (day) => get(fetch, `/journal/${day}`),
	journalSave: (day, html) => request(fetch, `/journal/${day}`, { method: 'PUT', body: { html } }),
	journalSearch: (q) => get(fetch, `/journal/search?${qs({ q })}`),

	// search (command palette + search page)
	search: (q, params = {}) => get(fetch, `/search?${qs({ q, ...params })}`),

	// references
	resolveRef: (q) => get(fetch, `/refs/resolve?${qs({ q })}`),
	suggestRefs: (q) => get(fetch, `/refs/suggest?${qs({ q })}`),

	// markup
	annotations: (volume, book, chapter, f = fetch) => get(f, `/annotations/${volume}/${book}/${chapter}`),
	verse: (id, end = null) => get(fetch, `/verses/${id}${end && end !== id ? `?end=${end}` : ''}`),
	setHighlight: (start, end, label_id) =>
		request(fetch, '/highlights', { method: 'PUT', body: { start_verse_id: start, end_verse_id: end, label_id } }),
	/** Highlight some words: character positions in the first and last verse (end not included). */
	highlightWords: (start, startOffset, end, endOffset, label_id) =>
		request(fetch, '/highlights', {
			method: 'PUT',
			body: { start_verse_id: start, end_verse_id: end, start_offset: startOffset, end_offset: endOffset, label_id }
		}),
	clearWords: (start, end) => request(fetch, `/highlights/words?start=${start}&end=${end}`, { method: 'DELETE' }),

	notes: (params = {}) => get(fetch, `/notes?${qs(params)}`),
	createNote: (body_html, start = null, end = null, sharing = {}) =>
		request(fetch, '/notes', { method: 'POST', body: { body_html, start_verse_id: start, end_verse_id: end, ...sharing } }),
	updateNote: (id, body_html, sharing = {}) => request(fetch, `/notes/${id}`, { method: 'PATCH', body: { body_html, ...sharing } }),
	deleteNote: (id) => request(fetch, `/notes/${id}`, { method: 'DELETE' }),
	tags: (q = '') => get(fetch, `/tags?${qs({ q })}`),

	linkLabels: () => get(fetch, '/links/labels'),
	createLink: (start, end, to, label) =>
		request(fetch, '/links', {
			method: 'POST',
			body: { from_start_verse_id: start, from_end_verse_id: end, to, label }
		}),
	deleteLink: (id) => request(fetch, `/links/${id}`, { method: 'DELETE' }),

	// talks, speeches, lessons
	library: (f = fetch) => get(f, '/library'),
	collection: (id, f = fetch) => get(f, `/collections/${id}`),
	doc: (id, f = fetch) => get(f, `/docs/${id}`),
	deleteDoc: (id) => request(fetch, `/docs/${id}`, { method: 'DELETE' }),
	para: (id) => get(fetch, `/paras/${id}`),
	setParaHighlight: (para_id, label_id) => request(fetch, '/para-highlights', { method: 'PUT', body: { para_id, label_id } }),
	createParaNote: (body_html, para_id, sharing = {}) => request(fetch, '/notes', { method: 'POST', body: { body_html, para_id, ...sharing } }),
	createParaLink: (para_id, { to = null, start = null, end = null, label = 'related' }) =>
		request(fetch, '/para-links', { method: 'POST', body: { para_id, to, start_verse_id: start, end_verse_id: end, label } }),
	deleteParaLink: (id) => request(fetch, `/para-links/${id}`, { method: 'DELETE' }),
	cfmWeek: (on) => get(fetch, `/cfm/week?${qs({ on })}`),
	startImport: (body) => request(fetch, '/import', { method: 'POST', body }),
	importJobs: () => get(fetch, '/import/jobs'),
	libraryStatus: () => get(fetch, '/library/status'),
	libraryFind: (q) => get(fetch, `/library/find?${qs({ q })}`),
	passage: (start, end = null) => get(fetch, `/passage?start=${start}${end && end !== start ? `&end=${end}` : ''}`),
	// Read this week (the app sends the person's own date, so weeks follow their time zone)
	readingList: () => get(fetch, `/reading-list?${qs({ today: localToday() })}`),
	readingForDoc: (docId) => get(fetch, `/reading-list/doc/${docId}?${qs({ today: localToday() })}`),
	addReading: (item) => request(fetch, '/reading-list', { method: 'POST', body: { ...item, today: localToday() } }),
	updateReading: (id, patch) => request(fetch, `/reading-list/${id}`, { method: 'PATCH', body: { ...patch, today: localToday() } }),
	removeReading: (id) => request(fetch, `/reading-list/${id}`, { method: 'DELETE' }),
	lessonPlan: (docId) => get(fetch, `/lessons/${docId}`),
	lessonDone: (docId, item, done = true) => request(fetch, `/lessons/${docId}/done`, { method: 'PUT', body: { item, done } }),

	// plans & tracking
	markRead: (volume, book, chapter, read = true) =>
		request(fetch, '/read-log', { method: 'POST', body: { volume, book, chapter, read, today: today() } }),
	chapterStatus: (volume, book, chapter, f = fetch) => get(f, `/read-log/${volume}/${book}/${chapter}?today=${today()}`),
	plans: () => get(fetch, `/plans?today=${today()}`),
	previewPlan: (body) => request(fetch, '/plans/preview', { method: 'POST', body }),
	createPlan: (body) => request(fetch, '/plans', { method: 'POST', body }),
	archivePlan: (id) => request(fetch, `/plans/${id}`, { method: 'DELETE' }),
	stats: () => get(fetch, `/stats?today=${today()}`),
	setGoal: (kind, target) => request(fetch, '/goals', { method: 'PUT', body: { kind, target } }),

	// graph
	graph: (params = {}) => get(fetch, `/graph?${qs(params)}`)
};

/** Today's date in the reader's own time zone, as YYYY-MM-DD. */
export function today(d = new Date()) {
	const pad = (n) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** URL for a talk paragraph. */
export function paraHref(p) {
	return `/doc/${p.doc_id}#p${p.position}`;
}

/** Build the app URL for a chapter (and optional verse). */
export function chapterHref(volume, book, chapter, verse = null) {
	return `/read/${volume}/${book}/${chapter}${verse ? `#v${verse}` : ''}`;
}

/** URL for a described range ({volume, book, chapter, verse}). */
export function refHref(r) {
	return chapterHref(r.volume, r.book, r.chapter, r.verse);
}
