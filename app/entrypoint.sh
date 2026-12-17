#!/bin/sh
# Gør datamappen skrivbar for den almindelige bruger og dropper så rettighederne.
set -e
mkdir -p /data
if [ "$(stat -c %u /data)" != "10001" ]; then chown -R 10001:10001 /data 2>/dev/null || true; fi
exec setpriv --reuid=10001 --regid=10001 --clear-groups "$@"
