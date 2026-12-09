#!/usr/bin/env bash
# Commit with the co-author trailer, every time, so it cannot be forgotten.
#
# WHY THIS EXISTS. On ServerRolePlayLite the contributors graph shows:
#
#     iZentric      574 commits
#     arena-agent   566 commits
#
# Those are not two people working in parallel. Every commit is authored by
# iZentric and carries a trailer:
#
#     Co-authored-by: arena-agent <297053741+arena-agent@users.noreply.github.com>
#
# GitHub counts a commit once for the author and once for every co-author, so
# the graph shows two bars of nearly identical height. That is what "the same
# thing" means here, and it is a trailer in the message -- not a second account,
# not a second token, nothing invented.
#
# THE FAILURE MODE THIS PREVENTS. A trailer in a message is easy to omit, and a
# commit that omits it is attributed to one person only. So the trailer is added
# by this script rather than typed, and the script is what the workflows call.
#
# usage:
#   tools/ci/commit.sh -m "subject" [-m "body..."]
#   tools/ci/commit.sh -F <file>
#
# Any -m body is kept as-is and the trailer is appended after a blank line,
# which is where git expects it. If the message already carries a
# Co-authored-by line for the same identity, it is not added twice.
set -euo pipefail

CO_AUTHOR_NAME="${OXI_CO_AUTHOR_NAME:-arena-agent}"
CO_AUTHOR_EMAIL="${OXI_CO_AUTHOR_EMAIL:-297053741+arena-agent@users.noreply.github.com}"
TRAILER="Co-authored-by: ${CO_AUTHOR_NAME} <${CO_AUTHOR_EMAIL}>"

if [ $# -eq 0 ]; then
  echo "usage: $0 -m \"subject\" [-m \"body\"] | -F file" >&2
  exit 2
fi

# Collect the message the caller gave us, without committing yet.
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
# -F and -m both work; --no-verify is NOT passed, hooks should still run.
git_args=()
while [ $# -gt 0 ]; do
  case "$1" in
    -m)
      printf '%s\n\n' "$2" >> "$tmp"
      shift 2
      ;;
    -F)
      cat "$2" >> "$tmp"
      shift 2
      ;;
    *)
      git_args+=("$1")
      shift
      ;;
  esac
done

if grep -qF "$TRAILER" "$tmp"; then
  echo "co-author already present, not adding twice" >&2
else
  # Trim trailing blank lines, then one blank line, then the trailer.
  python3 - "$tmp" "$TRAILER" <<'PY'
import sys
path, trailer = sys.argv[1], sys.argv[2]
text = open(path, encoding="utf-8").read().rstrip("\n")
open(path, "w", encoding="utf-8").write(text + "\n\n" + trailer + "\n")
PY
fi

git commit "${git_args[@]}" -F "$tmp"
