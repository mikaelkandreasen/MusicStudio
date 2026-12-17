#!/bin/sh
# Nattelig sikkerhedskopi: pakker data ned i /data/backups, beholder de seneste 7
# og kopierer evt. videre til Jottacloud (eller andet), hvis BACKUP_REMOTE er sat.
set -u
HOUR="${BACKUP_HOUR:-3}"
KEEP="${BACKUP_KEEP:-7}"
D="${DATA_ROOT:-/data}"

do_backup() {
  mkdir -p "$D/backups"
  f="$D/backups/music-studio-$(date +%Y%m%d-%H%M).tar.gz"
  cd "$D" || return 1
  if tar czf "$f.tmp" state samples projects recordings exports 2>/tmp/tar.err; then
    mv "$f.tmp" "$f"
    echo "$(date -Iseconds) backup ok: $f ($(du -h "$f" | cut -f1))"
  else
    echo "$(date -Iseconds) backup FEJLEDE: $(cat /tmp/tar.err)"; rm -f "$f.tmp"; return 1
  fi
  ls -1t "$D"/backups/music-studio-*.tar.gz 2>/dev/null | tail -n +$((KEEP+1)) | while read -r old; do rm -f "$old"; done
  if [ -n "${BACKUP_REMOTE:-}" ] && [ -f /config/rclone.conf ]; then
    if rclone --config /config/rclone.conf copy "$D/backups" "$BACKUP_REMOTE" --include "music-studio-*.tar.gz" 2>/tmp/rc.err; then
      echo "$(date -Iseconds) kopieret til $BACKUP_REMOTE"
    else
      echo "$(date -Iseconds) kopi til $BACKUP_REMOTE FEJLEDE: $(cat /tmp/rc.err)"
    fi
  fi
}

POLL="${BACKUP_POLL:-20}"
if [ "${BACKUP_ON_START:-0}" = "1" ]; then do_backup; fi
# Kører natten efter BACKUP_HOUR én gang om dagen, og straks hvis admin trykker "Tag backup nu"
# (appen lægger filen state/backup.now). Ved opstart efter timen venter vi til næste nat.
last_run=""
[ "$(date +%H | sed 's/^0//')" -ge "$HOUR" ] && last_run=$(date +%Y%m%d)
while true; do
  if [ -f "$D/state/backup.now" ]; then
    rm -f "$D/state/backup.now"
    do_backup
  fi
  today=$(date +%Y%m%d)
  if [ "$(date +%H | sed 's/^0//')" -ge "$HOUR" ] && [ "$last_run" != "$today" ]; then
    last_run=$today
    do_backup
  fi
  sleep "$POLL"
done
