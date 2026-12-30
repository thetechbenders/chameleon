# Run the released profiles on Ubuntu x86_64

These steps apply to [v0.1.0](https://github.com/thetechbenders/chameleon/releases/tag/v0.1.0). Use a checkout of that tag and run the commands from its repository root unless a command specifies a separate working directory. Use a trusted workspace with Docker access. The examples contain public source and image pins and reference values for locally generated artifacts. Supply the simulator executable and runtime image from your own build.

## 1. Install system tools and verify Docker

```bash
sudo apt install bash ca-certificates coreutils curl git tar build-essential pkg-config \
  python3 python3-venv python3-dev libsdl2-dev libsdl2-net-dev libglm-dev libgl-dev
```

For Ubuntu 24.04's distribution-packaged engine, install `docker.io docker-compose-v2 docker-buildx`. An existing engine can be used if Compose v2 and Buildx are available. With Docker's own packages, follow its Ubuntu instructions for Engine and the Compose and Buildx plugins. Use one packaging source. [Docker Engine installation on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

```bash
docker version
docker compose version
docker buildx version
```

The examples below assume direct access to the Docker socket. If your established Docker access uses sudo, prefix the manual Docker commands with `sudo -n`. When its Docker socket check finds no write access, the runner uses `sudo -n` and a bounded timeout for its Docker commands. Use an existing policy that permits this route. The preflight requires more than 5 GiB free disk and more than 3 GiB available RAM. Leave extra space for the simulator, Chromium and independent builds.

With restricted outbound access, verify the package and archive destinations from the build environment. This workflow uses Ubuntu repositories, GitHub repository, API and source archive services, the image registries selected by the profile, PyPI, Playwright's browser distribution, the PlatformIO registry and official mirrors, and Cargo's registry index and crate downloads. GitHub and registry addresses can change, and download requests can follow redirects. Reachability of a service's landing page only verifies that endpoint. Allow verified destinations required by your configuration and retain package, archive and image integrity checks. Resolve preparation download failures before interpreting candidate behavior. [GitHub's IP address guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-githubs-ip-addresses) · [Playwright browser setup](https://playwright.dev/python/docs/browsers) · [PlatformIO package sources](https://docs.piolabs.com/reference/cli/pio-pkg/install) · [Cargo registry configuration](https://doc.rust-lang.org/cargo/reference/registry-index.html#index-configuration)

## 2. Set up Python and Chromium

Use Python 3.12 or later. The offline tests are an optional first check of the runner. Install the runtime requirements and Chromium for the two supplied profiles, which both select the browser tier.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest -v

python -m pip install -r requirements.txt
python -m playwright install --with-deps chromium
```

## 3. Build the simulator and runtime

Choose a fresh writable dependency directory. Keep the same `CHAMELEON_DEPS` setting for the build, preflight and run. The helper uses the Marlin, Configurations and MarlinSimUI pins from the supplied TOML, builds `simulator_linux_release`, and compares the selected MarlinSimUI library source with the pinned source before installing the executable. The Marlin configuration selects MarlinSimUI v26.12.24. If the build fails, retain its logs and choose a fresh destination for the retry. Verify Buildx before building the runtime image. Choose an unused local tag.

```bash
export CHAMELEON_DEPS="$PWD/.deps"
./simulator-build examples/layer-comparison.toml
docker build -f templates/simulator -t my-simulator:local templates
sha256sum "$CHAMELEON_DEPS/MarlinSimulator"
docker image inspect my-simulator:local --format '{{.Id}}'
```

## 4. Configure and prepare the selected profile

For the historical layer comparison, copy [examples/layer-comparison.toml](../examples/layer-comparison.toml) to `comparison.local.toml`. Edit the copy to use your artifacts. Set `runtime` to your local image tag, `runtime_id` to the complete inspected image ID including `sha256:`, and `simulator_sha256` to the 64 hexadecimal digits printed by `sha256sum`. Retain the historical source and upstream image pins. Choose unused loopback ports and Docker subnets.

```bash
cp examples/layer-comparison.toml comparison.local.toml
```

After editing the three values, run the preflight and prepare the profile.

```bash
./chameleon check --config comparison.local.toml
./chameleon prepare --config comparison.local.toml
```

`check` validates the configuration, local resources and dependencies, Docker and Compose, the simulator hash, the local runtime image ID and, when selected, a Chromium launch. Each role checks its loopback port at deployment. `prepare` retrieves missing digest-pinned images and verified source archives, then builds and tests each bridge independently. It records build provenance and prints the run directory. Preparation evidence is under `preparation/`. Continue after successful preparation.

## 5. Execute and inspect the run

Replace the placeholder with the directory printed by `prepare`. A prepared run is single-use. Check the exit code and individual results after `compare`, including when it exits 0. Regenerate the Markdown and verify evidence for runs that produced it.

```bash
RUN="runs/REPLACE_WITH_PRINTED_DIRECTORY"
./chameleon compare --run "$RUN"
```

To run the single-target core and browser connector profile, copy [examples/connector.toml](../examples/connector.toml) to `connector.local.toml`, set the same three local artifact values, then check, prepare and test the profile.

```bash
./chameleon check --config connector.local.toml
./chameleon prepare --config connector.local.toml
RUN="runs/REPLACE_WITH_PRINTED_CONNECTOR_DIRECTORY"
./chameleon test --run "$RUN"
```

Either profile can also prepare and execute in one command by using `compare --config comparison.local.toml` or `test --config connector.local.toml` on `./chameleon`. See [verification](verification.md) for the result model. For either prepared profile, use its own `RUN` for evidence and cleanup.

```bash
./chameleon report --run "$RUN"
(cd "$RUN/evidence" && sha256sum -c SHA256SUMS)
cat "$RUN/evidence/report.md"
./chameleon stop --run "$RUN"
```

The runner normally cleans up after each role. After interruption, use `stop` only once the original runner process is inactive. It checks build and runtime ownership and verifies removal. If ownership or Compose verification fails, investigate the recorded run and resources before retrying. Keep the run directory, source and compiler output, and images for diagnosis. Share selected sanitized evidence rather than entire working directories.

## Configuration reference

| Setting | Contract |
| --- | --- |
| `project`, `output` | Project prefix starts with a lowercase letter and uses at most 12 lowercase letters or digits. Output is one directory name using letters, digits, underscores or dashes. |
| `port`, `subnet` | First loopback port is 1024–65534. Subnet number is 1–253 and selects the two role-local `/28` Docker ranges in the Compose template. In a comparison the candidate uses the next port and subnet number. |
| `jobs`, `memory_mb`, `cpu` | One to eight jobs for the 4 GiB builder. Application limits are 384–4096 MiB and 0.3–4 CPUs. The simulator has its own 1400 MiB and 1.35 CPU limits. |
| `tiers`, `error_seconds` | Select `core` and any combination of `browser`, `layers`, and `recovery`. With recovery, an optional positive `error_seconds` bounds the observed disconnect-to-error interval. |
| `rust`, `moonraker`, `mainsail` | Public image references pinned by digest. Separate from the local simulator runtime tag and ID. |
| `[Marlin]`, `[Configurations]`, `[MarlinSimUI]` | GitHub repository, revision and SHA-256 of the source archive. These inputs describe the simulator build. The runner uses the executable supplied in `CHAMELEON_DEPS`. |
| `[baseline]`, `[candidate]` | serial2moon repository, revision, archive SHA-256 and explicit `layers` capability. Use distinct revisions in a comparison. A candidate must declare layer support if the layer tier is selected. A connector run supplies only `[baseline]`. |

A revision can be a full commit SHA or an explicit `heads/<branch>` or `tags/<tag>` reference. The runner resolves explicit refs and records commit SHAs in `lock.json`. Use those full SHAs for a repeat. The `sha256` fields identify the exact bytes from `https://codeload.github.com/OWNER/REPO/tar.gz/SHA`. GitHub-generated archive bytes can change even at the same commit. If verification fails, quarantine only the named cache entry and retry. If the mismatch persists, verify the upstream commit, repository and archive contents against a trusted checkout before updating a local digest.

`CHAMELEON_DEPS` can hold verified `<commit>.tgz` downloads and an optional Cargo snapshot with both `registry/index` and `registry/cache`. Each role gets copies of those registry downloads in a separate Cargo home and starts with an empty target directory.
