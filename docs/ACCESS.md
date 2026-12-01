# Reaching Iron Rod from anywhere (and installing it as an app)

## 1. Private HTTPS over Tailscale (do this first)

Phones only offer **Install / Add to Home Screen** as a real app (full screen,
offline reading) when the page is served over **HTTPS**. Tailscale can give the
server a real certificate on your tailnet with one command.

On the server:

```bash
sudo tailscale serve --bg 8642
```

The first time, it may print a link to turn on **HTTPS certificates** for your
tailnet. Open it, enable HTTPS, then run the command again. It prints the
address, something like:

```
https://minas-tirith.<your-tailnet>.ts.net
```

That's the address to use on every device from now on.

**Already serving another app on that address?** (For example Gridkeep on the
plain `https://minas-tirith…ts.net`.) Running the command above would replace
it. Give Iron Rod its own HTTPS port instead:

```bash
sudo tailscale serve --bg --https=8443 8642
```

Iron Rod is then at `https://minas-tirith.<your-tailnet>.ts.net:8443`, and the
other app keeps the plain address. Each port is a separate origin, so the two
apps install and cache independently. `--bg` keeps it running
across reboots. To check it: `tailscale serve status`. To stop it:
`sudo tailscale serve --https=443 off`.

Nothing is opened to the internet: only devices signed in to your tailnet can
reach it.

## 2. Install it on a phone

- **iPhone (Safari):** open the address → **Share** → **Add to Home Screen**.
- **Android (Chrome):** open the address → **Install app** (or ⋮ → Install).
- **Desktop (Chrome/Edge):** the install icon in the address bar, or press
  ⌘K in Iron Rod and run **Install Iron Rod as an app**.

Once installed it opens full screen from its own icon. Chapters, talks and the
library you've opened stay readable offline; notes and highlights need the
server.

## 3. Family outside your house

Iron Rod now has its own accounts, so the question is only *how family reach
the server*. Options, simplest first:

- **Invite them to your tailnet** (Tailscale → Users → Invite, or share just
  this machine with them). Each person installs the Tailscale app once, then
  opens `https://minas-tirith.<tailnet>.ts.net:8443` and signs in with the
  Iron Rod account their invite link created. Best for now: nothing is exposed
  to the internet.
- **Cloudflare Tunnel + Cloudflare Access** with your own domain, e.g.
  `ironrod.bigelow.family`. No app to install: Cloudflare checks an emailed
  code first, then Iron Rod asks for their username and password. Your home
  IP stays hidden and no router ports are opened. Good when grandparents
  don't want another app.
- **A small VPS** if it ever grows past family.

> Even with accounts, keep a door in front (Tailscale or Cloudflare Access).
> Two locks are better than one, and it keeps bots from ever seeing the
> sign-in page. The sign-in page does throttle guesses (5 misses per 10
> minutes per username and IP).

Invite links contain the server address you were using when you made them, so
make them from the address family will actually use.

## Backups

Everything everyone writes lives in `./data/ironrod.db` next to `docker-compose.yml`.
A simple nightly copy (SQLite-safe, works while the app runs):

```bash
sqlite3 /srv/docker/ironrod/data/ironrod.db ".backup '/srv/backups/ironrod-$(date +%F).db'"
```

Put that in `crontab -e` as `0 3 * * * …` and keep a few weeks of copies.
