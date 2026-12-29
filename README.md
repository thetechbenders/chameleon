# Chameleon

Chameleon is a development-stage firmware-in-the-loop regression toolkit for 3D printer ecosystems. It runs actual firmware against simulated hardware and compares the behavior of two pinned revisions through the same application interfaces.

The current stack connects **Marlin Native Simulator → serial2moon → Moonraker → Mainsail**. It checks whether a change works from the serial protocol through the browser. For example, a bridge can acknowledge a layer command while the dashboard still shows zero layers.

## Run the offline tests

Use Python 3.12 or later. From a checkout, run

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest -v
```

GitHub Actions runs this tier on Ubuntu with Python 3.14. Installation requires package access. The tests themselves run offline without Docker, printer firmware or a browser. A green workflow verifies runner logic only.

## Example — layer metadata

[The comparison profile](examples/layer-comparison.toml) exercises Mauricio Pessoa's [serial2moon implementation in PR #8](https://github.com/Lukas-Heiligenbrunner/serial2moon/pull/8). The historical results below apply to these exact commits.

|Target|Commit|Integration observations|
|---|---|---|
|Lukas-Heiligenbrunner/serial2moon|53a9ce7f9c98b2431665ef55127e484c98638881|16 passed, 12 expected layer failures|
|Mauker1/serial2moon|1260f2e122fa25d298a866cd64dbacc712fa8cce|28 passed|

The control left layer fields null. The candidate published layers 1 through 4 over HTTP and WebSocket and displayed them in Mainsail. Pause held 2 of 4. A later two-layer job showed its own count. Start, progress, pause, resume, cancellation and completion continued to work. The test used actual Marlin firmware in its native simulator. No physical printer was tested.

To repeat the comparison after setup, run `./chameleon compare --config examples/layer-comparison.toml`. The [connector profile](examples/connector.toml) selects the shorter core and browser run for the Marlin fork.

## Qualification boundaries

The reference environment was Linux x86_64. A fresh workspace on the same host reproduced the results using existing pinned simulator and container artifacts. Independent clean-host reproduction and cross-platform operation remain unqualified. The optional rebuild helper did not produce the reference executable. Browser selectors depend on the selected Mainsail version and layout. Only run reviewed sources in trusted directories. The runner provides no sandbox for hostile upstream code. Simulation cannot establish physical printer safety or production readiness.

## Integration quick start

Linux x86_64, Python 3.12+ (tested 3.14), Bash, curl, tar, Docker Engine with Compose v2 syntax and either Docker socket permission or existing sudo -n docker access. Allow 5 GiB free storage, 3 GiB available RAM minimum, preferably 8 GiB, and two CPU cores. Use a host with the Chromium system libraries available. No daemon is installed by this project.

For integration, create the environment and install the browser first.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

Provide the executable MarlinSimulator under CHAMELEON_DEPS (default .deps) and the runtime image identified by the example. They are external prerequisites. See the source route below for a new build. From an extracted copy in a writable directory, activate your environment and run

```bash
export CHAMELEON_DEPS="$HOME/chameleon-deps"
python3 -m unittest -v
./chameleon check
./chameleon prepare --config examples/layer-comparison.toml
# Substitute the printed run directory for RUN
./chameleon compare --run RUN
./chameleon report --run RUN
./chameleon stop --run RUN
./chameleon test --config examples/connector.toml
```

For a one-command fresh comparison use `./chameleon compare --config examples/layer-comparison.toml`. Prepared runs are single use. A report can also be regenerated from the evidence directory alone. Check verifies runtime and local resources. Preparation fetches and verifies archives, builds and runs locked tests. It never starts printer services. Standard output identifies the run. Exit 0 indicates no unexpected selected outcome, 1 unexpected behavior or invalid invocation, 2 blocked preparation or execution errors. Review individual rows even on success.

## Configuration contract

TOML examples are complete. Required scalar keys follow.

* project is a lowercase alphanumeric prefix starting with a letter, up to 12 characters. output is a single local directory name using letters, numbers, underscore or dash.
* port is the first loopback port, 1024–65534. subnet selects 172.29.N.0/28 and .16/28 with N from 1–253. Candidate adds one to port and N. Select unused ranges.
* jobs is an integer 1–8 for the 4 GiB builder. memory_mb (384–4096) and cpu (0.3–4) limit each application. The simulator has a separate 1400 MiB and 1.35 CPU cap.
* tiers is an array containing core and optionally browser, recovery and layers. Optional positive error_seconds enforces a maximum observed disconnect-to-error interval.
* rust, moonraker and mainsail are Docker references pinned by @sha256. runtime is a local image tag, runtime_id its sha256: identity. simulator_sha256 is the hex digest of the native executable.
* [Marlin], [Configurations], [MarlinSimUI], [baseline] and optional [candidate] each contain repo (GitHub owner/name), rev (40 lowercase hex characters, heads/branch or tags/tag), sha256 (64 lowercase hex characters for codeload tar.gz at the resolved SHA). Both bridge tables additionally require layers as a boolean. The candidate must declare true when testing layers. For a single-target test use baseline and set its actual expectation. Use distinct bridge commits.

Resolve a prospective ref on GitHub, download https://codeload.github.com/OWNER/REPO/tar.gz/SHA and verify its SHA-256 before adding it. The runner independently resolves explicit refs and rejects changed archive digests. Use immutable SHAs for repeat runs. CHAMELEON_DEPS can cache SHA.tgz files keyed by full commit and a Cargo registry/{index,cache} download snapshot. Only downloads are seeded. Each revision starts with empty compiler output and separate source, Cargo home and image. The image ID and live binary digest must match that role's records.

## Simulator source route

For a new host with PlatformIO, native compiler, SDL2, SDL2_net, GLM and OpenGL development files already available, select an empty CHAMELEON_DEPS and use `./simulator-build examples/layer-comparison.toml`. The helper applies the simulator profile in disposable sources. The pinned Marlin ini selects MarlinSimUI v26.12.24. Its source must match the selected UI archive. Do not assume arbitrary Marlin and UI combinations work. Build a separate runtime with `docker build -f templates/simulator -t my-simulator:local templates`. Record the resulting runtime tag, docker image inspect ID and simulator SHA-256 in your own TOML. Rebuild and re-pin whenever changing firmware inputs. Existing binaries cannot prove their own source origin. New builds may vary with compiler, PlatformIO libraries and distribution package availability. The reference run used verified prebuilt firmware and runtime. The optional new-host build path is unqualified.

## Evidence and semantics

See RUN/evidence/report.md, results.json, lock.json, config.toml and SHA256SUMS. Run `sha256sum -c SHA256SUMS` there. Each role has build.log, build.json, images.json, filtered serial and API logs, trial (JSON lines) and screenshots where available. Completed checks carry an evaluation boundary timestamp. Source observations in trial are individually timed in UTC. WS deltas omit unchanged fields. Explicit null and missing keys are distinct. Layer checks use ordered changes after start, never upload. L13 uses bridge peer-close time and host WS error observation. Scheduling and clock granularity affect this interval. Inspect down events separately for server readiness lag.

Core checks cover identification, thermals, coordinates, object discovery, initial subscription, deltas and L08/L09/L15 lifecycle. Marlin replies are firmware observations. Object names, progress and lifecycle are bridge translations. Capability fields and reported axis limits do not prove hardware support. Browser mode checks actual text, screenshots and tooltip-confirmed controls at 1440×960 in English. Recovery stops only the run simulator and verifies new communication and printing through the original subscription. Layers exercises interactive and file commands, two four-layer jobs, two independent two-layer jobs, plain and malformed jobs. L14 checks serial interception. G-code has no heat or intended extrusion.

|Status|Meaning|
|---|---|
|PASS|Observed requirement met|
|FAIL|Requirement missed, including partial layer behavior|
|EXPECTED_FAILURE|Known absent baseline layer behavior with null fields and serial rejection|
|UNEXPECTED_PASS|A negative expectation now succeeds, review the profile|
|UNSUPPORTED|Explicitly unavailable optional capability|
|BLOCKED|Missing prerequisite prevents assessment|
|NOT_RUN|Unselected or unreached|
|INFRASTRUCTURE_ERROR|Execution or evidence collection failed|

There is no score. A known baseline absence cannot exempt a positive candidate. Check role status for infrastructure failures, then the specific evidence. If Chromium is missing, browser checks are blocked. If layout changes, inspect screenshots and tooltips before changing selectors. A timeout or malformed stream is inconclusive. Check project ports, Docker subnet conflicts, image access, available space and build logs first.

## Operations and maintenance

Runner assigns a random project suffix and owner label to all containers, volumes and networks. It stops the stack and removes run volumes after each role. For interrupted runs stop the runner first, then use stop with its own trusted run directory. Ownership or Compose hash mismatch aborts automatic removal. Never use global prune. Evidence, source trees, compiler outputs and local bridge images remain until deliberately retired. Keep evidence before removing only your specific completed run and corresponding unused image tags. Do not share whole working directories.

To add a check, record a bounded observation in exercise.py, add its stable ID and predicate in assess.py and cover success, missing data and failure in test_runner.py. Keep baselines and candidates on the same fixture. Future integration could use a separate opt-in scheduled workflow on a disposable Linux worker after ownership and license review. See THIRD_PARTY_NOTICES.md.

## Project and license

See [architecture](ARCHITECTURE.md) and [contributing](CONTRIBUTING.md). Chameleon's original code, tests, fixtures and documentation use the [MIT License](LICENSE). The firmware, simulator UI, bridge, API and frontend retain their own licenses. See [third-party notices](THIRD_PARTY_NOTICES.md) for upstream credits.
