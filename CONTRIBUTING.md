# Contributing to Chameleon

Start with the [offline runner tests](README.md#run-the-offline-tests). The shipped profiles exercise native Marlin with serial2moon, Moonraker and Mainsail on Linux x86_64. Keep changes focused on a reproducible difference in that stack or a specific runner behavior.

## Reproduce and report an issue

1. Record the Chameleon commit and select the smallest profile that observes the issue. Use the [layer comparison profile](examples/layer-comparison.toml) for a before-and-after layer change, or the [connector profile](examples/connector.toml) for a single target with core and browser checks. For a custom profile, keep `core` and select only the additional tiers needed.
2. For a comparison, identify the baseline and candidate repositories and full commit SHAs. Verify their source archives and keep the simulator, application images, fixtures and predicates equivalent. Declare any known difference in layer capability explicitly. Use a fresh run directory and the [run guide](docs/running.md).
3. Read the role and check results and find the first relevant observation. Look for setup or readiness errors, build failures, explicit null fields, omitted WebSocket deltas and terminal progress. A dependency or cleanup failure can prevent evaluation. When the trace shows the expected behavior and the result disagrees, check the evaluator with an offline test. When the trace shows an unexpected wire, API or browser result, include the observation that identifies the affected boundary. [Result classifications](docs/verification.md#read-the-outcome)
4. Share the relevant test IDs, observed and expected behavior, revision and image identities, selected tiers, tool versions, commands and smallest safe fixture or observation excerpt. Remove credentials, local paths, unrelated host details and unrelated imagery. Keep full run directories local.

## Add a bounded regression

- Use simulation-only G-code with deterministic markers and enough time for the observed transitions. Keep fixtures free of heat and intended extrusion. Use the same commands, fixtures and observation paths for both roles.
- Record observations in `exercise.py` and give the predicate in `assess.py` a stable test ID. Explain what the observation proves. Keep missing data distinct from null and from an unchanged field omitted on the WebSocket.
- Extend the existing offline fixtures or tests to cover success and plausible false passes, such as partial support, a stale event, missing data or an early terminal state. Verify that upstream failures and prerequisite problems retain their own dispositions. Reserve expected failures for a known negative control with affirmative evidence of absent capability.
- Run `python -m unittest -v` before proposing a change. For changes to live behavior, include exact reproduction commands and report what ran, including unselected tiers. Preserve upstream notices and keep downloaded source and build output outside the submission.

For an example of a bounded contribution comparison, see the [serial2moon layer case study](docs/case-studies/serial2moon-layer-metadata.md).
