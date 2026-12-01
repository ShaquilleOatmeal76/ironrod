#!/usr/bin/env bash
# Copy Iron Rod's nightly backups from the server to this machine.
# Run it on your laptop (not the server). See docs/BACKUPS.md.
#
#   SERVER=megatron@minas-tirith  where to pull from (over Tailscale)
#   REMOTE=/srv/docker/ironrod/data/backups
#   DEST=~/Backups/ironrod         where copies land; nothing here is ever deleted
set -euo pipefail

SERVER="${SERVER:-megatron@minas-tirith}"
REMOTE="${REMOTE:-/srv/docker/ironrod/data/backups}"
DEST="${DEST:-$HOME/Backups/ironrod}"

mkdir -p "$DEST"
# -a keep dates, -v list what's copied; only finished copies (*.db.gz + their .json)
rsync -av --include='ironrod-*.db.gz' --include='ironrod-*.json' --exclude='*' \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=20" "$SERVER:$REMOTE/" "$DEST/"

newest=$(ls -1t "$DEST"/ironrod-*.db.gz 2>/dev/null | head -1 || true)
if [ -z "$newest" ]; then
  echo "No backups found on $SERVER:$REMOTE yet." >&2
  exit 1
fi
# warn if the newest copy is old (server off, or backups failing)
if [ -n "$(find "$newest" -mtime +2)" ]; then
  echo "WARNING: newest backup is more than 2 days old: $(basename "$newest")" >&2
  command -v notify-send >/dev/null && notify-send "Iron Rod backups" "Newest backup is more than 2 days old" || true
  exit 2
fi
# quick sanity check that it really is a gzip
gzip -t "$newest"
echo "OK: newest is $(basename "$newest") ($(du -h "$newest" | cut -f1)), $(ls -1 "$DEST"/ironrod-*.db.gz | wc -l) copies in $DEST"
