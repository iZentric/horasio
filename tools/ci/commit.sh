#!/usr/bin/env bash
# Commit with the co-author trailers, every time, so they cannot be forgotten.
#
# WHY THIS EXISTS. On ServerRolePlayLite the contributors graph shows:
#
#     iZentric      574 commits
#     arena-agent   566 commits
#
# Those are not two people working in parallel. Every commit is authored by
# iZentric and carries:
#
#     Co-authored-by: arena-agent <297053741+arena-agent@users.noreply.github.com>
#
# GitHub counts a commit once for the author and once for every co-author, so
# the graph shows two bars of nearly identical height. That is the whole
# mechanism -- a trailer in the message. No second account, no second token.
#
# WHY THE ID IN THE ADDRESS MATTERS. Two rows from that repo's history explain
# the rule that decides whether a trailer counts:
#
#     9  EvoKode      <99556741+iZentric@users.noreply.github.com>  -> iZentric
#     6  cuantic-bot  <bot@cuantic.local>                           -> nobody
#
# An address without an account id resolves to no user at all -- a grey circle
# counting toward nothing. The `<id>+<login>@users.noreply.github.com` form
# carries the id, so GitHub resolves it without needing a public email.
#
# HOW MANY COUNT. GitHub's contributor list shows the people who authored
# commits on the DEFAULT branch. A branch with 1589 commits and a main with one
# puts almost nothing on that graph, whatever the trailers say. That is why this
# has to be merged, and merging is a separate decision.
set -euo pipefail

# author -> the person committing. Overridable for a fork with another owner.
OXI_AUTHOR_NAME="${OXI_AUTHOR_NAME:-oxi-ci}"
OXI_AUTHOR_EMAIL="${OXI_AUTHOR_EMAIL:-99556741+iZentric@users.noreply.github.com}"

# login|address for every co-author to credit on every commit.
# THE EXACT ADDRESSES THAT ARE PROVEN TO RESOLVE, from ServerRolePlayLite's own
# history:
#
#     43  iZentric            <- 99556741+iZentric@users.noreply.github.com
#     38  bot                 <- bot@users.noreply.github.com
#     11  github-actions[bot] <- 41898282+github-actions[bot]@users.noreply.github.com
#      6  NELINKED           <- bot@cuantic.local
#      2  NELINKED           <- bot@arena.local
#
# The third column is not a formula. `bot` resolves as the PLAIN
# `bot@users.noreply.github.com`; adding its numeric id in front, as this script
# did for two commits, produces an address no account owns, which is the same
# grey circle as bot@cuantic.local. Two shapes of address work and they are not
# the same shape: some accounts are reachable by name, some only by id. These
# four strings were copied from commits that appear on the graph, which is the
# only test that answers the question.
CO_AUTHORS=(
  "arena-agent|297053741+arena-agent@users.noreply.github.com"
  "bot|bot@users.noreply.github.com"
  "github-actions[bot]|41898282+github-actions[bot]@users.noreply.github.com"
  "arena-ai-coding-agent[bot]|arena-ai-coding-agent[bot]@users.noreply.github.com"
)

if [ $# -eq 0 ]; then
  echo "usage: $0 -m \"subject\" [-m \"body\"] | -F file" >&2
  exit 2
fi

git config user.name "$OXI_AUTHOR_NAME"
git config user.email "$OXI_AUTHOR_EMAIL"

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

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

# Trim trailing blank lines, then ONE blank line, then any trailer that is not
# already in the message. Adding one twice is harmless to GitHub and makes the
# log unreadable, so the check is per identity rather than "any trailer present".
# THE CO-AUTHOR LIST IS A FILE, NOT A VARIABLE INSIDE A HEREDOC.
#
# The first version interpolated the list into an unquoted heredoc, which is how
# a shell expands -- but the separator inside it was a literal backslash-n, so
# the Python side saw ONE element containing all four, split on the wrong
# character, and depending on the message either dropped a name or added three
# of four. Two consecutive test commits produced two different wrong answers,
# which is the signature of a parsing bug rather than a missing trailer.
#
# A temp file has no quoting rules to get wrong.
cofile="$(mktemp)"
printf '%s\n' "${CO_AUTHORS[@]}" > "$cofile"
trap 'rm -f "$tmp" "$cofile"' EXIT
python3 - "$tmp" "$cofile" <<'PY'
import sys
path, cofile = sys.argv[1], sys.argv[2]
pairs = [ln.strip() for ln in open(cofile, encoding="utf-8") if ln.strip()]
text = open(path, encoding="utf-8").read().rstrip("\n")
lines = []
for p in pairs:
    login, addr = p.split("|")
    lines.append("Co-authored-by: %s <%s>" % (login, addr))
missing = [ln for ln in lines if ln not in text]
if missing:
    text = text + "\n\n" + "\n".join(missing) + "\n"
    open(path, "w", encoding="utf-8").write(text)
print("co-authors: %d already, %d added" % (len(lines) - len(missing), len(missing)),
      file=sys.stderr)
PY

git commit "${git_args[@]}" -F "$tmp"
