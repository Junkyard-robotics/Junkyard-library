# Human tasks

Things only a person can do: confirm decisions, check datasheets, review
content. Agents add a line here whenever they leave a value `null` or need a
decision (PRD §0 rule 3, §16).

## Phase 1

- [x] PRD 12.1: organisation created, repository transferred, private
      `research` repository created and pushed (9 Dec 2026).
- [ ] Enable the preview site: in this repository, Settings → Pages → Source
      "GitHub Actions"; then Settings → Secrets and variables → Actions →
      Variables → add `JUNKYARD_PAGES` with the value `on`. The next merge to
      `main` publishes the site. Until then nothing is deployed.
- [ ] PRD 12.1, still open: the `biomimicry` and `.github` repositories.
- [ ] Aliases left empty because the author was not sure: German for the
      Chebyshev, lambda, Hoecken, Roberts and Scott Russell linkages; French
      for lambda and Hoecken.
- [ ] The Klann leg proportions are computed, not the historical ones (A14).
- [ ] **Validation session for the first 50** (16 Dec): follow
      `docs/REVIEW_PACK.md`, mark each mechanism in `docs/review/human.csv`,
      then run `uv run junkyard apply-review`.
- [ ] Review `docs/decisions/auto.md` (defaults taken without asking).
- [ ] Decide whether the Phase 1 PRD is published in this repository (A10).
- [ ] The inventory holds 1,139 unique mechanisms against a target of 1,200
      (268 compliant against 250). The private report explains why.
- [ ] `vocab/functions.yaml` was written for bricks; many inventory rows fall
      back on a parent function. It needs a pass before the first 200.

## Decisions (M1, dormant)

- [ ] Confirm O1 domain, O2 waitlist endpoint, O3 analytics (`docs/decisions/open.md`).
- [ ] Write the `/next` page copy (placeholder `TODO(owner)` until then; M5).
- [ ] Review the M1 defaults in `docs/decisions/open.md` (M1-01 … M1-18), especially
      M1-04 (part classes for non-actuators) and M1-12 (import-license allow-list).
- [ ] Confirm `bd_warehouse`'s license is Apache-2.0-compatible before M2 uses it (D1).
      If not, gears, threads and fasteners get reimplemented.
- [ ] Check that `junkyard-robotics` is still free on PyPI and reserve it before M7.

## Part specs

- [ ] Verify part datasheets and flip `verification` to `datasheet` (from M3).
  No real part records exist yet, so no spec values are pending. Every null
  spec added later gets a line here naming the part, the field and what source
  would settle it.

## Reviews

- [ ] Review `vocab/functions.yaml` (84 functions): wording of definitions, missing
      jobs, and whether the aliases match how people and agents phrase requests.
- [ ] Review Atlas drafts and mark them `reviewed` (from M3/M6).
- [ ] Review renders and README tone in each category PR (from M2).

## Release

- [ ] Submit to MCP registries, awesome-lists and maker communities (M7).
