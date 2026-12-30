# Chameleon

Chameleon is an open-source firmware-in-the-loop regression toolkit for 3D printer ecosystems. It runs actual firmware against simulated hardware and compares the behavior of two pinned revisions through the same application interfaces.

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

Chameleon independently tested Mauricio Pessoa's layer metadata implementation for serial2moon with the [comparison profile](examples/layer-comparison.toml). The upstream PR merged on December 30, 2026, as [`8dc9f69`](https://github.com/Lukas-Heiligenbrunner/serial2moon/commit/8dc9f69e18f577e8d2410b2c11c13038d10c23bf). The historical results apply to the exact revisions in the table. [serial2moon PR #8](https://github.com/Lukas-Heiligenbrunner/serial2moon/pull/8)

|Target|Commit|Passed|Expected failures|Not selected|
|---|---|---:|---:|---:|
|Historical upstream baseline|`53a9ce7f9c98b2431665ef55127e484c98638881`|16|12|0|
|Layer metadata candidate|`1260f2e122fa25d298a866cd64dbacc712fa8cce`|28|0|0|
|Marlin connector|`496316057eec16d78dc705e03ced0ab34d9c7b42`|11|0|17|

The control left layer fields null. The candidate published layers 1 through 4 over HTTP and WebSocket and displayed them in Mainsail. Pause held 2 of 4. A later two-layer job showed its own count. Start, progress, pause, resume, cancellation and completion continued to work. The test used actual Marlin firmware in its native simulator. No physical printer was tested.

Use a copy of that example with the local simulator pins described below. The [connector profile](examples/connector.toml) selects the shorter core and browser run for the Marlin fork.

## Qualification boundaries

The historical comparison and connector profile ran on Ubuntu 26.04 x86_64 and were independently reproduced from a fresh Ubuntu 24.04.5 x86_64 KVM guest on a separate physical host. The guest used Python 3.12.3 and GCC 13.3.0, acquired its dependencies from public sources, and built a fresh native Marlin simulator and runtime image. Reproduction succeeded after installing Buildx and allowing the required public dependency download endpoints. Toolchain differences can change the simulator executable hash. Verify source archive and local artifact hashes for each build.

Other platforms and physical printer behavior remain unqualified. Simulation does not establish physical thermal, motion or electrical safety or production readiness. Browser selectors depend on the selected Mainsail version and layout. Run reviewed sources in trusted directories. The runner provides no sandbox for arbitrary candidate code.

## Integration quick start on Ubuntu x86_64

The examples contain pins for a locally built simulator executable and runtime image. Build both locally and set the three local pins before running the prerequisite check.

1. On an approved development host, provision the following packages. An existing Docker installation can be used if it includes Compose v2 and Buildx. For Ubuntu 24.04's distro-packaged engine, run `sudo apt install docker.io docker-compose-v2 docker-buildx`. If using Docker's own Ubuntu packages, follow its instructions for Engine and its Compose and Buildx plugins. Use a single packaging source. [Docker's Ubuntu installation instructions](https://docs.docker.com/engine/install/ubuntu/)

```bash
sudo apt install bash ca-certificates coreutils curl git tar build-essential pkg-config \
  python3 python3-venv python3-dev libsdl2-dev libsdl2-net-dev libglm-dev libgl-dev
```

2. Verify daemon access, Compose and Buildx before building the runtime image. The commands below assume direct access to the Docker socket on a dedicated host. If your policy uses sudo, prefix the manual Docker commands with `sudo -n`. The runner uses `sudo -n timeout -k 2 SECONDS docker ...` when the socket is not writable. Use only an existing approved policy that permits this route. Do not grant general sudo access to timeout. Allow at least 5 GiB of free space, 3 GiB of available RAM and room for the browser and build caches.

```bash
docker version
docker compose version
docker buildx version
```

3. From the repository root set up the Python environment, including PlatformIO. For a profile with the browser tier, install [Chromium and its system libraries](https://playwright.dev/python/docs/browsers) on a host approved for those packages.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install --with-deps chromium
```

4. Select a new writable dependency directory. Build the native executable and runtime. The helper refuses an existing destination. For a failed build, retain the old directory for diagnosis and choose a fresh one. Use a new local image tag if this one exists.

```bash
export CHAMELEON_DEPS="$PWD/.deps"
./simulator-build examples/layer-comparison.toml
docker build -f templates/simulator -t my-simulator:local templates
sha256sum "$CHAMELEON_DEPS/MarlinSimulator"
docker image inspect my-simulator:local --format '{{.Id}}'
cp examples/layer-comparison.toml comparison.local.toml
```

5. Edit `comparison.local.toml`. Set `runtime = "my-simulator:local"`, set `runtime_id` to the complete image ID including `sha256:`, and set `simulator_sha256` to the 64 hex digits from sha256sum. Select unused ports and Docker subnets. Keep the same simulator inputs for both roles. A changed firmware profile requires a new build. The pinned Marlin ini selects MarlinSimUI v26.12.24. The helper checks its source against the selected archive. The executable alone cannot prove its provenance.

6. Check local resources, dependencies and browser startup. Prepare acquires missing digest-pinned images with a separate 600-second timeout per pull, verifies source archives and builds both bridges independently. Compose startup uses local images only. Preparation records are retained in the run's `preparation/` directory. Alternatively use `./chameleon compare --config comparison.local.toml` for a fresh build and trial together.

```bash
./chameleon check --config comparison.local.toml
./chameleon prepare --config comparison.local.toml
```

7. Substitute the run directory printed by prepare. Prepared runs are single use. Compare executes both targets sequentially. Inspect the individual results and evidence even on exit 0. Report verifies the evidence before regenerating Markdown. The runner normally removes its containers, volumes and networks. Stop is also available after interruption, once the original process is inactive.

```bash
RUN=runs/REPLACE_WITH_PRINTED_DIRECTORY
./chameleon compare --run "$RUN"
./chameleon report --run "$RUN"
cat "$RUN/evidence/report.md"
./chameleon stop --run "$RUN"
```

### Dependency access on restrictive networks

Installation and preparation require access to the Ubuntu package repositories, GitHub repository and source archive services, the public container registries named by the selected profile, PyPI and its distribution endpoints, PlatformIO's registry and official package mirrors, and the Rust services used to fetch the Cargo registry index and crate archives. Browser-enabled profiles also need Playwright's browser distribution endpoints. [GitHub network guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-githubs-ip-addresses) · [Playwright browser installation](https://playwright.dev/python/docs/browsers) · [PlatformIO package installation](https://docs.piolabs.com/reference/cli/pio-pkg/install) · [Cargo registry configuration](https://doc.rust-lang.org/cargo/reference/registry-index.html#index-configuration)

GitHub and registries can resolve to changing public addresses, and download URLs can redirect to official package mirrors. Check the actual repository, archive and package download endpoints from the build environment. A successful request to a service's main site only verifies that site. Where outbound access is restricted, verify each required destination and redirect with the network administrator and allow only the access the selected workflow needs. Keep archive, package and image integrity checks enabled. Resolve DNS, TLS and download failures during preparation before evaluating firmware or candidate behavior.

## Configuration contract

TOML examples are complete. Required scalar keys follow.

* project is a lowercase alphanumeric prefix starting with a letter, up to 12 characters. output is a single local directory name using letters, numbers, underscore or dash.
* port is the first loopback port, 1024–65534. subnet selects 172.29.N.0/28 and .16/28 with N from 1–253. Candidate adds one to port and N. Select unused ranges.
* jobs is an integer 1–8 for the 4 GiB builder. memory_mb (384–4096) and cpu (0.3–4) limit each application. The simulator has a separate 1400 MiB and 1.35 CPU cap.
* tiers is an array containing core and optionally browser, recovery and layers. Optional positive error_seconds enforces a maximum observed disconnect-to-error interval.
* rust, moonraker and mainsail are Docker references pinned by @sha256. runtime is a local image tag, runtime_id its sha256: identity. simulator_sha256 is the hex digest of the native executable.
* [Marlin], [Configurations], [MarlinSimUI], [baseline] and optional [candidate] each contain repo (GitHub owner/name), rev (40 lowercase hex characters, heads/branch or tags/tag), sha256 (64 lowercase hex characters for codeload tar.gz at the resolved SHA). Both bridge tables additionally require layers as a boolean. The candidate must declare true when testing layers. For a single-target test use baseline and set its actual expectation. Use distinct bridge commits.

Resolve a prospective ref on GitHub, download https://codeload.github.com/OWNER/REPO/tar.gz/SHA and verify its SHA-256 before adding it. The runner independently resolves explicit refs and rejects changed archive digests. Use immutable SHAs for repeat runs. CHAMELEON_DEPS can cache SHA.tgz files keyed by full commit and a Cargo registry/{index,cache} download snapshot. Only downloads are seeded. Each revision starts with empty compiler output and separate source, Cargo home and image. The image ID and live binary digest must match that role's records.

### Archive identity and retries

GitHub-generated archive bytes can change with compression or archive generation even at the same commit. SHA-256 pins identify exact downloaded bytes. Downloads are staged on the destination filesystem and promoted only after verification. A mismatch fails closed. Quarantine only the named invalid cache entry and retry. If the mismatch persists, independently check the upstream commit, repository, archive contents and provenance against a trusted checkout. Review the difference before deliberately updating the affected archive pin in a local configuration. Never replace a digest solely to silence a mismatch.

## Evidence and semantics

See RUN/evidence/report.md, results.json, lock.json, config.toml and SHA256SUMS. Run `sha256sum -c SHA256SUMS` there. Each role has build.log, build.json, images.json, filtered serial and API logs, trial (JSON lines) and screenshots where available. Completed checks carry an evaluation boundary timestamp. Source observations in trial are individually timed in UTC. WS deltas omit unchanged fields. Explicit null and missing keys are distinct. Layer checks use ordered changes after start, never upload. L13 uses bridge peer-close time and host WS error observation. Scheduling and clock granularity affect this interval. Inspect down events separately for server readiness lag.

Core checks cover identification, thermals, coordinates, object discovery, initial subscription, deltas and L08/L09/L15 lifecycle. Marlin replies are firmware observations. Object names, progress and lifecycle are bridge translations. Capability fields and reported axis limits do not prove hardware support. Browser mode checks actual text, screenshots and tooltip-confirmed controls at 1440×960 in English. Recovery stops only the run simulator and verifies new communication and printing through the original subscription. Layers exercises interactive and file commands, two four-layer jobs, two independent two-layer jobs, plain and malformed jobs. L14 checks serial interception. G-code has no heat or intended extrusion.

|Status|Meaning|
|---|---|
|PASS|Observed requirement met|
|FAIL|Requirement missed, including partial layer behavior|
|EXPECTED_FAILURE|Known absent baseline layer behavior with null fields and serial rejection|
|UNEXPECTED_PASS|A negative expectation now succeeds, review the profile|
|BLOCKED|Missing prerequisite prevents assessment|
|NOT_RUN|Unselected or unreached|
|INFRASTRUCTURE_ERROR|Execution or evidence collection failed|

Exit 0 means successful execution or preparation, 1 means observed failures, unexpected passes or a configuration or report validation error, and 2 means blocked prerequisites, infrastructure failure or invalid argparse syntax. A blocked browser tier produces a blocked role. An expected absence followed by a failing candidate is still failing. A partially populated negative control fails the absence check. No optional capability is inferred from a missing observation.

New manifests protect the underlying files including results.json. Derived report.md is excluded. Legacy manifests remain unchanged when rerendering and may contain the previous Markdown digest. The report command verifies all underlying files, rejects contradictions and never reseals modified evidence. This is accidental damage detection in trusted directories.

Only leading unknown layer samples are ignored. A reset after valid metadata within the same job is significant. Positive profiles wait up to 60 seconds for layer 2. Negative profiles allow a 4.6-second fallback. For the full four- and two-layer jobs each HTTP and WebSocket layer must have an ordered matching M118 transmit marker in that job. Publication more than one second ahead fails. This allowance is shorter than one fixture dwell group but leaves room for independent clocks, logging and host scheduling. Browser rendering can lag and is evaluated separately. No physical motion timing is inferred.

There is no score. A known baseline absence cannot exempt a positive candidate. Check role status for infrastructure failures, then the specific evidence. If Chromium is missing, browser checks are blocked. If layout changes, inspect screenshots and tooltips before changing selectors. A candidate job deadline or HTTP error fails the affected check. Host subprocess timeouts and truncated streams are infrastructure errors. Check project ports, Docker subnet conflicts, image access, available space and build logs first.

## Operations and maintenance

Runner assigns a random project suffix and owner label to all containers, volumes and networks. It stops the stack and removes run volumes after each role. For interrupted runs stop the runner first, then use stop with its own trusted run directory. Cleanup checks the exact build container identity and owner label, runtime labels and Compose checksum. It rechecks for remaining resources. Investigate any mismatch or residual resource before retrying. SIGKILL cannot run cleanup handlers. Never use global prune. Evidence, source trees, compiler outputs and local bridge images remain until deliberately retired. Keep evidence before removing only your specific completed run and corresponding unused image tags. Do not share whole working directories.

To add a check, record a bounded observation in exercise.py, add its stable ID and predicate in assess.py and cover success, missing data and failure in test_runner.py, test_oracle.py or test_runtime.py. Keep baselines and candidates on the same fixture. Future integration could use a separate opt-in scheduled workflow on a disposable Linux worker after ownership and license review. See THIRD_PARTY_NOTICES.md.

## Project and license

See [architecture](ARCHITECTURE.md) and [contributing](CONTRIBUTING.md). Chameleon's original code, tests, fixtures and documentation use the [MIT License](LICENSE). The firmware, simulator UI, bridge, API and frontend retain their own licenses. See [third-party notices](THIRD_PARTY_NOTICES.md) for upstream credits.
