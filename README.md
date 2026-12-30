# Chameleon

Chameleon is an open-source firmware-in-the-loop integration and regression testing toolkit for 3D printers. It compares pinned revisions of the serial2moon bridge with the same Marlin Native Simulator, Moonraker, Mainsail and test fixtures. Native Marlin firmware answers printer commands against simulated hardware, and Chromium checks what Mainsail actually displays.

A change can pass bridge unit tests and still lose state between firmware, API and dashboard. Chameleon checks those boundaries together. Firmware unit tests, board builds, native simulator development and host-application testing each cover other parts of the system.

## Demonstrated use

Chameleon reproduced the missing-layer behavior before Mauricio Pessoa's serial2moon change and observed ordered layer updates over Moonraker HTTP and WebSocket and in Mainsail afterward. The historical baseline produced 16 passes and 12 expected failures. The contribution produced 28 passes. A fresh Ubuntu KVM guest reproduced those outcomes using a simulator and runtime image built in that guest. [Layer metadata case study](docs/case-studies/serial2moon-layer-metadata.md) · [Upstream PR #8](https://github.com/Lukas-Heiligenbrunner/serial2moon/pull/8)

## Integration quick start on Ubuntu x86_64

Start with the [v0.1.0 release](https://github.com/thetechbenders/chameleon/releases/tag/v0.1.0) and follow the [Ubuntu setup and run guide](docs/running.md). It covers Docker Engine, Compose and Buildx, Python and Chromium, the native simulator build, and how to configure the executable hash and runtime image ID from your own build. Use the [layer comparison profile](examples/layer-comparison.toml) for the historical two-target run or the [connector profile](examples/connector.toml) for the single-target core and browser run.

## Run the offline tests

Run these commands from the repository root with Python 3.12 or later.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest -v
```

Dependency installation needs package access. The 56 released runner tests execute offline without the simulator, Docker or Chromium. The GitHub Actions workflow runs this suite. Full integration uses the local setup above. [Release CI](https://github.com/thetechbenders/chameleon/actions/runs/52775366797)

## Evaluate a result

- [Verification and qualification](docs/verification.md) explains the checks, status codes, input identities and evidence files, and lists results for each pinned revision.
- [Architecture](ARCHITECTURE.md) traces the deployed transport and the runner's build, observation and cleanup stages.
- [Contributing](CONTRIBUTING.md) describes how to report and reproduce an issue or add a bounded regression.

Qualification covers specific pinned revisions on Linux x86_64. Other operating systems, architectures, board compatibility, physical behavior and printer safety remain unqualified. Browser automation depends on the selected Mainsail revision. Use reviewed candidate code and trusted run directories. The runner provides no security sandbox for hostile code.

Chameleon is [MIT licensed](LICENSE). Upstream components retain their own licenses. [Third-party notices](THIRD_PARTY_NOTICES.md)
