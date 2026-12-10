> **Replaced:** Iron Rod now runs at `https://app.theironrodproject.com` through a
> Cloudflare Tunnel ([DOMAIN.md](DOMAIN.md)). This page stays for reference or as a fallback.

# Sharing Iron Rod outside your home with Tailscale Funnel

Funnel gives Iron Rod a public HTTPS address on the internet, so family members
outside your home can use it **without installing anything**:

```
https://minas-tirith.tail2bdd6f.ts.net:8443
```

Traffic goes visitor → Tailscale's Funnel relay → an encrypted tunnel to your
server. No router ports are opened and your home IP isn't shown. Only the one
port you choose is shared: Gridkeep, Audiobookshelf and everything else stay
private to your tailnet.

Because anyone on the internet can now reach the sign-in page, Iron Rod's own
sign-in is the lock. It has:
- scrypt-hashed passwords (10+ characters)
- **two-step sign-in** (authenticator app codes + recovery codes)
- wrong-guess limits per visitor, per address, and per account
- a "Your devices" list where you can sign out anything you don't recognize
- strict security headers, HTTPS-only cookies, and no public API map
- first-time setup refused from the internet (it can only be claimed from
  home or your tailnet)

## Do these in order

### 1. Update Iron Rod and tell it Tailscale is in front

```bash
cd /srv/docker/ironrod
git pull
echo "IRONROD_TRUST_PROXY=tailscale" > .env
docker compose up -d --build
```

That setting makes Iron Rod read each visitor's real address from the header
Tailscale adds. Without it every Funnel visitor would look like one person
(your server), so one stranger's wrong guesses could lock out everyone.

### 2. Turn on two-step sign-in for your own account first

Open Iron Rod (still on your tailnet), go to **Account → Two-step sign-in**,
scan the QR code with your authenticator app, and **save the recovery codes**.
Do it before the app is public: your admin account is the one that matters most.

### 3. Switch port 8443 from "tailnet only" to "public"

See what's shared now:

```bash
tailscale serve status
```

You should see Gridkeep on the root (`/`) and Iron Rod on `:8443`. Replace the
private Iron Rod entry with a public one:

```bash
sudo tailscale serve --https=8443 off
sudo tailscale funnel --bg --https=8443 http://localhost:8642
```

The first time, Tailscale may print a link to allow Funnel for this machine in
your tailnet's settings. Open it, approve, and run the funnel command again.

Check it:

```bash
tailscale funnel status
```

Only `:8443` should say it's on the internet. Gridkeep on `:443` must stay
tailnet-only. If it shows as public, turn it off with
`sudo tailscale funnel --https=443 off` and re-add it with `tailscale serve`.

### 4. Test from outside

On your phone, **turn Tailscale off and Wi-Fi off** (so you're on cellular), and
open `https://minas-tirith.tail2bdd6f.ts.net:8443`. The first time can take a
few minutes while the public address spreads. You should see the sign-in
page, and signing in should ask for your 6-digit code.

### 5. Invite your dad

**Family → Invite someone** → choose (or create) his household → **Make link**.
Make the link while you're on the public address, so it points there, and text
it to him. He'll pick a username and password, land on the guide, and you can
help him turn on two-step sign-in.

## Turning it off

```bash
sudo tailscale funnel --https=8443 off
sudo tailscale serve --bg --https=8443 http://localhost:8642   # back to tailnet-only
```

## Before you invite people: lock down the server in Tailscale

Follow **[TAILSCALE-POLICY.md](TAILSCALE-POLICY.md)**. It takes about 10 minutes,
and if the server were ever compromised it couldn't reach your other devices.

## Good habits

- Keep backups of `./data/ironrod.db` (see [ACCESS.md](ACCESS.md#backups)).
- Update now and then: `git pull && docker compose up -d --build`.
- Glance at **Account → Your devices** once in a while, and at the
  **Security log** (your initials → Security log) as an admin.
- The same events are written as JSON lines to `data/logs/security.jsonl`
  (and to `docker logs ironrod`), ready for a log collector like Wazuh.
- Ask family admins to turn on two-step sign-in. Admins see a reminder until
  they do, and the Family page shows a `2-step` tag for everyone who has it on.

## Why this, and what's next

Funnel is free and simple. If Iron Rod grows, the next step is a Cloudflare
Tunnel with your own domain: a nicer address, plus Cloudflare Access to check
an emailed code *before* anyone even sees the sign-in page. Iron Rod already
understands Cloudflare (`IRONROD_TRUST_PROXY=cloudflare`), so switching later
is just a setup change.
