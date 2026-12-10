// Settings for the landing page. Safe to be public.
window.IRONROD = {
	// where the request-access form sends to (your Iron Rod)
	api: 'https://app.theironrodproject.com',
	// Cloudflare Turnstile site key (dashboard → Turnstile). Leave empty to skip the check.
	// The matching secret goes on the server as IRONROD_TURNSTILE_SECRET.
	turnstileSiteKey: ''
};
