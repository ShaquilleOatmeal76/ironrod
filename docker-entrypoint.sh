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
#
# Root here can't write into folders it doesn't own (that override is dropped
# too), so this script only changes ownership. Iron Rod creates its own
# folders, like /data/logs, after switching users.
set -e
# only touch what's wrong, so a normal start changes nothing
find /data \( ! -user ironrod -o ! -group ironrod \) -exec chown ironrod:ironrod {} + 2>/dev/null || true
# switching from root to another user clears all capabilities automatically
exec setpriv --reuid=ironrod --regid=ironrod --init-groups "$@"
