# Iron Rod at your own domain (Cloudflare Tunnel)

This serves Iron Rod at `https://app.theironrodproject.com` from the home server.

```
visitor ──HTTPS──▶ Cloudflare ◀──tunnel (dialed OUT from your server)── cloudflared ──▶ ironrod:8000
```

`cloudflared` runs as a second container next to Iron Rod and opens an
outbound connection to Cloudflare. Nothing is opened on your router and your
home IP is never in DNS. Cloudflare handles HTTPS and sits in front as a
firewall; Iron Rod's own sign-in (two-step, wrong-guess limits) is still the lock.

## 1. Create the tunnel (Cloudflare dashboard)

Zero Trust → Networks → Tunnels → **Create a tunnel** → Cloudflared → name it
`ironrod` → Docker. Copy **only the token** (the long `eyJ...` string after
`--token`). Treat it like a password: whoever has it can serve their own site
at your domain. Don't run the shown `docker run` command; compose runs it.

## 2. Start it on the server

```bash
cd /srv/docker/ironrod
git pull
nano .env
```

Make `.env` contain (replace the token):

```
IRONROD_TRUST_PROXY=cloudflare
COMPOSE_PROFILES=cloudflare
TUNNEL_TOKEN=eyJh...your token...
```

`IRONROD_TRUST_PROXY=cloudflare` replaces `tailscale`: Iron Rod reads each
visitor's real address from Cloudflare's `CF-Connecting-IP` header, so the
wrong-guess limits apply per person rather than to everyone at once.

Lock the file so only you can read the token, then start everything:

```bash
chmod 600 .env
docker compose up -d --build
docker compose logs -f cloudflared     # look for "Registered tunnel connection" (x4), Ctrl+C to leave
```

The dashboard flips to **Connected** within a few seconds.

## 3. Point the hostname at Iron Rod

Back in the dashboard, Continue → add a published route / public hostname:

| Field | Value |
|---|---|
| Subdomain | `app` |
| Domain | `theironrodproject.com` |
| Path | (blank) |
| Service | `HTTP` → `ironrod:8000` |

`ironrod:8000` works because both containers share the compose network, where
each service is reachable by its name. 8642 is only the door on the host.

Open `https://app.theironrodproject.com`. Sign in, then check **Security log**:
your sign-in should show your real public address and "internet".

## 4. Afterwards

- **Close the side door:** add `IRONROD_PORT=127.0.0.1:8642` to `.env` and
  `docker compose up -d`. Port 8642 then only answers the server itself
  (Tailscale Serve and the tunnel still work), so nobody on your Wi-Fi can
  skip Cloudflare.
- **Only your country:** Security → WAF → Custom rules → Create:
  `(http.host eq "app.theironrodproject.com" and not ip.src.country in {"US"})` → Block.
  Add a country code when someone travels or serves a mission abroad.
- **Updates:** the tunnel image is pinned; Dependabot opens a PR monthly when a
  new cloudflared is out. After merging: `git pull && docker compose pull && docker compose up -d`.

- **Funnel:** once the domain works, turn Funnel off with `sudo tailscale funnel --https=8443 off`
  (not `funnel reset`: that also clears every tailnet-only Serve address)
  so there's one public door, not two. Tailscale Serve for home use can stay.
- **Recommended Cloudflare settings** (dashboard → your domain):
  - SSL/TLS → Edge Certificates → **Always Use HTTPS** on, minimum TLS 1.2
  - Security → Bots → **Bot Fight Mode** on
  - Security → WAF → rate-limit rule: `/api/auth/*`, 10 requests / 10 s per IP → block
- **Optional extra lock:** Zero Trust → Access → Applications → add
  `app.theironrodproject.com` with a policy "emails in: family list". Visitors
  must enter a one-time code emailed to them before they ever see Iron Rod.

## Undo

Remove the three lines from `.env` (or set `COMPOSE_PROFILES=`), then
`docker compose up -d --remove-orphans`. Delete the tunnel in the dashboard.
