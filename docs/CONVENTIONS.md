# Documentation conventions

**Why this file exists.** After two working sessions the corpus hit 23 documents,
~9,000 lines and ~370 KB. Nobody reads that end to end; no agent parses it
completely. The failure was not the number of files — it was that every document
was written for its own moment, with no owner, no entry contract, and no rule
against duplication.

These rules are short on purpose. They only hold if following them is easier
than ignoring them.

---

## R1 — One fact, one owner

Before writing, look at the ownership table in `INDEX.md`. If a document already
owns the fact, **edit that document**. Do not create a new file to hold a new
finding.

Signs the rule was broken:
- the same conclusion appears in two documents
- a document has no row in `INDEX.md`
- a reader has to read three files to answer one question

A new document is justified only when it owns a **new domain** (a new subsystem,
a new external system, a new kind of artefact) — not a new question.

## R2 — Every document opens with its own contract

First 15 lines, in this order:

```markdown
# Title — what this document is about

**Date:** YYYY-MM-DD   **Status:** live | reference | superseded
**Scope:** one sentence, what is in and what is out

**TL;DR**
- at most five bullets: the conclusions, not the journey

**Read this if** <one clause>.  **Skip it if** <one clause>.
```

If the document is over 400 lines, it also carries `## Contents` with its `##`
headings and line numbers — or is listed in the generated `CONTENTS.md`.

## R3 — Every claim carries one of four labels

| label | means | may be stated as |
|---|---|---|
| **PROVEN-HW** | observed on the unit with a logged test | fact |
| **PROVEN-STATIC** | an exported symbol, a disassembled instruction, a shipped config — reproducible from files we hold | fact, *about the artefact* |
| **INFERRED** | follows from what was seen, not observed directly | "likely", with confidence and what would settle it |
| **UNTESTED** | nobody has run it | "planned" only |

Two failure modes this prevents, both of which happened here:
- a subagent's INFERRED finding quoted onward as PROVEN-STATIC ("the framework
  libs aren't in the dump" — they were, inside `fs0p2.img`)
- a claim surviving because it was never challenged (`gf_surface_get_info`'s
  return value was used as a status for weeks)

**When a claim is proved wrong, correct it in place and keep a one-line record of
the correction.** A corrected wrong conclusion is worth more than one never
recorded; it stops the same wrong turn being taken twice.

## R4 — Size discipline

| length | requirement |
|---|---|
| ≤ 400 lines | none |
| 400–1200 | `## Contents` block at the top |
| > 1200 | **split by subsystem**, with a hub document that routes and holds the conclusions |

Long does not mean thorough; it usually means the document accumulated three
subjects. `CIC-VEHICLE-NETWORK-REVIEW.md` at 1,390 lines is at the limit —
the next substantial addition there must split it.

## R5 — Naming

- `UPPER-KEBAB-CASE.md`, describing the subject, not the session:
  `CH4-WIRE-FORMAT.md`, not `ch4-findings-2026-12-16.md`
- **no dates in filenames** — dates go inside; live documents must keep a stable
  name or every reference to them breaks
- the live trackers keep these exact names: `LEDGER.md`, `INDEX.md`,
  `CONVENTIONS.md`

## R6 — Where each kind of file goes

| kind | location |
|---|---|
| prose: knowledge, decisions, assessments | `docs/` |
| raw captures and logs | `private/captures/` |
| probe scripts and host-side tools | `probes/` |
| SH4 sources and build scripts | `out/` |
| machine-readable data consumed by code | repo root, next to its tool |
| dumps of the unit | `private/dumps/` (read-only, never committed) |

`CLAUDE.md` stays at the repo root — the harness loads it from there. **Do not
move it.** It is the only agent ruleset; `AGENTS.md` was merged into it and removed (2026-12-18).

## R7 — The index is part of the change

A document that is not in `INDEX.md` does not exist. Adding, renaming or removing
a document is one change: the document **and** its index row, together.

## R8 — Ledger discipline

Any open question, defect or deferred decision gets a **LEDGER ID** at the moment
it is discovered. Work-in-progress refers to the ID; a document refers to the ID.
"TODO" without an ID is not tracked, and the ledger never deletes a row — it moves
it to the resolved section with a pointer.

## R9 — Reproducibility over prose

If a claim came from a command, the command goes in the document. Reviewers
should be able to check any PROVEN-STATIC claim with one command and one file.

```sh
./probes/elf_exports.py <lib> --grep <symbol>   # does the symbol exist
./probes/decl-check.py                          # do our declarations match
```

## R10 — Tools read data, never prose

A tool may read **`config/*.env`** (settings, credentials) or **JSON** (structured
data). It must never parse a markdown document for input.

Why this rule exists: `probes/connect.py` used to scrape the root password out of
`FINDINGS.md`, and `probes/decl-check.py` used to parse a markdown table for ABI
prototypes. Both worked, until either wording changed — and the prototype tool
exists precisely to catch a wrong ABI, so a silently-reworded table cell would
have defeated the thing it was built to protect.

Generated-from-prose is allowed, deliberately, and only in that direction:
`probes/gen-doc-contents.py` reads markdown to *produce* an index. That is a
document tool, and its input is documents.

| kind | belongs in |
|---|---|
| host/credentials/ports | `config/cic.env` (chmod 600, gitignored) |
| structured data an agent or tool consumes | `*.json` next to its tool |
| anything a human reads | `docs/*.md` |

---

## Anti-patterns, observed and banned

| pattern | what it costs | instead |
|---|---|---|
| "see `SOMETHING.md`" without a section | reader opens a 1,000-line file to find one paragraph | cite `FILE.md §section` |
| two documents owning one fact | they drift; the wrong one gets read | R1 |
| a summary that says "proven" where the body says "inferred" | the label decays on the first copy | R3, quote the label |
| a document with no TL;DR | every reader pays the full cost | R2 |
| file named after the session | name describes nothing, references break | R5 |
| prose describing a command | unrepeatable | R9 |
| deleting a superseded document | the correction trail is lost | move to `archive/`, keep a tombstone |
