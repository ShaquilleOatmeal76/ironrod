// Plain-English names for security log events.
const NAMES = {
	login: 'Sign-in',
	login_code: 'Two-step code',
	logout: 'Signed out',
	setup: 'First-time setup',
	password_change: 'Password changed',
	confirm_password: 'Password re-check',
	'2fa_enable': 'Two-step turned on',
	'2fa_disable': 'Two-step turned off',
	'2fa_new_recovery_codes': 'New recovery codes',
	device_signed_out: 'Device signed out',
	journal_unlock: 'Journal unlock',
	journal_recovery_key_used: 'Journal recovery key used',
	account_created: 'Account created (invite)',
	invite_created: 'Invite link made',
	invite_revoked: 'Invite revoked',
	admin_update_user: 'Admin changed account',
	admin_reset_password: 'Admin reset password',
	admin_reset_2fa: 'Admin turned off two-step',
	backup: 'Backup made',
	backup_download: 'Backup downloaded',
	export: 'Notes downloaded',
	household_created: 'Household made',
	household_renamed: 'Household renamed',
	household_deleted: 'Household deleted'
};

export const eventName = (e) => NAMES[e] ?? e.replaceAll('_', ' ');

/** A short phrase for the extra details (never secrets). */
export function eventDetail(ev) {
	const d = ev.detail ?? {};
	const bits = [];
	if (d.reason) bits.push(d.reason);
	if (d.step) bits.push(d.step);
	if (d.method) bits.push(`with ${d.method}`);
	if (d.two_factor === false) bits.push('no two-step');
	if (d.attempt) bits.push(`try ${d.attempt}`);
	if (d.role) bits.push(`role → ${d.role}`);
	if (d.active === false) bits.push('deactivated');
	if (d.active === true) bits.push('reactivated');
	if (d.all_others) bits.push(`${d.count} other device${d.count === 1 ? '' : 's'}`);
	if (d.moved_to) bits.push(`moved ${d.moved_from ?? '?'} → ${d.moved_to}`);
	if (d.name) bits.push(d.name);
	if (d.error) bits.push(d.error);
	if (ev.event === 'export') bits.push(`${d.notes} notes, ${d.highlights} highlights${d.journal ? ', journal' : ''}`);
	if (d.during) bits.push(`for ${d.during.replaceAll('/', ' ')}`);
	return bits.join(' · ');
}

export const VIA = { internet: '🌐 internet', tailnet: '🔒 tailnet', home: '🏠 home' };
