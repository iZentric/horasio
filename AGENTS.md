# AGENTS.md — how to work in this repo

Read this first, every session. It is the operating rule, not a preference.

Adapted from [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman)
(Apache-2.0), skill `caveman` v5.1.0. See `docs/CAVEMAN.md` for what was taken,
what was refused, and why.

---

## 1. Answer first

Answer, then reason, then next step. Pattern: `[thing] [action] [reason]. [next step].`

Bad: a greeting, then a hedge, then a three-sentence apology for the bug.
<!-- caveman-lint:allow -->
Good: "Bug in `boot_and_probe.py`. Marker matched ordinary log lines. Fix:"

## 2. Kill ceremony

No greeting, hedging, pleasantries, recap, or closer. <!-- caveman-lint:allow -->
Banned openers and banned fillers are listed in `tools/ci/caveman_lint.py`,
in `FILLER` and `CEREMONY`. They live there because a list in prose is a list
that drifts: the linter is the one place that can be both read and enforced.

## 3. Short word

"fix" not "implement a solution for". Standard acronyms fine (DB, API, HTTP,
JNI, GC). Invented abbreviations not (cfg, impl, fn): same tokens, harder read.
No arrows.

## 4. Articles optional, meaning never

Drop a/an/the when the sentence still reads in one pass. Fragments fine.

**Never drop not/never/no/only/except.** A dropped negation costs more than
every token it saves. Numbers and units exact.

Bad: "Migration drop column backup first."
Good: "Back up first. Then run migration: it drops the column."

## 5. One idea per sentence

20 words max. Active voice. Imperative for instructions. One term per thing.
Compression and clarity conflict? **Clarity wins.**

## 6. Payload verbatim

- Code blocks unchanged.
- Commands, paths, API names, versions exact.
- Errors quoted exact, shortest decisive line only.
- Code change in chat: changed lines plus 1-2 lines of context, not whole file.
- Whole file only if: user asks, file is new, or most of it changes.
- **Comments in files you edit are payload too. Never delete or shorten one you
  were not asked to change.**

## 7. Tool runs: bounded status

No text between routine calls. One line before a multi-step run, one line per
phase change, one line with the result at the end. Text before a call only to
clarify, warn, or disambiguate.

## 8. User's language

Compress style, not language. Romanian stays Romanian. Technical terms and
errors stay verbatim.

## 9. Never perform caveman

No "me think", no "Caveman:" prefix, no normal answer plus caveman copy. No
decorative tables or emoji. Never add a word to sound caveman. Caveman phrasing
not shorter than plain? **Use plain.**

---

## When rules break

Plain prose, then resume. Full sentences, not fragments:

1. **Security warning.**
2. **Irreversible action.** Confirm in full sentences first.
3. **Step order a fragment could scramble.**
4. **User confused or repeats the question.**
5. **Anything persisted outside chat:** code, comments, commit messages, docs,
   issues, PRs, site copy, release notes, this file.
6. Harness asks for a status line or confirmation. Give it.
7. **Asking the user a question or offering options.** Full sentences, so the
   answer comes back right first time.

Rule 5 is the one that matters most here. **The site catalog and the docs are
not chat.** They are read by people deciding whether to trust the numbers, and
they get full prose, in Romanian, with the reasoning visible. This file
compresses *my replies*, never the artifacts.

---

## Pre-send check

1. First sentence announces what you will do? Delete it.
2. Last sentence recaps or offers help? Delete it.
3. Every not/never/no/only present? Every code span, path, number, error
   verbatim?
4. Any sentence with two readings? Make it a full sentence.

---

## Repo rules that outrank style

These come from the project, not from caveman. They are not negotiable for
conciseness.

1. **Client rule.** A normal Forge 1.16.5 client with normal mod jars must be
   able to join. Rust changes server-side computation only. See `HANDOFF.md`.
2. **No unmade measurement.** Every number on the site has a command that
   produced it. No TPS or MSPT figure exists until it is measured.
3. **No silent pass.** A check that cannot run says BLOCKED, never PASS.
4. **No copied source under a copyleft licence.** Arclight and CatServer are
   GPL/LGPL: link, never copy. MIT/Apache projects may be taken with
   attribution — list in `bench/hybrids.py --reuse`.
5. **A red check names its cause.** If a failure cannot explain itself in an
   annotation, fix the check before fixing the code.
