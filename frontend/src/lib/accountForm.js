// Shared checks for the create-account forms (first-run setup and invites).
// The server checks the same rules; doing it here first means mistakes show up
// right next to the field instead of as a silent "nothing happened".

/** Usernames: lowercase letters, numbers, . _ - ; no spaces. Typed text is cleaned as you go. */
export const cleanUsername = (v) => v.toLowerCase().replace(/\s+/g, '').replace(/[^a-z0-9._-]/g, '');

export function accountProblems({ display_name, username, password, confirm }) {
	/** @type {Record<string, string>} */
	const p = {};
	if (!display_name.trim()) p.display_name = 'Type your name (it’s what family sees).';
	if (username.length < 2) p.username = 'Pick a username, at least 2 letters or numbers.';
	else if (!/^[a-z0-9]/.test(username)) p.username = 'Start the username with a letter or number.';
	if (password.length < 10) p.password = `Use at least 10 characters (that’s ${password.length}). A short phrase works well.`;
	if (!p.password && confirm !== password) p.confirm = 'The two passwords don’t match.';
	return p;
}
