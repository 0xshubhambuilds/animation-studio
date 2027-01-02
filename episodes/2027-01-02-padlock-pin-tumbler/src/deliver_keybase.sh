#!/usr/bin/env bash
# Upload ONE file to Keybase KBFS and verify it (size + SHA-256 of a read-back), nothing else.
#
#   KEYBASE_BIN_DIR=/path/to/keybase/usr/bin bash deliver_keybase.sh LOCAL_FILE REMOTE_REL_PATH
#   e.g. REMOTE_REL_PATH = dusk-facts/2-january/padlock-pin-tumbler-gears-ig-midnight-yt.mp4
#   VERIFY_ONLY=1 ... re-checks an existing remote file against LOCAL_FILE without uploading.
#
# Secrets are used BY NAME ONLY: the paper key is read from $KEYBASE_PAPER_KEY and piped to `keybase oneshot` on
# stdin. It never appears in argv, files or logs. All Keybase state lives in a temp dir that is deleted on exit,
# and output is filtered so the key (or any of its words) could never be printed. Refuses to overwrite.
set -uo pipefail
LOCAL="$1"
REL="$2"
BIN="${KEYBASE_BIN_DIR:?set KEYBASE_BIN_DIR to the folder with keybase and kbfsfuse}"
KB_USER="${KB_USER:-shubhamsrock09}"
: "${KEYBASE_PAPER_KEY:?KEYBASE_PAPER_KEY is not set}"
PY="${PYTHON:-python3}"
[ -f "$LOCAL" ] || { echo "missing $LOCAL"; exit 2; }

T="$(mktemp -d /tmp/kbd.XXXXXX)"
trap 'rm -rf "$T"' EXIT
export KEYBASE_ALLOW_ROOT=1 HOME="$T/home" XDG_RUNTIME_DIR="$T/run" XDG_CONFIG_HOME="$T/home/.config" \
       XDG_CACHE_HOME="$T/home/.cache" XDG_DATA_HOME="$T/home/.local/share"
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" && chmod 700 "$T" "$XDG_RUNTIME_DIR"
KB="$BIN/keybase"
DEST="/keybase/private/$KB_USER/$REL"
DIR="$(dirname "$DEST")"

redact() {
  "$PY" -c '
import os, re, sys
k = os.environ.get("KEYBASE_PAPER_KEY", "")
pats = [re.escape(k)] + [r"\b%s\b" % re.escape(w) for w in sorted(set(k.split()), key=len, reverse=True) if len(w) >= 3]
rx = re.compile("|".join(pats)) if k else None
for line in sys.stdin:
    sys.stdout.write(rx.sub("[REDACTED]", line) if rx else line); sys.stdout.flush()
'
}

session() {
  local svc kbfs
  "$KB" service >"$T/service.log" 2>&1 & svc=$!
  for i in $(seq 1 60); do "$KB" status >/dev/null 2>&1 && break; sleep 1; done
  printf '%s' "$KEYBASE_PAPER_KEY" | "$KB" oneshot --username "$KB_USER" >/dev/null 2>&1 || { echo "login FAILED"; return 3; }
  echo "logged in as $KB_USER (oneshot device, nothing written to disk)"
  "$BIN/kbfsfuse" -mount-type=none -log-to-file -runtime-dir "$XDG_RUNTIME_DIR/keybase" >"$T/kbfs.log" 2>&1 & kbfs=$!
  for i in $(seq 1 90); do "$KB" fs ls "/keybase/private/$KB_USER" >/dev/null 2>&1 && break; sleep 1; done
  local lsha lsize rsize rsha rc=0
  lsha="$(sha256sum "$LOCAL" | cut -d' ' -f1)"
  lsize="$(stat -c %s "$LOCAL")"
  echo "local:  $lsize bytes  sha256 $lsha"
  if [ "${VERIFY_ONLY:-0}" = "1" ]; then
    "$KB" fs stat "$DEST" >/dev/null 2>&1 || { echo "missing remote $DEST"; rc=7; }
    [ $rc -eq 0 ] && echo "verify only (no upload): $DEST"
  elif "$KB" fs stat "$DEST" >/dev/null 2>&1; then
    echo "REFUSING: $DEST already exists"; rc=4
  else
    "$KB" fs mkdir "$DIR" >/dev/null 2>&1 || true
    if "$KB" fs cp "$LOCAL" "$DEST" 2>&1; then
      echo "uploaded -> $DEST"
    else
      echo "upload FAILED"; rc=5
    fi
  fi
  if [ $rc -eq 0 ]; then
    for i in $(seq 1 30); do
      # `keybase fs stat` prints: DATE TIME UTC<TAB>FILE<TAB>SIZE<TAB>NAME<TAB>WRITER<TAB>STATUS
      rsize="$("$KB" fs stat "$DEST" 2>/dev/null | awk -F'\t' '$2 == "FILE" {print $3; exit}')"
      [ -n "$rsize" ] && break; sleep 2
    done
    rsha="$("$KB" fs read "$DEST" 2>/dev/null | sha256sum | cut -d' ' -f1)"
    echo "remote: ${rsize:-?} bytes  sha256 $rsha"
    if [ "$rsha" = "$lsha" ] && [ "${rsize:-0}" = "$lsize" ]; then echo "VERIFIED: size and SHA-256 match"; else echo "VERIFY FAILED"; rc=6; fi
    echo "--- listing of $(dirname "$REL")"
    "$KB" fs ls -l --nocolor "$DIR" 2>&1 | grep -F "$(basename "$REL")"
    echo "--- stat"
    "$KB" fs stat "$DEST" 2>&1 | head -12
  fi
  "$KB" ctl stop >/dev/null 2>&1; sleep 1; kill "$kbfs" "$svc" >/dev/null 2>&1
  return $rc
}

session 2>&1 | redact
exit "${PIPESTATUS[0]}"
