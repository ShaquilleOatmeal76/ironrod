# Lock down minas-tirith in Tailscale

**Goal:** your devices can reach the server, but the server can't start a
connection to any of your other devices. If minas-tirith were ever taken over,
it would be a dead end on your tailnet, not a doorway to your laptop and phones.

Tailscale's default policy is "allow all": every device can reach every other
device. You'll replace that with rules that are deny-by-default and one-way.
Allowing *your laptop → server* doesn't allow *server → laptop*; replies to
connections you started still work.

> What this doesn't cover: your **home network** (Wi-Fi/LAN). The server can
> still reach other devices on the LAN directly, outside Tailscale. Closing that
> takes a separate network (VLAN) or firewall rules on the server. That's a good
> next project.

## 1. Save a copy of your current policy

Tailscale admin console → **Access controls** → copy everything in the editor
into a file. (You can also undo later from **Logs → Configuration logs**.)

Note anything you've customized: `ssh` rules, `hosts`, groups. You'll keep
those.

## 2. Replace the policy

Paste this in. Replace `YOUR-LOGIN@example.com` with the email you sign in to
Tailscale with (it appears at the top right of the admin console).

```jsonc
{
  // Who may put the "server" tag on a machine: tailnet admins (you).
  "tagOwners": {
    "tag:server": ["autogroup:admin"],
  },

  "grants": [
    // Each person's own devices can reach each other (your laptop <-> your phone).
    // Tagged machines are NOT included in "self", so the server isn't either.
    { "src": ["autogroup:member"], "dst": ["autogroup:self"], "ip": ["*"] },

    // Everyone in the tailnet can use the services on the server
    // (SSH, Gridkeep, Iron Rod, Audiobookshelf, OPDS...).
    { "src": ["autogroup:member"], "dst": ["tag:server"], "ip": ["*"] },

    // There is deliberately NO rule with "src": ["tag:server"].
    // That's the whole point: the server can't start connections to anything.
  ],

  // Allow Tailscale Funnel (public Iron Rod) on the server.
  "nodeAttrs": [
    { "target": ["tag:server"], "attr": ["funnel"] },
  ],

  // Tailscale SSH (only matters if you use `tailscale ssh` instead of normal ssh).
  // "check" asks you to re-confirm in the browser every so often.
  "ssh": [
    { "action": "check", "src": ["autogroup:member"], "dst": ["autogroup:self"], "users": ["autogroup:nonroot", "root"] },
    { "action": "check", "src": ["autogroup:member"], "dst": ["tag:server"], "users": ["megatron"] },
  ],

  // Tailscale checks these every time the policy is saved. If a future edit
  // ever let the server reach your devices, saving would fail.
  "tests": [
    { "src": "YOUR-LOGIN@example.com", "accept": ["tag:server:22", "tag:server:443", "tag:server:8443"] },
    { "src": "tag:server", "deny": ["YOUR-LOGIN@example.com:22", "YOUR-LOGIN@example.com:443", "YOUR-LOGIN@example.com:3389"] },
  ],
}
```

If your old policy had other things (a `hosts` section, extra `ssh` rules,
groups), add them back in. Don't keep the old `"acls"` allow-all block: an
`acls` rule allowing `*` to `*` would undo all of this.

**Save.** The tests run on save. If one fails, Tailscale says which, and nothing
changes until it passes.

## 3. Tag the server

Admin console → **Machines** → minas-tirith → **⋯** → **Edit ACL tags** → add
`tag:server` → Save.

What changes when a machine is tagged:
- It's owned by the tag instead of your user account, so it isn't in
  `autogroup:self`. That's why the second grant above exists.
- Its node key no longer expires. Fine for a server, but it means you should
  remove the tag or the machine from the console if the server is ever retired
  or stolen.
- Iron Rod still sees your name on tailnet visits (it's *your* device that's the
  source), so tailnet vs internet detection keeps working.

## 4. Check it

From **your laptop** (should all work):
```bash
ssh megatron@minas-tirith          # SSH
curl -sI https://minas-tirith.tail2bdd6f.ts.net/ | head -1        # Gridkeep
curl -sI https://minas-tirith.tail2bdd6f.ts.net:8443/ | head -1   # Iron Rod
```

From **the server** (should all fail now). Get your laptop's address with
`tailscale ip -4` on the laptop:
```bash
ping -c 3 100.x.y.z              # 100% packet loss
nc -zv -w 3 100.x.y.z 22         # timed out
```

And Funnel should still be public: `tailscale funnel status`, then the phone
test (Tailscale off, cellular) from FUNNEL.md.

## If something breaks

- **Can't reach a service on the server:** the second grant allows every port
  from your devices, so check the tag is exactly `tag:server`.
- **Funnel stopped:** the `nodeAttrs` funnel entry must target `tag:server`.
- **Need the server to reach something on the tailnet** (say, sending backups
  to another machine): add one narrow grant, for example
  `{ "src": ["tag:server"], "dst": ["tag:backup"], "ip": ["tcp:22"] }`,
  and tag that machine `tag:backup`. Never a broad one.
- **Is minas-tirith an exit node or subnet router?** Then it needs its own
  routes approved and the right grants (`autogroup:internet` / the subnet).
  Ask before applying the policy above.
- **Undo:** paste your saved copy back, or revert in **Configuration logs**.
