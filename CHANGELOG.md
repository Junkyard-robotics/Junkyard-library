# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed (gear drawings)

- Bevel gears are drawn as solids with real teeth that enter each other's
  gaps (new spatial shape `bevel`): the straight bevel pair, now shown in
  space, and the bevel differential.
- Gear plates start at a quarter of normal speed, and gear trains close their
  loop in the fewest whole turns. Formulas gain `gcd` and `lcm`.
- Toothed parts have a finer outline. The pneumatic rotary actuator has larger
  teeth in a shorter tube.
- The coverage page shows the count of mechanisms reviewed by a person once
  half of them are.

### Fixed

- Rack teeth were placed with the wrong sign and could overlap the pinion's.

### Added (Phase 1: step 2C, part 6: spatial)

- A spatial solver (`solver: spatial`): bodies move in three dimensions, joined
  by `revolute` and `prismatic` joints with an axis, `spherical` and `fixed`
  joints, `rod` (two points a set distance apart; drivable, or `free` for a
  cable that follows), bevel `gear_mesh` (two axes and a pitch point),
  `couple` (a weighted sum of joint coordinates stays zero) and `arc` (a
  pre-curved tube fed and rolled from its base). Points take three
  coordinates; outputs `z`, `angle` and `joint`. `dof` may be up to 16. The
  model is described in `docs/kinematics/spatial.md`.
- Spatial plates: a parallel projection chosen by `view`, with the drawing
  order worked out for every frame, in the static and animated SVG, the PNG
  thumbnail and the page's player; the 3D model is a true solid model.
- Twenty-one mechanisms: universal joint, bevel gear differential, delta
  robot, linear delta, Gough-Stewart platform, cable-driven parallel robot,
  six-axis articulated arm, seven-axis redundant arm, spherical wrist,
  cylindrical, spherical (polar) and Cartesian gantry arms, track-mounted
  arm, dual arm, mobile manipulator, end-over-end walking arm, leader and
  follower teleoperation, cable-coupled arm, snake arm, concentric-tube
  robot, and the Denavit-Hartenberg joint frames.

### Added (Phase 1: step 2C, part 5: beams)

- An elastic solver for slender strips: joint `beam` (straight, bowed, arc or
  cubic reference shape; clamped or pinned tip), solved for the shape of least
  stored energy, never keeping an unstable equilibrium. Joints `profile` (a
  pin on a height or radius profile; `one_sided` for contact) and `tendon`.
  Computed block `elastic` (strain per beam, effort and stiffness at the
  input) and `velocity_ratio.start` for every output. The model is described
  in `docs/kinematics/beams.md`.
- Eleven mechanisms: cantilever snap-fit, tendon-driven continuum arm, beam
  coupling, compliant crimper, passive snap-fit gripper, spring clamp,
  bistable snap gripper, direction-changing compliant mechanism, distributed
  compliant gripper, contact-aided path generator, shape-morphing trailing
  edge. The compliant overrunning clutch is deferred.

### Fixed (Phase 1: step 2C, part 5: beams)

- The ratchet outline with `direction: -1` is one closed turn instead of
  slivers.

### Added (Phase 1: step 2C, part 4: cams and latches)

- Joint `pressed` (a follower held by a spring against the outlines of other
  bodies), joints `scroll` and `barrel_cam`, shapes `spiral` and `groove`
  (redrawn each frame).
- Nine mechanisms: ball detent, wedge-closed spring-opened parallel gripper,
  draw-in collet, three-jaw scroll chuck, spring-closed cam-opened gripper,
  barrel cam with translating follower, spring latch, ball-lock tool
  changer, hook grapple. Subfamilies `gripper.chuck`, `lock.coupler`,
  `cam_intermittent.cylindrical_cam`.

### Fixed (Phase 1: step 2C, part 4: cams and latches)

- The flexure effort estimate no longer divides by zero when the input turns
  back within the half cycle.
- Motion signatures no longer profile outputs that only repeat a driver
  (an input driven by a sine matched sine-shaped outputs).
- A `travel` output may be measured `relative_to` a moving body.

### Added (Phase 1: step 2C, part 3: events)

- Joints `one_way`, `slip` and `clutch` (grips, turning or straight, gated by
  `when` on another joint) and `intermittent_mesh`; shapes `ring` and gears
  with teeth over part of the rim; `symmetry_count` on a body, checked by the
  cycle gate. A contradictory grip schedule fails the closure gate.
- Seven mechanisms: roller overrunning clutch, friction slip clutch, dog
  clutch, spring-applied shoe brake, reversible linear ratchet, inchworm
  motor, intermittent gearing. Function words `engage_disengage`,
  `limit_torque`, `brake_hold`.

### Changed (Phase 1: step 2C, part 3: events)

- The ratchet coupling is a `OneWayCoupling` with a tooth pitch; couplings
  with memory share one protocol (`commit`, `snapshot`, `restore`, `reset`).

### Changed (Phase 1: step 2D, second pass)

- Text search ranks by BM25F over the record fields, reads the input and
  output motion of a need ("rotation into a straight push"), joins words
  written apart ("contra-parallelogram"), and gives each result a `match`
  (`strong`, `partial`, `weak`) with `match_percent`; a weak first result
  adds a `note`. The resolution now lists the motions read.
- Motion signatures keep the phases of their Fourier coefficients; the
  values of `motion_signature.paths` and `.profiles` changed meaning and
  length (paths 48 numbers, profiles 16). Matching ignores the direction of
  travel and mirror images and says when one was needed (`reversed`,
  `mirrored`, `inverted`).
- An open path given to `search_by_motion` is read as swept there and back;
  `closed` overrides it.

### Added (Phase 1: step 2D, second pass)

- `search_by_motion(like=<id>)`: mechanisms whose motion has the shape of
  another's.
- Held-out benchmark questions (177, every mechanism, 15 outside the
  library), calibration of `match`, and a motion benchmark; CI gates on both.

### Added (Phase 1: step 2C, part 2)

- `belt_loop` joint: a belt, chain or cable over any number of pulleys, with
  back-side idlers, clamps, and pulleys on moving bodies. The belt neither
  slips nor stretches.
- Belts whose pulleys move are drawn with their path recomputed for each
  frame, over the bodies.
- `flexible_drive.belt_tensioner` and `flexible_drive.corexy` (129 in total).

### Added (Phase 1: step 2C, part 1)

- Oscillating followers in the cam solver: a swinging roller or knife
  follower on a pivot; the motion law gives the arm angle.
- Keyframed drivers (`wave:`): cycle and range fractions joined by cycloidal
  or 3-4-5 segments; each driver reports its `ease`.
- `cam_intermittent.disc_cam_oscillating_follower` (127 in total).

### Changed

- `concept.numerical_ik_ccd` uses keyframed drivers instead of three hidden
  cam-and-rack timers.

### Added (Phase 1: step 3B, third wave)

- 31 mechanisms (126 in total): ten flexure mechanisms (guides, amplifier,
  bistable switch, compliant slider-crank), gears and couplings seen in one
  plane (bevel, helical, strain wave, cycloidal, ball bearing), omni and
  mecanum bases, robot-arm concepts, and tendon and cable drives.
- `check_symbols` in every record: the values behind the check formulas.

### Changed

- CI builds first and the tests reuse the build cache.

### Added (Phase 1: step 3B, second wave)

- 45 mechanisms (95 in total): grippers, arms, mobility, actuation, concepts,
  a lock, and more linkages, gear trains and flexible drives. Six new families
  have their first records.

### Changed

- Search weighs words by rarity and by where they occur.
- No turning direction is reported across a worm mesh.

### Added (Phase 1: steps 2D and 4)

- MCP server (`junkyard mcp`) with seven read-only tools; `search_by_motion`
  (by traced path or output curve); `docs/agents.md`.
- Need-to-mechanism benchmark (100 questions, `junkyard benchmark`), run in CI.
- Contract tests: a scripted MCP session, answers equal to the static JSON,
  pinned answer shapes in `tests/golden/`.
- Independent check of all 50 records in `docs/review/auto/`.
- `junkyard review-pack` writes `docs/REVIEW_PACK.md` and
  `docs/review/human.csv`; `junkyard apply-review` applies the marks.

### Changed

- Dwell fraction counts only rests of three frames or more.
- The test suite reuses the content-keyed build cache (5 minutes down to 2).

### Added (Phase 1: steps 2B and 3A)

- 50 mechanisms pass every gate: 27 linkages, 7 gear trains, 4 flexible
  drives, 5 cams and intermittent drives, 1 coupling and 6 compliant joints.
- Website in `web/` (Astro): animated wall with filters, mechanism pages with
  parameter sliders, a motion graph tied to the animation and a 3D view,
  compare, coverage and documentation pages, light and dark themes.
- `web/scripts/check_site.py` (pages, disclaimer, banned words, links) and
  `web/scripts/screenshots.mjs` (375 and 1440 px, no sideways scroll).
- Preview deployment workflow for GitHub Pages (off until the owner enables it).
- `docs/authoring-a-mechanism.md`.

### Fixed

- Output statistics covered only the first half of the cycle for sine inputs,
  several strokes per cycle and two-input mechanisms.
- Stroke of an output that keeps turning.
- Records that refer to a renamed mechanism by its former id now load (J8).

### Added (Phase 1: steps 0 and 2A)

- Mechanism records (`mechanism.yaml`), kinematic descriptions (`description.yaml`)
  and their models, with JSON Schemas in `schemas/`.
- Vocabularies for families, motions and traits.
- Kinematics core `junkyard.kin`: planar constraint solver with continuation,
  exact train ratios, cam laws, Geneva and ratchet stepping, flexure hinges,
  computed properties, motion signature and the publishing gates.
- Display shapes (bars, plates, involute gears, racks, cams) and renderers
  (SVG plate, animated SVG, PNG thumbnail, glTF).
- Build pipeline `junkyard build`: `dist/` with `catalog.json`, per-mechanism
  JSON and Markdown, motion files, `catalog.sqlite`, `llms.txt`, build report
  and contact sheets. Cached by content hash.
- Command line: `check`, `build`, `new-mechanism`, `simulate`, `search`, `get`,
  `compare`, `vocab`, `schemas`, `leak-check`, `tokens`.
- Five reference mechanisms: pin joint, crank-rocker, slider-crank, spur gear
  pair, planetary gear set.
- Source-leak check (invariant J3) in CI and in the build's text gate.

### Changed

- The M1 brick and part code moved to `junkyard.legacy`; build123d is an
  optional extra.

### Added (M1 Foundations)

- Repository scaffold per PRD §4, `pyproject.toml` (`junkyard-robotics`, Python ≥ 3.11),
  Apache-2.0 code license and CC BY 4.0 data license.
- Pydantic v2 models for brick manifests, part records, Atlas mechanism records,
  vocabularies, `assembly.json` and generated-file sidecars, with JSON Schema export
  to `schemas/` (`python -m junkyard.models.export [--check]`).
- Vocabularies: 84 functions with natural-language aliases, 15 port types,
  9 actuator classes, 10 categories, 6 materials.
- Strict YAML loading (duplicate keys rejected) and a registry that validates every
  record, checks path/id agreement and resolves all cross-references, reporting
  every issue as `<file>: <location>: <message>`.
- `Ctx.spec()` and `MissingSpec` (invariant I2), plus a static check that
  generators never read `.specs` directly.
- Tests: 40 invalid fixtures with expected messages, reference-resolution cases,
  vocabulary checks, schema drift, invariants I1 and I2.
- CI: ruff, schema drift, catalog load, pytest on Python 3.11 and 3.12.
- Docs: `CLAUDE.md`, `docs/decisions/` (D1–D14, O1–O3, M1 defaults),
  `docs/human-tasks.md`, `docs/next-product-hooks.md`, doc stubs.
