# The landing page (theironrodproject.com)

`site/` is a plain static page: what Iron Rod is, a live demo of the reader,
screenshots, an about section, and a **request access** form. It's hosted by
Cloudflare Pages, not the home server, so it stays up even when the server is
off. The app itself lives at `app.theironrodproject.com`.

```
theironrodproject.com      → Cloudflare Pages (site/)      always up, worldwide
app.theironrodproject.com  → tunnel → home server (Iron Rod)  US only, sign-in required
```

## How a request flows

1. A visitor fills in the form. Their browser sends it straight to
   `app.theironrodproject.com/api/access-requests`. That's the only part of the
   API another website may call (CORS allows only the addresses in
   `IRONROD_SITE_ORIGINS`), and it only saves a few short text fields.
2. Guards: Cloudflare Turnstile ("are you a person", if turned on), a hidden
   field bots fill in, 3 requests per address per hour, at most 100 waiting.
3. You see a dot on your avatar. **Account menu → Access requests** (or More on
   a phone). **Approve** → choose or create their family → you get a one-use
   invite link (7 days) with Copy / Email it / Text it. **Decline** just closes it.
4. Handled requests can be deleted ("Delete details") to remove their contact info.

Nothing is emailed automatically: you send the invite yourself.

## 1. Put the site on Cloudflare Pages

Dashboard → **Workers & Pages → Create → Pages → Connect to Git**:

| Setting | Value |
|---|---|
| Repository | `ShaquilleOatmeal76/ironrod` |
| Production branch | `main` |
| Framework preset | None |
| Build command | (empty) |
| Build output directory | `site` |

Save and deploy. Then the project → **Custom domains → Set up a domain** →
`theironrodproject.com` (and `www.theironrodproject.com` if you like). Cloudflare
adds the DNS records itself. Every push to `main` that changes `site/`
redeploys it.

`site/_headers` gives the page strict security headers (only its own scripts,
Turnstile, and the request API are allowed).

## 2. Turn on Turnstile (recommended)

Dashboard → **Turnstile → Add widget**: name `Iron Rod`, hostname
`theironrodproject.com`, mode **Managed**. You get two keys:

- **Site key** (public): put it in `site/config.js` → `turnstileSiteKey: '0x4AAA…'`, commit, push.
- **Secret key**: on the server, add to `.env`:
  ```
  IRONROD_TURNSTILE_SECRET=0x4AAA...
  ```
  then `docker compose up -d`.

Do both together: with the secret set but no site key, every request is refused.

## Notes

- The app's "US only" firewall rule also applies to the form's requests, so
  someone outside the US can see the page but not send a request.
- Update the screenshots by re-running the capture against a test server; they
  live in `site/img/` as WebP.
- The fonts are self-hosted (`site/fonts/`, SIL Open Font License), so the page
  makes no requests to Google or anyone else.
