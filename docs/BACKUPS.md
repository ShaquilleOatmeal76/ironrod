# Backups

Iron Rod backs itself up. This page explains what it does, how to keep a copy
somewhere other than the server, and how to restore.

## What happens on its own

- **Every 24 hours** Iron Rod makes a full copy of the database (notes,
  highlights, plans, accounts, the security log, everything).
- It uses SQLite's own **online backup**, so it's safe while people are using
  the app. Nobody gets kicked out and nothing pauses.
- Each copy is **checked** (`PRAGMA quick_check`) before it's kept, then gzipped:
  `data/backups/ironrod-2026-12-01-031500.db.gz`, with a small `.json` file
  beside it (when, why, size, check result, how many notes).
- Copies older than **14 days** are deleted. The newest **3** are always kept,
  so if the server was off for a month you still have something.
- **Journals stay encrypted** inside every backup, just like in the live database.

You can see all of this, make a backup on demand, and download one from
**account menu → Backups** (admins only). Downloading asks for your password
again and shows up in the security log, because a backup holds everyone's notes.

### Settings (in `.env` next to `docker-compose.yml`)

| Setting | Default | What it does |
|---|---|---|
| `IRONROD_BACKUP_KEEP` | `14` | Days to keep copies |
| `IRONROD_BACKUP_HOURS` | `24` | Hours between automatic copies |
| `IRONROD_BACKUPS` | `1` | `0` turns automatic copies off (by hand still works) |

Pass them through in `docker-compose.yml` under `environment:` if you change them.

## The 3-2-1 idea, and why the server copies aren't enough

Backup people say **3-2-1**: three copies, on two kinds of storage, one somewhere
else. The copies in `data/backups` are on the **same disk** as the live
database. They save you from mistakes ("I deleted a note"), bad updates, or a
corrupted database. They do **not** save you if the drive dies, the server is
stolen, or ransomware encrypts the disk.

So: pull a copy onto another machine regularly.

## Pulling copies to your laptop (recommended)

The laptop reaches **in** to the server over Tailscale and copies the folder.
This direction matters: after the Tailscale lockdown (`TAILSCALE-POLICY.md`),
the server isn't allowed to start connections to your other devices, but your
laptop can still SSH to the server. A hacked server also can't reach out and
delete your laptop's copies.

### One-time setup on the laptop

1. Make sure plain SSH works without a password prompt (an SSH key):
   ```sh
   ssh megatron@minas-tirith 'ls /srv/docker/ironrod/data/backups'
   ```
   If it asks for a password: `ssh-keygen -t ed25519` (press Enter through it),
   then `ssh-copy-id megatron@minas-tirith`.

2. Copy the script and try it:
   ```sh
   mkdir -p ~/bin ~/Backups/ironrod
   cp scripts/pull-backups.sh ~/bin/ && chmod +x ~/bin/pull-backups.sh
   ~/bin/pull-backups.sh
   ls ~/Backups/ironrod
   ```

3. Run it every day automatically (systemd user timer, works on Arch/Omarchy,
   Ubuntu, Fedora):
   ```sh
   mkdir -p ~/.config/systemd/user
   cat > ~/.config/systemd/user/ironrod-backup.service <<'EOF'
   [Unit]
   Description=Pull Iron Rod backups from minas-tirith

   [Service]
   Type=oneshot
   ExecStart=%h/bin/pull-backups.sh
   EOF

   cat > ~/.config/systemd/user/ironrod-backup.timer <<'EOF'
   [Unit]
   Description=Pull Iron Rod backups daily

   [Timer]
   OnCalendar=*-*-* 12:00
   Persistent=true

   [Install]
   WantedBy=timers.target
   EOF

   systemctl --user daemon-reload
   systemctl --user enable --now ironrod-backup.timer
   systemctl --user list-timers | grep ironrod
   ```
   `Persistent=true` means if the laptop was asleep at noon, it runs as soon as
   it wakes up. Check how it went with `journalctl --user -u ironrod-backup`.

The script keeps **every** copy it has ever pulled (it never deletes on the
laptop side), so the laptop holds a longer history than the server. Each copy
is small (gzipped), but prune by hand once a year if you like.

### No laptop always on? Other options

- **Download by hand** from the Backups page once a week and drop it in Google
  Drive / OneDrive / a USB stick.
- **An external USB drive on the server** is better than nothing (protects
  against a dead internal disk, not theft or fire).
- Later, an encrypted off-site tool like `restic` to a cloud bucket. Ask Claude.

## Restoring

Restoring **replaces everything** with the copy. Anything written after that
copy was made is lost, so pick the newest copy from before the problem.

On the server:

```sh
cd /srv/docker/ironrod
ls -lh data/backups/                                  # pick one
docker compose stop ironrod

# keep the current database aside, just in case
mkdir -p data/before-restore
mv data/ironrod.db data/ironrod.db-wal data/ironrod.db-shm data/before-restore/ 2>/dev/null

# unpack the copy into place
gunzip -c data/backups/ironrod-2026-12-01-031500.db.gz > data/ironrod.db

docker compose start ironrod
docker compose logs --tail 20 ironrod
```

Then sign in and check your notes are there. When you're happy, delete
`data/before-restore`.

From a laptop copy: `scp ~/Backups/ironrod/ironrod-....db.gz megatron@minas-tirith:/srv/docker/ironrod/data/backups/`
first, then the same steps.

Why delete the `-wal` and `-shm` files? SQLite keeps recent changes in the
`-wal` file before folding them into the main file. An old `-wal` paired with a
restored main file would mix two different points in time.

**Sessions** live in the database too, so after a restore everyone may need to
sign in again, and anything changed after the copy (passwords, two-step setup)
goes back to how it was then.

## Practice once

A backup you've never restored is a hope, not a backup. Once, on a quiet
evening, test a restore on your laptop without touching the server:

```sh
gunzip -c ~/Backups/ironrod/<newest>.db.gz > /tmp/test.db
sqlite3 /tmp/test.db 'PRAGMA integrity_check; SELECT COUNT(*) FROM notes;'
```

`ok` and a sensible number of notes means your backups are real.

## Everyone's own copy

Separately from server backups, every person can download their own notes,
highlights and (if unlocked) journal as Markdown files: **Account → Your data →
Download my notes**. That's for them to keep, not for restoring the server.
