# Changelog

All notable changes to this project are documented here.

## [Unreleased]

## [0.3.0] - Command line screenshot and shared checks

### Added

- A screenshot of the command line in the README, in the eight languages, from a real run with made-up sample data.

### Changed

- The README files in the eight languages state the current number of automated tests, 465.
- The identity module is the current shared copy.
- The lock of the shared tools records the current text of `tools/status_lights.py` and `tools/universal_readme_check.py`.
- The name and e-mail of the author are now in the file headers.

## [0.2.9] - Current shared tools and README, no scheduled workflows

- **The shared project tool is refreshed:** `doctor` counts a CHANGELOG note written right under the version heading, and the ecosystem release check reports a clear problem when `repositories` is not a list.
- **The README is regenerated from its source:** the iOS app is listed as SwiftUI in the related repositories, in the eight languages.

- **The shared tool lock no longer names the removed workflow:** `tools/shared_tools.lock.json` drops `dashboard-dispatch.yml`, which is not part of the repository any more.

- **No workflow runs on a timer any more:** the scheduled triggers (and the notice sent to the central dashboard, where there was one) are removed, so GitHub Actions only works on the software of this repository when it changes or when a person starts it.

## [0.2.8] - Hardening and fixes

- **A token is no longer sent on to another address by a redirect:** requests that carry a credential followed a `3xx` answer and took the `Authorization` header with them, even to another host. A redirect is now an error: give the final address in the configuration.

- **A web page can no longer use this service through the browser of its own machine:** with no token configured, a page opened on the same computer could point its domain at 127.0.0.1 (DNS rebinding) and read from and post to the API. While the service listens on loopback with no token, a request whose `Host` or `Origin` header does not name this machine now gets `421`; `HYDRA_UMC_VISUAL_SERVOING_API_ALLOWED_HOSTS` lists other names to accept (comma separated). A service with a token is not affected.

- **A number too large for a float is refused instead of failing with an overflow:** every check of a finite number now goes through one helper, and a test keeps `math.isfinite` from being called anywhere else in the package.

- **The coverage floor of the tests follows the measured value:** it goes from 93 to 95 percent, so a drop in the coverage of the tests is caught by the CI.

## [0.2.7]

- **A command says whether it went through the safety gate:** every velocity command carries `gate`, `passed` for the ones of `POST /request` and the request step of a session (also its zero command) and `none` for the routes without a gate. The field is the optional one of the VelocityCommand contract of the SDK.

- **Token and password files saved with a byte order mark are read:** a file written by an editor of Windows as "UTF-8 with BOM" kept the mark in front of the secret, so the credential was refused or could not be sent in a header. The mark is dropped now; a file in another encoding (UTF-16) is refused with a clear message. The same holds for the identity key file of the server (shared module of the SDK).
- **A cut answer of SAFETY-ZONES means not reachable:** an answer cut in the middle, or one that is not HTTP, escaped as an unhandled error instead of being reported as a verdict that cannot be read.

## [0.2.6]

- **`serve --gated-only` closes the routes that take no safety state, and `serve --require-safety-zones` refuses to start without SAFETY-ZONES:** both are off by default. With the first, `/correct`, `/ibvs/correct` and the `correct` step of a session answer `403` (`gate-required`) and only the routes that carry a safety state stay; with the second, a service with no SAFETY-ZONES address stops with exit code `2` instead of believing the safety state the caller sends. Tests cover both.

- **The SDK pin and the shared tools are up to date:** the SDK dependency names the newest release tag, and the shared tools are the canonical copies again.
- **A visible simulation bench:** the bench of the loop (a simulated tool with delay, lag, noise, missed vision and a tool that moves less than told) now has its own workflow, "Simulation bench", which runs it on every change together with the session, the image-based servoing and the safety service integration, and `docs/SIMULATION.md` describes it. `tests/test_simulation_bench.py` runs the bench over forty cells of faults drawn from a fixed seed and states what must hold in every one: the speed of the tool never passes the limits of the session, nothing is not a number, a camera that never sees the target leaves the tool still, more noise never helps, a longer delay never settles sooner, and a gain the session refuses is reported as refused. The manifest now declares the evidence level `simulator`.
- **The coverage of the tests is measured on every change:** the workflow "Coverage floor" runs the whole suite under line and branch coverage and fails when it falls under 93 %.
- **The metrics text is tested at its edges:** `tests/test_service_metrics_edges.py` checks the labels, the escaping and the health of the service when a check fails.

- Build version synchronized with `hydra-umc.project.json` and the repository-native version source.

## [0.2.5] - More tests of the command line, the identity and the Hailo boundary

- **README: the platform statement:** a note says that where the README speaks of the CM5 it means the pilot bench that runs today, and that the target platform of HYDRA-UMC, an NVIDIA Jetson Orin NX 16 GB, is a design that has not been built or tested.
- **The command line is tested in the same process:** `tests/test_main_commands.py` (20 tests) calls `main()` directly, so the coverage run sees it (the earlier CLI tests run a child process). It checks `correct` (including a pose that does not parse), `request` (accepted, inhibited with 2, rejected with 1, values the request cannot hold), `bench` (JSON with and without the trace, limits not met, a bad file, the gain sweep), a configuration file that cannot be used, and every refusal of `serve` before the port is bound (limits, token, address, identity key, policy sections, SAFETY-ZONES client, a verified verdict without a SAFETY-ZONES address), plus the normal start with the switches off and with all of them on. The HTTP server is a stand-in: nothing listens. Coverage of `main.py` 58 to 99 %.
- **The identity of the server is tested at its edges:** `tests/test_server_identity_edges.py` (60 tests) checks every reason a token is refused (shape, header, algorithm, signature, expiry, claims), the key files, the choice of key by flag or environment, the decision of `accepts` for each method and role, and the probe and its command line against a small local service. Line coverage of `server_identity.py` goes from 76 % to 98 %.

- **The Hailo boundary is tested end to end against a stand-in `hailo_platform`:** `tests/test_hailo_runtime_fake_device.py` loads a pose model from a stand-in, builds it from the verified bytes without reopening the path, refuses empty bytes and bytes that do not match the checksum of the registry before the device is touched, and refuses any number of streams other than one in and one out. Simulator evidence only; a real compiled model and a real Hailo-8 are still untried.
- **The build test of the repository compiles only on CI or when allowed:** for the stacks that compile (`rust`, `go`, `android`, `flutter`, `firmware-c`), `tools/build_test.py` prints `BUILD_TEST=SKIPPED` with exit status 2 on a plain PC, never a pass; `ALLOW_LOCAL_BUILD=1` allows it and a CI runner always may. The `python` and `node` stacks are not locked.

## [0.2.4] - The identity of HYDRA-UMC-SERVER, off by default (serve --identity-key-file FILE, or HYDRAUMCVISUALSERVOINGAPIIDENTITYKEYFILE): the service verifies the signed token (HS256 JWT with exp, username and role) that the server... (and 2 more changes)

- **The identity of HYDRA-UMC-SERVER, off by default (`serve --identity-key-file FILE`, or `HYDRA_UMC_VISUAL_SERVOING_API_IDENTITY_KEY_FILE`):** the service verifies the signed token (HS256 JWT with `exp`, `username` and `role`) that the server issues at login and accepts it next to its own token. A viewer may read but not change, and a request with no credential is refused even on loopback, `GET /health` and `GET /stats` included: nothing is open. An address that is not loopback no longer needs a token of the service. The key is the signing key of the server, read from a file that only the group of the service may read, at least 32 characters; without the switch nothing changes. `server_identity.py` is the canonical copy of the SDK, and `python -m hydra_umc_visual_servoing_api.server_identity probe --port PORT` is the probe of a container, which signs a short-lived token of its own with the same key file.

- **The manifest declares the uniform `GET /health` route:** `service.health_path` is `/health` now. The route stays closed (404) until the service switch opens it, and the health checks of the server and of the family ask `/stats` after a 404 on `/health`.

- **A uniform `GET /health`, closed by default:** `serve --health-open` (or `HYDRA_UMC_VISUAL_SERVOING_API_HEALTH_OPEN=1`) makes the service answer `GET /health` with `{"status": "ok", "service": ..., "version": ...}`, the same body in every service of the family, so a watchdog reads the health of any of them the same way. Without the switch the route answers `404` like a route that does not exist. A caller that is not on loopback must present the bearer token of the service (a service started without a token never answers one). The body carries no path, configuration or secret; the health path the manifest declares does not change.

## [0.2.3] - The request and the command follow the contracts of the SDK, a bench that closes the loop against a simulated tool, the signed verdict of SAFETY-ZONES can be required and GET /metrics

- **The request and the command follow the contracts of the SDK:** every command the service sends (`/correct`, `/request`, `/ibvs/correct` and the steps of a session) now carries `schema_version: "1.0"` next to `vx` to `wyaw`, `hold`, `issued_at_ms`, `valid_for_ms`, `seq` and `frame_id`, and is checked against the `VelocityCommand` contract before it is sent (a frame id from an older caller that is not a plain identifier is kept as it came). A `/request` or session request that declares `schema_version` is checked against the `VisualTargetRequest` contract first (closed object, poses as objects, `safety_state` one of `READY`, `INHIBITED`, `FAULT`, `SAFE_STOP`, or the state object with its timestamp, which is checked by its `state`; the limits a caller may tighten and the tolerances may sit next to the fields) and a message that does not fit is a `400` with the reason. A request without `schema_version` is handled as before unless the service is started with `--require-contract` (off by default). `contract.py` also has `command_is_current`, which a consumer uses to stop on a late command; a test compares the constants with the SDK checkout when it sits next to this repository.
- **A bench that closes the loop against a simulated tool (`bench --bench-config FILE`):** every number comes from the file. The tool integrates the commands it receives after a delay and through a first-order lag, moves `velocity_scale` of what it is told, ignores a command once its validity has passed, and the measured pose has Gaussian noise and may be missed (the session is told that vision was lost); the clock is simulated, so a run takes no real time and gives the same numbers for the same seed. The result has the time to settle, the overshoot, the peak speeds and accelerations, the states of the session and a verdict against the limits of the file; `--sweep` repeats the run for `sweep.gains` and reports a gain that the session refuses (K*T too high) as refused. Exit code `0` when the run meets the limits, `1` when it does not, `2` for a bad file. It is a kinematic model in Cartesian space, not the digital twin: coupling it to HYDRA-UMC-TWIN, PHYSICS-REPLICA and the interlock of HIL-BRIDGE needs a Cartesian command interface of the twin that does not exist yet.
- **`GET /metrics` in the text format of Prometheus:** the version, the uptime, the responses by class of status (2xx to 5xx) and the health, the aggregate of the checks of the service; only numbers about the service, never a path, an address, a token or a body. Behind the bearer token when the service has one. The code is the canonical `service_metrics.py` of HYDRA-UMC-SDK, copied byte for byte. 4 tests against a real server.

- **The signed verdict of SAFETY-ZONES can be required (off by default):** `safety_state_verification` in the configuration file (`enabled`, `alg` hmac or ed25519, `key_file`, `key_id`, `max_age_ms`) makes the service act only on a verdict read from SAFETY-ZONES that carries `sdkSafetyStateSignature`, is signed with the expected algorithm and key id, is not older than `max_age_ms` and not older than one already read. A verdict that is unsigned, forged, signed with the other algorithm, expired or replayed is `INHIBITED`. The same verdict read again while it is fresh is not a replay. It needs `--safety-zones-url` (the start fails without it) and, for Ed25519, the `cryptography` package.
## [0.2.2] - Image-based servoing and a record of the corrections, both off by default, the orientation error as a real rotation and the safety state asked of the safety zones service

- **A record of the corrections for tuning offline (off by default):** with `servo_log.file` set in `configs/visual-servoing.json`, every correction that `POST /request` decides appends one JSON line (instant, frame id, outcome and reason, the norms of the pose error, the command and whether it was held, and how long the decision took). No image, pose values or token are written, and a file that cannot be written never stops a correction. Nothing is written while the file name is empty.

- **Image-based servoing (off by default):** with `ibvs.enabled` true in `configs/visual-servoing.json` (`ibvs.damping`, 0.0001 by default), `POST /ibvs/correct` closes the loop on features in the image instead of on a pose. It takes 3 to 32 `features` and their `desired` positions in normalized image coordinates and the `depth` in metres (one value or one per point), builds the interaction matrix, solves the damped least squares for the camera velocity and bounds it like `/correct` (the server's own limits, direction kept); the answer is a camera-frame command that is zero and held once the rms feature error is within `feature_tol` (0.002). Tested against the projection geometry and with a simulated camera that converges from an offset and from a turn; the route answers 404 while the switch is off.

- **The systemd unit asks the safety zones service by default:** `systemd/hydra-umc-visual-servoing-api.service` sets `HYDRA_UMC_SAFETY_ZONES_URL=http://127.0.0.1:8108` and starts the service with `--safety-zones-url`, so a deployed instance takes the verdict from HYDRA-UMC-SAFETY-ZONES and ignores the `safety_state` of the caller (no answer, an error or an old verdict is `INHIBITED`). `/etc/hydra-umc/visual-servoing-api.env` can change the address or add the token; the option stays off by default when the service is run by hand.
- **The orientation error is a real rotation (quaternions):** the angular part of the pose error is now the rotation that takes the current orientation to the target one by the shortest way, computed with unit quaternions, instead of the difference of Euler angles. It is given as a rotation vector (axis times angle) about the axes of the robot base or of the tool; `droll`, `dpitch` and `dyaw` keep their places in the answer but are now the three components of that vector, and their names are obsolete (`rotation_vector` on the error reads them as such). A pose may be given as a quaternion: `x,y,z,qw,qx,qy,qz` (text or list) or an object with `position` and `orientation` (the shape of the ecosystem pose contract); a quaternion that is not of length 1 is refused. The measured pose is filtered on the quaternion. `configs/visual-servoing.json` (`--config FILE` on `correct`, `request` and `serve`, or `HYDRA_UMC_VISUAL_SERVOING_CONFIG`) chooses `orientation.error` (`quaternion`, or the earlier `euler` difference, obsolete) and `orientation.frame` (`base` or `tool`).

- **The safety state can be asked of the safety zones service:** `serve --safety-zones-url URL` (or `HYDRA_UMC_SAFETY_ZONES_URL`, with `--safety-zones-token-file` and `--safety-zones-timeout-ms`) makes the service read the latest verdict of `HYDRA-UMC-SAFETY-ZONES` (`GET /state`) and ignore the `safety_state` a caller sends; no answer, an old verdict or an error is `INHIBITED`. A request then carries `captured_at_utc` and the service computes the age of the detection itself. Off by default. 14 new tests (208 in all).

## [0.2.1] - A correction needs a recent safety state and the pose model is built from the verified bytes

- **A correction needs a recent SafetyState object:** `POST /request` and a session's `request` step now read `safety_state` as the SafetyState object (`state` and `timestamp_utc`) and answer `INHIBITED` when it has no time, is malformed, lies in the future or is older than `--max-safety-age-ms` (default 1000). A bare string such as `READY`, which says nothing about when it was true, is refused too unless the service is started with `--accept-legacy-safety-string` (off by default). The checks fail closed: anything unusable is `INHIBITED`, never `READY`.

- **The pose model can be built from the bytes the registry verified:** `load_hailo_pose_model(..., hef_bytes=..., expected_sha256=...)` builds the HEF from the bytes that `HYDRA-UMC-DETECTION-HEF` read and checked (`safe_load(..., keep_bytes=True)`) and never reopens the path, so a file replaced after the check cannot be what runs; the bytes are hashed again when a checksum is given, and empty or different bytes raise `ModelIntegrityError`. Without `hef_bytes` the path is opened as before. The servoing sessions of the HTTP routes already hold the filter, dead band, acceleration limit and vision timeout, so the second controller class that had been added is removed.
- **The notes of the project manifest no longer carry a hand-written test count:** the counts went out of date at every change; the number of tests is stated by the README, which is checked against the code.
- **README in the universal layout:** the README and its seven translations follow the layout that the four families share (22 sections in a fixed order), with an architecture picture and a repository-structure picture drawn from `docs/architecture.json` and `docs/structure.json`; the CI validator checks both pictures and the file tree.

- **The layout of the README is checked in the CI:** the validator runs `tools/universal_readme_check.py` and lists, as a warning, what differs from the universal layout of the README.

## [0.2.0] - A servoing loop with memory and optional Bearer token for the HTTP API

- **A servoing loop with memory.** `session.py`: a session has a nominal period and a gain checked against it (`K*T` above 0.5 is refused: above 1 the loop overshoots, above 2 it diverges), a filter on the measured pose (angles along the shortest turn), a dead band with hysteresis, limits on acceleration, and a vision timeout after which the command is zero and the next one starts from rest. `POST /sessions`, `POST /sessions/<id>/correct`, `POST /sessions/<id>/request` (through the same safety gate as `POST /request`, with an explicit zero when it refuses), `POST /sessions/<id>/vision-lost` and `DELETE /sessions/<id>` (at most 8 sessions, idle ones dropped after five minutes); a session may ask for less than the service's limits allow, never more. Tested in closed loop against a simulated integrator with delay and noise: convergence without overshoot at the default gain with up to two periods of delay, no chatter at the edge of the tolerance, acceleration limit respected, loss of detection gives zero. The README says that 5 of the tests need the sibling SAFETY-ZONES checkout and are skipped without it.
- **Optional Bearer token for the HTTP API.** `serve --token-file FILE` (or `HYDRA_UMC_VISUAL_SERVOING_TOKEN`, at least 16 characters) makes every request carry `Authorization: Bearer <token>` (constant-time comparison); only `GET /stats`, the health path of the manifest, stays open. On loopback no token is needed; any other address is refused at start without one.
- **A pose in a request may be a list or an object as well as the string**: `POST /correct` and `POST /request` take `current` and `target` as `"x,y,z,roll,pitch,yaw"`, as a list of six numbers in that order, or as an object with exactly the keys `x`, `y`, `z`, `roll`, `pitch` and `yaw` (`Pose6D.coerce`). Values must be numbers (not text, not booleans) and finite; a missing or unknown key is a `400` that names it. The string form and the command line are unchanged. 6 new tests (134 in all).
- The manifest declares the health route of the service (`/stats`), so the service registry, the ecosystem status of the server and the watchdog know where to probe it.
- Building no longer changes the version; raising it is the explicit `bump` command (`python tools/hydra_project_tool.py bump`). The build scripts only report the version they built, and CI fails if a build script runs a bump.
- The build and run scripts use the Python of the `.venv` directly instead of an activate script, and create the venv with the `py` launcher when there is one; CI fails if a script activates a venv.
- The banner follows the animated style of the ecosystem banners, with the name, the kind and the technologies of the project.
- Added `tools/hydra_project_tool.py`: the same `validate`, `test`, `version`, `status` and `bump` commands in every repository. The checks run with `HYDRA_UMC_CI=1` and fail if the version changes; only `bump` changes it.

## [0.1.9]

- Maturity is functional: nothing here has been verified on real hardware yet.
- The READMEs say, in the eight languages, what is planned and what has only been tested against fakes, emulators or fixtures, and carry a short safety and security status note.

## [0.1.8]

- Build version synchronized with `hydra-umc.project.json` and the repository-native version source.
- The licence is written as GPL-3.0-or-later in every header and in the package metadata.

## [0.1.7]

- Build version synchronized with `hydra-umc.project.json` and the repository-native version source.
- Every SPDX identifier, file header, the package metadata, the service units and the README licence line now say GPL-3.0-or-later consistently (the LICENSE file keeps the full GPL-3.0 text).

## [0.1.6] - Safety limits fixed by the service, explicit zero commands, frame reuse refused

- **The safety policy is fixed by the service, not by the caller:** the minimum confidence, maximum data age, maximum gain, maximum linear and angular speed and command validity are now set when the service starts (`serve --min-confidence ... --max-linear-speed ...`, with conservative defaults: 0.25 m/s, 0.5 rad/s, gain 2). A request body could previously send `min_confidence: 0` and `max_data_age_ms: 1e300` and have any reading authorised; it can now only tighten the limits, and asking for something looser answers `400`.
- **Commands are always bounded:** speed saturation is on by default in the service and in the CLI (`correct`/`request` default to the same limits), instead of being optional.
- **A command never means "keep going":** a refused request, a rejected frame or a converged pose now returns an explicit zero command with `"hold": true` instead of `null`, and every command carries `issued_at_ms`, `valid_for_ms`, `seq` and `frame_id`; the consumer must stop when no newer valid command arrives in time. The same `frame_id` cannot produce a second accepted command.
- **Stricter request parsing:** booleans and strings are no longer accepted as numbers for any field of `/correct` and `/request`.
- **The CLI reports bad values:** `correct --gain 0` or a zero speed limit ends with a message and exit code 1 instead of a traceback.
- **Docs:** the README (all languages) says who sets the limits, the command contract and what is not done yet (Euler-angle error, no hand-eye calibration, no loop memory); internal tracking codes are removed from the manifest and comments (128 tests).

## [0.1.5] - Idle connections dropped, Portuguese README

- **Idle connections are dropped:** the HTTP handler had no connection timeout, so a client that opened a connection and sent nothing held a handler thread forever. A silent client is now dropped after 15 seconds; the limit covers socket I/O only, never the time a correction takes.
- **Tests:** a new test covers the dropped idle connection (115 tests).
- **Docs:** the README test counts (104 and 114, which disagreed with each other) are corrected, and a README in Portuguese (`README_por.md`) joins the other translations.

## [0.1.4] - Requests can be refused on a stale calibration

- A request may name the calibration behind its camera-to-robot transform
  (`calibration_version`, `calibration_age_days`). A policy that sets
  `max_calibration_age_days` (also accepted by `POST /request`) rejects a request that names
  no calibration or one that is older than the limit, quoting the version in the reason. The
  boundary is inclusive, an unready cell still inhibits first, and a policy that does not set
  the limit behaves exactly as before. Six new tests.

## [0.1.3] - Fixed a real gap in the HYDRA-UMC-SAFETY-ZONES integration test

- **`tests/test_safety_zones_integration.py`**: HYDRA-UMC-SAFETY-ZONES'
  own observer-health fail-safe fix (a missing `"observation"` field on `POST /check`
  always resolves to `INHIBITED`, before its own breach-level logic ever
  runs) was never reflected here - every scenario in this test omitted
  that field, so the warning/danger-breach assertions were passing
  against `INHIBITED` for the wrong reason (no observer evidence at all)
  rather than the real zone-breach severity this test claims to check.
  The danger-breach case in particular never actually reached
  `SAFE_STOP`. Every real `/check` call now supplies a fresh, active
  `observation`, and a new dedicated test covers the missing-observation
  fail-safe explicitly, so that real behavior stays covered now that the
  other tests no longer trigger it by accident. 5/5 passing (was 4, one
  new).

## [0.1.2] - bounded request bodies, real pytest in CI

- **`api.py`'s `_read_json_body()` now caps request bodies** (`MAX_BODY_BYTES`,
  1 MiB) - found on code review: this
  endpoint used to read `Content-Length` bytes with no upper bound before
  parsing, so a malformed or oversized header let a caller force unbounded
  memory buffering. An over-limit request is drained (up to `DRAIN_CAP_BYTES`)
  before the clean 400 is sent, avoiding a real `ConnectionAbortedError` race
  where the client's own send() is still in flight when the handler closes
  the connection - same root cause and same fix already shipped for this
  exact gap in HYDRA-UMC-ANOMALY-DETECTOR. New end-to-end regression test
  against a live server, not just the helper function in isolation.
- **`.github/workflows/ci.yml`** - the real `tests/` pytest suite is now
  actually installed and run in CI, matching the fix already landed in
  sibling repos this session. This repo's own baseline workflow only ever
  compile-checked (`py_compile`) `.py` files - it never ran `pytest`, so a
  regression in `tests/` could be merged without CI ever failing. CI-only
  fix, no runtime code changed, no version bump.

## [0.1.1] - NaN visual-data age could authorize a correction

- `VisualTargetRequest`/`AuthorizationPolicy`'s own construction-time
  checks for `confidence`/`data_age_ms`/`min_confidence`/`max_data_age_ms`
  used bare `< 0`/`<= 0` comparisons for some fields - NaN fails every
  ordering comparison, so a NaN `data_age_ms` sailed through both that
  check AND `authorize_correction()`'s own `data_age_ms >
  max_data_age_ms` freshness gate (`NaN > x` is always false), silently
  authorizing a correction from visual data of unknown real freshness. A
  NaN `max_data_age_ms` policy value was worse still: it would have
  disabled the freshness gate entirely, for every request, forever.
- Add `_require_finite_real()`: rejects NaN, +/-Infinity, and `bool`
  (a subclass of `int` in Python - `True`/`False` would otherwise
  silently pass as `1.0`/a valid non-negative age) before any of the
  existing range checks run. Applied to all 4 fields; legitimate finite
  boundary values keep behaving exactly as before.
- Add regression coverage confirmed to fail without the fix and pass
  with it, including the exact scenario above (a NaN `data_age_ms`/
  `max_data_age_ms` never reaching `authorize_correction()` at all).

## [0.1.0] - Real safety_state validation + a real end-to-end HYDRA-UMC-SAFETY-ZONES integration test

`authorization.py`'s own docstring already said `VisualTargetRequest.
safety_state` "intentionally reuses [the SDK's] exact vocabulary so a
caller wiring a real SafetyState feed in later doesn't have to
translate" - but nothing ever validated that a caller actually did.
Any non-empty string passed the old check, so a caller integration bug
(a typo, a stale value, or - the real one found this pass, see
`HYDRA-UMC-SAFETY-ZONES`'s own CHANGELOG - a service that never emitted
the SDK's own vocabulary at all) was silently indistinguishable from a
real `INHIBITED`/`FAULT`/`SAFE_STOP` safety block. `VisualTargetRequest.
__post_init__` now rejects any `safety_state` outside the real
`SDK_SAFETY_STATES` enum (`READY`/`INHIBITED`/`FAULT`/`SAFE_STOP`) with
its own distinct `ValueError`.

New `tests/test_safety_zones_integration.py`: starts the real
`HYDRA-UMC-SAFETY-ZONES` HTTP server (a real sibling repo/venv, not
vendored or reimplemented here - skips if that checkout isn't present),
feeds it real zones/detections scenarios, and feeds the exact
`sdkSafetyState.state` string it emits back into this repo's own
`authorize_correction()` - proving the full real chain (ready/warning/
danger/expired-calibration, all 4) instead of each repo only ever
trusting the other's own unit tests in isolation.

## [0.0.9] - default loopback port moved off a real collision

Found deploying this service alongside `HYDRA-UMC-VOICE-UI` on the same
CM5 for the first time: both hardcoded the exact same default loopback
port (`8091`), so whichever service started second crash-looped forever
with "Address already in use" - a real conflict, not a hypothetical one.
Moved this API's own default (CLI flag, systemd unit, Dockerfile, CLI
reference) to `8116`, the next free slot after this ecosystem's own
8090-8115 loopback API range. `HYDRA-UMC-VOICE-UI` keeps `8091`, which is
the one referenced elsewhere across the ecosystem's own deployment docs.

## [0.0.8] - A non-object JSON body and extreme-but-finite poses no longer crash the handler

Found on code review, both P1:

- **.** A syntactically valid JSON body whose top level wasn't
  an object - `[]`, `null`, a bare string, a bare number - parsed
  successfully (so the existing `except (json.JSONDecodeError,
  ValueError)` never caught it), then crashed the handler thread with
  an uncaught `TypeError` from `body["current"]` - no HTTP response
  reached the client at all. `do_POST` now checks `isinstance(body,
  dict)` once, centrally, right after parsing, and returns a real 400
  instead.
- **.** `_clamp_vector`'s norm was `sqrt(sum(c**2))` - squaring
  a perfectly finite but extreme component (~1e200) overflows a float,
  and Python raises `OverflowError` for that specific case (unlike most
  float arithmetic, which silently returns `inf`). Switched to
  `math.hypot`, which computes the same Euclidean norm without that
  intermediate overflow - applied to `PoseError.linear_norm`/
  `angular_norm` too. That alone wasn't the whole fix: subtracting two
  individually-valid, extreme poses can still silently overflow to
  `inf` (`compute_pose_error` now rejects a non-finite result
  immediately, protecting every consumer of `PoseError`), and gain
  applied to an extreme delta - or an `inf * 0.0` from a subsequent
  clamp scale - can still produce `inf`/`NaN` even when clamping is
  requested, or reach the client untouched when no `max_*_speed` was
  given at all (`_clamp_vector` used to short-circuit without checking
  anything in that case). `compute_velocity_command` now explicitly
  rejects a non-finite linear or angular result before returning it -
  the real, final safety net a 200 response with a `NaN`/`inf` velocity
  command would otherwise have slipped past.
- 9 new tests across `test_servo.py` (the exact overflow-to-infinite
  subtraction, hypot not raising `OverflowError` for an extreme finite
  component, both the no-clamp and clamp-produces-NaN cases) and
  `test_api.py` (all 4 non-object JSON bodies over a real running
  server, plus confirming the server still serves a valid request
  afterward).

Verified with `pytest tests/` (79/79 PASS, this repo's own real test
command).

## [0.0.7] - finite, directional servo safety bounds + a real crash fixed in POST /request

- **`pose.py` / `servo.py`** - parsed poses reject `NaN` and infinity; gain,
  speed limits and convergence tolerances now require finite positive values.
  A negative speed limit can no longer invert a correction vector and a
  non-finite gain cannot create an unsafe velocity command.
- **Real bug fixed in `api.py`**: `POST /request` parsed `gain`,
  `max_linear_speed` and `max_angular_speed` from the request body
  *after* the try/except that turns a malformed field into a clean `400`
  - unlike `POST /correct`, which already did this correctly. A
  non-numeric `gain` (e.g. `"gain": "fast"`) raised an uncaught
  `ValueError` in the handler thread, closing the connection with no
  HTTP response at all instead of a `400`. Confirmed live against a
  real running server before and after the fix. Fixed by moving the
  parse/call inside the existing try/except, matching `_handle_correct`'s
  shape; new regression test in `tests/test_api.py`.
- Added regression tests for non-finite poses, gains and bounds.

## [0.0.6]

- **New real `Dockerfile`**, closing the real gap HYDRA-UMC-VISION-NODE's
  own `docker-compose.yml` named ("still skeleton-stage... no Dockerfile
  of their own"). Same `--addr`/`--port` CLI the real CM5 systemd unit
  (`systemd/hydra-umc-visual-servoing-api.service`) already runs, bound
  to `0.0.0.0` instead of `127.0.0.1` (the container's own network
  namespace is the real isolation boundary here, not the loopback
  bind), non-root. Not build-tested (no Docker runtime on this dev
  machine) - every path/flag matches the one already verified live on
  the real CM5.

## [0.0.5] - Real v0: JSON/HTTP server mode, plus CM5 deployment

- **`api.py`** (new) - `POST /correct` and `POST /request` reach the
  exact same `servo.py`/`authorization.py` functions the CLI's
  `correct`/`request` subcommands already run, over a real stdlib
  `ThreadingHTTPServer`, reusing `Pose6D.parse`'s exact
  "x,y,z,roll,pitch,yaw" string format rather than inventing a second
  pose encoding to keep in sync. `/request`'s `INHIBITED`/`REJECTED`/
  `ACCEPTED` outcomes are all real, correctly-computed decisions, not
  server errors - the route answers 200 for all three; 400 is reserved
  for a genuinely malformed request body. Real gap this closes: this
  project's own logic was only ever reachable as a one-shot CLI, with no
  way for HYDRA-UMC-SERVER or any other real caller to reach it.
- **`main.py`** - new `serve` subcommand (`--addr`/`--port`, default
  `127.0.0.1:8091`).
- **`systemd/hydra-umc-visual-servoing-api.service`** (new) - loopback-
  only unit for `HYDRA-UMC-OS/provisioning/install_visual_servoing_api.sh`
  (new, that repo), same stdlib "copy src/ + PYTHONPATH" shape as
  `install_datalake.sh` - this project is genuinely stdlib-only Python.
- 13 new tests (`tests/test_api.py`, real end-to-end HTTP against a real
  socket) - 68 total.

## [0.0.4] - Real HailoRT integration boundary, prepared ahead of the Hailo-8 module

- **Added `src/hydra_umc_visual_servoing_api/hailo_runtime.py`** (new) -
  a real HailoRT (`hailo_platform`) integration boundary, so this API is
  ready to actually consume a real Hailo-8 pose estimate the moment a
  real module is attached, rather than starting that work from zero
  then. `open_vdevice()` and `load_hailo_pose_model()` are written
  against the real, confirmed HailoRT Python API (`VDevice`, `HEF`,
  `ConfigureParams.create_from_hef(..., interface=HailoStreamInterface.PCIe)`),
  lazily imported (same pattern as this ecosystem's other real hardware
  transports) so this development machine, which has no `hailort`
  installed, degrades to a clear `HailoNotAvailableError` instead of a
  bare `ImportError`. `hailo_output_to_pose()` adapts a real
  `InferVStreams` inference result into this project's own `Pose6D` -
  the exact shape `servo.py`'s `compute_pose_error()` already consumes -
  and needs no real hailort to exercise, fully unit-tested against
  plain-list fakes standing in for a real numpy-backed result. `hailort`
  added as a new `[project.optional-dependencies]` extra (`pip install
  .[hailo]`); never required. 7 new tests (57 total). Actually running
  inference still needs a real compiled pose-estimation `.hef` and a
  physical Hailo-8 module, both future work - but consuming one, once it
  exists, is no longer unwritten code.

## [0.0.3] - Real v0: safety-gated authorization for visual corrections

- **`src/hydra_umc_visual_servoing_api/authorization.py`** (new) - a
  decision layer in front of the existing pure-math correction law:
  `VisualTargetRequest` (current pose, target pose, frame id, detection
  confidence, data age in ms, upstream `safety_state`) and
  `AuthorizationPolicy` (`min_confidence`, `max_data_age_ms`) feed
  `authorize_correction()`, which checks the safety precondition FIRST
  (`safety_state != "READY"` -> `INHIBITED`, wins over everything else,
  reusing the HYDRA-UMC-SDK's `SafetyState` vocabulary as a plain string
  comparison rather than a runtime dependency), then confidence and data
  freshness (`REJECTED` on either), and only computes the real pose error
  and velocity command once all three pass (`ACCEPTED`). Boundary values
  (`confidence == min_confidence`, `data_age_ms == max_data_age_ms`) count
  as valid, matching the inclusive-boundary convention already used in
  HYDRA-UMC-SAFETY-ZONES.
- **`main.py`** - new `request --current X --target X --frame-id ID
  --confidence C --data-age-ms MS --safety-state STATE
  [--min-confidence C] [--max-data-age-ms MS] [--gain G]
  [--max-linear-speed V] [--max-angular-speed W]` subcommand added
  alongside the existing `correct` (left unchanged - `correct` stays the
  low-level pure-math utility; `request` is the safety-gated,
  camera-facing entry point). Exit codes: 0 (`ACCEPTED`), 1 (`REJECTED`),
  2 (`INHIBITED`).
- 20 new tests (`test_authorization.py`) plus 5 new CLI tests for the
  `request` subcommand in `test_cli.py`. 40 tests total.
- Still out of scope, and unchanged from the diagram below: real 6-DOF
  pose *estimation* (needs the Hailo-8 NPU) and the low-latency gRPC
  feed towards the HYDRA-UMC core.

## [0.0.2] - Real v0: PBVS pose-error and velocity-command correction law

- **`src/hydra_umc_visual_servoing_api/pose.py`** - `Pose6D` (x, y, z,
  roll, pitch, yaw), parsed from a `"x,y,z,roll,pitch,yaw"` string.
- **`src/hydra_umc_visual_servoing_api/servo.py`** - the real
  "Error Calculation (Pose Delta)" step from the servoing loop diagram
  below: `compute_pose_error()` (angular components wrapped to the
  shortest turn, so e.g. 3 rad -> -3 rad is a small step through pi, not
  the long way around), `compute_velocity_command()` (proportional
  control law, with direction-preserving linear/angular speed clamping),
  and `is_converged()`.
- **`main.py`** - new `correct --current X --target X [--gain G]
  [--max-linear-speed V] [--max-angular-speed W] [--linear-tol T]
  [--angular-tol T]` subcommand; prints the pose error, the resulting
  velocity command, and whether the pose has converged.
- 15 tests (`test_pose.py`, `test_servo.py`, `test_cli.py`).
- `pyproject.toml` - added a `dev` extra (`pytest`).
- `build.sh`/`build.bat` - fixed the version-bump step ordering (the
  manifest sync must run after, not before, the version bump, or the
  manifest ends up one version behind), added the real test-suite step,
  and the no-autoclose-on-double-click behavior common to the rest of
  the ecosystem's scripts.
- `run.sh`/`run.bat` - now forward CLI arguments through to the entry
  point instead of ignoring them.
- Still out of scope, and unchanged from the diagram below: real 6-DOF
  pose *estimation* (needs the Hailo-8 NPU) and the low-latency gRPC
  feed towards the HYDRA-UMC core.

## [0.0.1] - Initial scaffolding

- **`src/hydra_umc_visual_servoing_api/main.py`** - minimal real entry
  point (prints identity/version/role, exits 0). No servoing logic yet -
  6-DOF pose estimation, Eye-in-Hand/Eye-to-Hand error-delta calculation,
  and the low-latency feed towards the HYDRA-UMC core land in a later
  pass.
- **`pyproject.toml`** - packaging metadata, no runtime dependencies yet.
- **`bump_version.py`** - ecosystem-standard version bump script.
- **`build.sh` / `build.bat`**, **`run.sh` / `run.bat`** - venv creation,
  editable install, compile-check, and entry-point execution.
