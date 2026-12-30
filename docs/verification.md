# Verification and qualification

## Controlled inputs

The [architecture](../ARCHITECTURE.md) shows the components Chameleon runs. In a two-target comparison, each bridge revision gets a separate source tree, Cargo home, empty compiler target directory, build log and image. The roles run sequentially using the same simulator executable, runtime image, Moonraker and Mainsail images, fixtures, test tiers and predicates. The profile declares the expected layer capability for each role.

| Input | How to inspect it |
| --- | --- |
| Source | The run's `config.toml` records the input and `lock.json` records resolved commit SHAs. The downloader verifies archive SHA-256 before using the contents. |
| Images and simulator | The profile pins the Rust, Moonraker and Mainsail image references. The runner checks the locally supplied simulator's SHA-256 and runtime image ID. Each role's `images.json` records live image IDs. Use the [simulator build procedure](running.md#3-build-the-simulator-and-runtime) to establish source provenance for a locally built binary. |
| Bridge | `build.json` records revision, archive, Cargo lockfile, binary, build-log hashes and image identity. The runner checks the build association and verifies the bridge image and executable in the deployed container. |
| Fixtures and expectations | The same [simulation fixtures](../fixtures/) run against both roles. [Profile TOML files](../examples/) record selected tiers and declared layer capability. |

## Observations and predicates

The runner first requires a native firmware handshake and a ready API. The drive phase records G-code replies and bridge traffic, Moonraker HTTP responses, an ongoing WebSocket subscription, and Chromium observations of Mainsail when the browser tier is selected. `trial` stores UTC-timestamped observations. `bridge.log` and `moonraker.log` contain filtered service logs, and `screens/` contains selected browser observations when available. `build.log` and `build.json` identify the build. Read `results.json` alongside `report.md` to trace claims to individual checks.

- **Core** verifies firmware identity, simulated temperatures and coordinates, API readiness and object discovery, initial subscription and deltas, and print lifecycle through cancellation or completion. A fixture expected to finish must show successful completion at full HTTP progress.
- **Layers** exercises console and file commands, four- and two-layer jobs, metadata-free and malformed input, and pause, resume and subsequent-job state. Full layer jobs require ordered HTTP and WebSocket layer values and matching ordered `M118` transmit markers in the same job. Publication over one second ahead of its matching marker fails. A missing key in a WebSocket delta means unchanged state. An explicit null after layers appear is a reset.
- **Browser** uses Chromium to observe actual rendered text and tooltip-confirmed controls with the pinned Mainsail image. It checks display progression for the layer profile and lifecycle controls when selected.
- **Recovery** interrupts only the role's simulator during a job and checks error state, reconnect, telemetry and later print progress on the ongoing subscription. The timing check uses bridge peer-close and the host WebSocket error observation within the job window. The profile can set `error_seconds` to bound that interval. These are observation timestamps, and firmware transmit markers do not establish physical motion completion.

### Verify the evaluator

The released offline suite includes deliberately faulty observations for the evaluator to score. Independent review also challenged the evaluator with synthetic changes to saved integration traces. Representative cases cover disappearing layers after valid observations or resume, early successful-completion claims, missing or stale updates, error events outside the recovery window, partial baseline capability, and contradictory or modified evidence. These are tests of the harness and its evidence interpretation. They establish no upstream firmware defects. [Evaluator cases](../test_oracle.py) · [Runtime and evidence cases](../test_runtime.py)

### Read the outcome

`results.json` records the observed assessment separately from the expected-capability classification. Inspect the check rows and evidence even when a run returns 0.

| Status | Meaning |
| --- | --- |
| `PASS` | Observed behavior met the predicate. |
| `FAIL` | The predicate failed, including incomplete capability or invalid observations. |
| `EXPECTED_FAILURE` | An observed miss matched a verified missing capability in the negative control. |
| `UNEXPECTED_PASS` | A check passed for a declared negative control. Review the expectation and observations. |
| `BLOCKED` | A prerequisite prevented evaluation. |
| `INFRASTRUCTURE_ERROR` | An execution, collection or teardown error prevented a complete result. |
| `NOT_RUN` | The check was unselected or execution ended before it could be evaluated. |

The layer-negative control needs consistent evidence of absence, including null fields across the observation channels and wire evidence that the firmware rejected the forwarded commands. Partial support remains visible as a failure. Review row-level outcomes when a role is blocked or interrupted. For integration runs, exit 0 covers passing roles with any expected negative-control failures, exit 1 indicates a failed or unexpectedly passing check, and exit 2 covers blocked execution or infrastructure errors. A configuration or report validation error can also exit 1. The CLI uses exit 2 for invalid argument syntax.

The manifest covers the underlying files, including `results.json`. Regenerating `report.md` verifies those files and checks result consistency. A new manifest excludes the derived Markdown. The checks detect inconsistent or changed evidence in a trusted run directory. Only share sanitized excerpts or a reviewed report.

## Released qualification

These outcomes apply to the pinned [v0.1.0 profiles](https://github.com/thetechbenders/chameleon/tree/v0.1.0/examples). The historical baselines identify specific commits rather than current upstream heads.

| Profile | serial2moon revision | Rust tests passed | Integration PASS | EXPECTED_FAILURE | NOT_RUN |
| --- | --- | ---: | ---: | ---: | ---: |
| Historical upstream baseline | [`53a9ce7f9c98b2431665ef55127e484c98638881`](https://github.com/Lukas-Heiligenbrunner/serial2moon/commit/53a9ce7f9c98b2431665ef55127e484c98638881) | 79 | 16 | 12 | 0 |
| Historical layer candidate | [`1260f2e122fa25d298a866cd64dbacc712fa8cce`](https://github.com/Mauker1/serial2moon/commit/1260f2e122fa25d298a866cd64dbacc712fa8cce) | 82 | 28 | 0 | 0 |
| Historical Marlin connector | [`496316057eec16d78dc705e03ced0ab34d9c7b42`](https://github.com/MarlinFirmware/serial2moon/commit/496316057eec16d78dc705e03ced0ab34d9c7b42) | 83 | 11 | 0 | 17 |

The 244 Rust passes are tests of the three bridge revisions. Chameleon's own offline suite has 56 passing tests at the released baseline. The integration runs had 55 passes, 12 expected negative-control failures and zero unexpected integration failures. The 17 connector checks were intentionally unselected. [Release and qualification summary](https://github.com/thetechbenders/chameleon/releases/tag/v0.1.0) · [Release runner CI](https://github.com/thetechbenders/chameleon/actions/runs/52775366797)

### Three forms of verification

1. **Historical replay.** Reassess saved integration observations. This checked whether evaluator changes preserved the accepted historical dispositions and exposed synthetic faults.
2. **Fresh workspace.** Repeat the live profiles in a fresh directory on the reference host. The bridge builds and runtime stacks were recreated using the existing pinned simulator and runtime inputs.
3. **Independent clean OS.** Repeat the live profiles on a freshly installed Ubuntu guest on a separate physical host. This tested dependency acquisition and fresh native simulator and runtime builds as well as observed behavior.

| Environment | Reference | Independent clean OS |
| --- | --- | --- |
| Operating system | Ubuntu 26.04 x86_64 | Ubuntu 24.04.5 LTS x86_64 |
| Python | 3.14 | 3.12.3 |
| GCC for native simulator | 15.2 | 13.3.0 |
| Execution | Reference host | Fresh KVM guest on a separate physical host |

The guest started without project binaries or caches. It acquired public dependencies, built the native simulator and runtime image, and reproduced the recorded integration counts and behavior despite different locally built artifact hashes. The installation required Ubuntu Buildx and adjustments to restricted access for dependency downloads, including PlatformIO registry and mirror requests. The onboarding guide was corrected afterward. A second clean-room run of the corrected guide remains outstanding. The clean-room comparison used recorded counts and behavior. The earlier evidence archive was unavailable for a direct row-by-row comparison during that execution.

Unit tests and hosted CI verify the runner. Live integration requires the [documented local setup](running.md). Qualification establishes the observed Linux x86_64 simulator results for the listed revisions. Physical boards, thermal and motion safety, other operating systems and architectures remain unqualified. Browser observations depend on the selected Mainsail revision. The harness assumes reviewed code and trusted run directories and provides no security sandbox.
