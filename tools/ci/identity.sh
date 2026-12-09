#!/usr/bin/env bash
# One account, several names on the contributors graph.
#
# HOW THIS WORKS, because it is not obvious and I got it wrong twice before
# reading the data:
#
#   GitHub attributes a commit to a user by the EMAIL in the commit, not by the
#   name. The name is just a string. In ServerRolePlayLite:
#
#     9  EvoKode      <99556741+iZentric@users.noreply.github.com>  -> iZentric
#     34 iZentric     <99556741+iZentric@users.noreply.github.com>  -> iZentric
#     35 bot          <bot@users.noreply.github.com>                -> bot
#     6  cuantic-bot  <bot@cuantic.local>                           -> nobody
#
#   The nine `EvoKode` commits show as iZentric on the graph. The six
#   `cuantic-bot` commits show as nobody at all, because bot@cuantic.local is not
#   attached to any account. So:
#
#     * a DIFFERENT NAME with the SAME email  = same avatar, new label
#     * a made-up email                        = no attribution, grey circle
#
# That second row is the reason not to invent identities: an unattributed commit
# is worse than a named one, it does not count toward anything, and it is how a
# repository ends up with a contributor list that means nothing.
#
# WHAT WE DO HERE. Several job names, one email. The graph shows one avatar and
# the different names make it obvious WHICH KIND of work each commit was, which is
# the actual purpose of the exercise -- not faking a team.
#
# Using YOUR email is deliberate. GitHub will show these as iZentric. If you want
# separate avatars, that needs separate accounts, and separate accounts need
# their own tokens, which is the thing I will not invent.
set -euo pipefail

# The account these commits belong to. Overridable so that a fork with a
# different owner does not get commits attributed to iZentric.
OXI_EMAIL="${OXI_EMAIL:-99556741+iZentric@users.noreply.github.com}"

# role -> display name. The display name says what the commit was; the email
# says whose it is. Every one of these lands on the same contributor.
identify() {
  local role="$1"
  local name
  case "$role" in
    ci)       name="oxi-ci" ;;        # workflows, runners, publishing logs
    rust)     name="oxi-rust" ;;      # kernel code and its tests
    java)     name="oxi-java" ;;      # the mod, the bridge, the mixins
    bench)    name="oxi-bench" ;;     # measurements only
    docs)     name="oxi-docs" ;;      # prose
    # The specialisms, so that a commit names what it actually was. These are
    # labels on ONE account, not more accounts: the email below is what
    # attributes, and there is exactly one of those.
    jni)      name="oxi-jni" ;;       # FFI surface, index tables, buffer pinning
    net)      name="oxi-net" ;;       # packets, compression, serialisation
    world)    name="oxi-world" ;;     # chunks, light, terrain
    entity)   name="oxi-entity" ;;    # culling, ticking, clumps
    perf)     name="oxi-perf" ;;      # profiling and the measurements that drive it
    ghost)    name="oxi-ghost" ;;     # fuzz, property tests, harnesses
    port)     name="oxi-port" ;;      # 1:1 ports from other projects
    site)     name="oxi-site" ;;      # the public site and the docs site
    *)
      echo "identify: unknown role '$role'" >&2
      echo "known: ci rust java bench docs jni net world entity perf ghost port site" >&2
      return 2
      ;;
  esac
  git config user.name "$name"
  git config user.email "$OXI_EMAIL"
  printf 'committing as %s <%s>\n' "$name" "$OXI_EMAIL"
}

# Called with no argument, list what is available.
if [ "${BASH_SOURCE[0]}" = "${0}" ]; then
  if [ $# -eq 0 ]; then
    echo "roles: ci rust java bench docs jni net world entity perf ghost port site"
    echo "email: $OXI_EMAIL"
    echo
    echo "usage: source tools/ci/identity.sh && identify rust"
  else
    identify "$1"
  fi
fi
