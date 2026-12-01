#!/bin/sh
# Starts as root only long enough to make sure the app can write its data
# folder (Docker creates a missing bind-mount folder as root), then drops
# to the unprivileged "ironrod" user to run the server.
#
# The container runs with almost every Linux capability removed (see
# docker-compose.yml). The only ones kept are what this script needs:
#   CHOWN          - fix ownership of files in /data that aren't ironrod's
#   SETUID/SETGID  - switch to the ironrod user
# After the switch, the server process has none of them.
set -e
mkdir -p /data/logs
# only touch what's wrong, so a normal start changes nothing
find /data \( ! -user ironrod -o ! -group ironrod \) -exec chown ironrod:ironrod {} + 2>/dev/null || true
exec setpriv --reuid=ironrod --regid=ironrod --init-groups --inh-caps=-all "$@"
