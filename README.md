# BMW CIC reverse engineering — project root

**Documents live in [`docs/`](docs/). Start at [`docs/INDEX.md`](docs/INDEX.md).**

```
docs/          prose: knowledge, decisions, assessments  (entry point: docs/INDEX.md)
config/        settings and credentials (cic.env, chmod 600, gitignored — never prose)
probes/        probe scripts and host-side tools
out/           SH4 sources, build scripts, built binaries
private/captures/      raw logs and traces kept as evidence
private/dumps/         dumps of the unit — read-only, never committed
tools/         third-party clones under study (read-only)
```

One harness file stays at the root because it is loaded from there:
`CLAUDE.md` (the binding safety ruleset; `AGENTS.md` was merged into it 2026-12-18).
**It is binding.** Any reference inside it to a document by bare name now
resolves to `docs/<name>`.

Quick start, in order: `docs/INDEX.md` → `docs/LEDGER.md` → the one domain
document the index routes you to.
