# Case study: serial2moon layer metadata

Mauricio Pessoa (Mauker) implemented layer reporting in serial2moon PR #8. Chameleon independently exercised the contribution with native Marlin firmware in the simulator, a real Moonraker instance and the Mainsail dashboard in Chromium. The public PR describes the implementation and its tests and includes before-and-after Mainsail screenshots from the comparison. [Published evidence in serial2moon PR #8](https://github.com/Lukas-Heiligenbrunner/serial2moon/pull/8)

## What changed

The historical upstream bridge left `print_stats.info.current_layer` and `total_layer` null. It acknowledged console `SET_PRINT_STATS_INFO` commands without updating the fields. From print files it forwarded the commands to Marlin, which rejected them. The contribution consumes the supported metadata commands in the bridge and updates the layer state exposed to clients. Starting another job clears the prior job's metadata. Files without layer commands keep both fields null.

The contribution's own tests cover parsing and state transitions. Running the application stack together checks what reaches the firmware, what stays visible over HTTP and a continuing WebSocket subscription, and what Mainsail displays during ordinary jobs.

## Controlled comparison

The [layer comparison profile](../../examples/layer-comparison.toml) uses the same simulator executable, runtime and pinned application images, G-code fixtures and predicates for each independently built bridge. It declares the historical baseline as a layer-negative control and the contribution as layer-capable. These are historical revisions.

| Role | Exact commit |
| --- | --- |
| Historical baseline | [`53a9ce7f9c98b2431665ef55127e484c98638881`](https://github.com/Lukas-Heiligenbrunner/serial2moon/commit/53a9ce7f9c98b2431665ef55127e484c98638881) |
| Contribution head | [`1260f2e122fa25d298a866cd64dbacc712fa8cce`](https://github.com/Mauker1/serial2moon/commit/1260f2e122fa25d298a866cd64dbacc712fa8cce) |
| Upstream merge | [`8dc9f69e18f577e8d2410b2c11c13038d10c23bf`](https://github.com/Lukas-Heiligenbrunner/serial2moon/commit/8dc9f69e18f577e8d2410b2c11c13038d10c23bf), December 30, 2026 |

The experiment built and exercised the contribution head. The merge commit identifies upstream acceptance.

| Observation | Historical baseline | Contribution |
| --- | --- | --- |
| Current and total layers | Both null | Both populated for files with layer metadata |
| Ordered HTTP updates from Moonraker | Layer updates absent | Initial total, then ordered layers 1–4 in both four-layer jobs |
| WebSocket propagation | Layer updates absent | Ordered values over the continuing subscription |
| Mainsail layer display | 0 of 0 | Progression to 4 of 4. Pause held at 2 of 4. |
| Supported file metadata commands forwarded to firmware | Yes, and Marlin rejected them | Consumed by the bridge |
| Ordinary print lifecycle | Passed | Passed |
| Integration result | 16 passes and 12 expected failures | 28 passes |

The contribution advanced after resume, completed successful jobs at full progress and preserved cancellation behavior. The later two-layer jobs showed their own totals. The metadata-free jobs kept the layer fields null. The recovery tier also exercised interruption and reconnection in the simulator stack. These observations cover simulated jobs and application behavior.

## Reproduce the demonstration

Use the [run guide](../running.md) with the released layer comparison profile. Inspect the resulting `report.md`, `results.json`, and each role's HTTP, WebSocket and browser observations in `trial`. Check the metadata commands and firmware replies in `bridge.log`. [Verification and qualification](../verification.md) explains how the reported checks and negative-control classifications work.

An independent clean Ubuntu installation rebuilt the simulator and runtime and reproduced the comparison counts and behavior after resolving packaging and download access. The separate Marlin connector profile exercised core and browser behavior, with 11 selected passes and 17 unselected checks.
