# Architecture

Chameleon builds and runs each selected serial2moon revision against the same simulator and application inputs. The simulator executes native Marlin firmware with simulated hardware. The other services are upstream components acquired and run by the harness.

## Deployed path

```text
Chameleon runner
  ├─ resolves and verifies inputs, then builds each bridge separately
  └─ starts one Docker Compose project per role, sequentially
       Native Marlin simulator ←→ serial2moon ←→ Moonraker ←→ Mainsail nginx
             TCP G-code stream       Klippy Unix         HTTP and
                (port 8099)          domain socket       WebSocket
                                                               ↑
                                                    Host loopback URL
                                                    ├─ runner API probes
                                                    └─ Playwright Chromium
```

serial2moon uses its TCP transport to exchange G-code and firmware replies with the simulator. Moonraker connects to the bridge over a shared Klippy-compatible Unix domain socket. Mainsail is served by nginx, which also proxies Moonraker HTTP requests and WebSocket upgrades on the same origin. The runner makes API and subscription requests through that loopback origin and drives the actual Mainsail interface in Chromium for the browser tier.

Each role's backend uses an internal Compose network. The frontend also joins a web network and publishes its port on host loopback. Role-local volumes hold jobs, logs, configuration, the socket and the Moonraker database. The runner inspects containers for project ownership and rejects privileged mode, device mappings, host networking, `/dev` mounts and Docker socket mounts. These checks assume reviewed inputs and a trusted Docker environment.

## From input to outcome

| Stage | Files | Responsibility |
| --- | --- | --- |
| Choose and prepare | [`chameleon`](chameleon), [`build.py`](build.py), [`examples/`](examples/) | Parse TOML, resolve commit references, verify archive digests and record the resolved lock. Check local dependencies and artifact identities. Prepare separate source trees, Cargo homes and empty target directories. Run locked Rust tests and builds and record the binary and bridge image identities. |
| Build the simulator | [`simulator-build`](simulator-build), [`templates/simulator`](templates/simulator) | Produce the native Marlin executable separately from the bridge builds and provide the simulator runtime recipe. The operator supplies the simulator hash and local image ID before running a profile. |
| Deploy and check | [`stack.py`](stack.py), [`templates/`](templates/) | Render a run-specific Compose project, check its loopback binding and container properties, verify the bridge image and live executable, and record service image IDs. Require a live Marlin handshake and ready API before exercising the stack. |
| Observe | [`exercise.py`](exercise.py), [`fixtures/`](fixtures/) | Drive simulation-only G-code jobs, HTTP queries and WebSocket subscriptions. Capture firmware traffic, browser text and selected screenshots, and lifecycle and control observations. Stop and restart only the test simulator in the recovery tier. |
| Interpret and record | [`assess.py`](assess.py), [`report.py`](report.py) | Apply the same predicates to each role with explicit capability expectations. Store per-check evidence, statuses and artifact identities in JSON, verify evidence integrity for report regeneration, and render Markdown. |
| Clean up | [`stack.py`](stack.py), [`build.py`](build.py) | Check run ownership before removing runtime containers, networks and volumes or stopping the run's builder. Retain run records and local images. |
| Verify the harness | [`test_runner.py`](test_runner.py), [`test_oracle.py`](test_oracle.py), [`test_runtime.py`](test_runtime.py) | Exercise the runner and evaluator offline, including synthetic observation faults, partial evidence, identity and timeout handling, and scoped cleanup. |

The architecture describes the shipped Marlin and serial2moon profiles. It establishes no qualification for physical boards or additional bridge backends. See [verification and qualification](docs/verification.md) for the evidence boundaries and exact tested revisions.
