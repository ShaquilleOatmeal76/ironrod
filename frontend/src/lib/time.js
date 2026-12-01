// SQLite stores UTC as "YYYY-MM-DD HH:MM:SS".
export const parseTs = (ts) => new Date(ts.replace(' ', 'T') + 'Z');

/** "just now", "5m", "3h", "yesterday", "mar 4" */
export function ago(ts) {
	const d = parseTs(ts);
	const s = (Date.now() - d.getTime()) / 1000;
	if (s < 60) return 'just now';
	if (s < 3600) return `${Math.floor(s / 60)}m ago`;
	if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
	if (s < 172800) return 'yesterday';
	/** @type {Intl.DateTimeFormatOptions} */
	const opts = d.getFullYear() === new Date().getFullYear() ? { month: 'short', day: 'numeric' } : { month: 'short', day: 'numeric', year: 'numeric' };
	return d.toLocaleDateString(undefined, opts).toLowerCase();
}

/** Local calendar day as YYYY-MM-DD. */
export function localDay(d = new Date()) {
	const p = (n) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
