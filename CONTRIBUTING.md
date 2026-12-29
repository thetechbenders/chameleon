# Contributing to Chameleon

Start with the [runner tests](README.md#run-the-offline-tests). For changes to integration behavior, compare the same pinned targets before and after your change. Use a fresh run directory each time.

## Reproduce a failure

1. Record the exact commit for Chameleon, each repository and image digest, Python and Chromium versions, selected tiers and the failing test ID.
2. Check the role status and first failing observation. Distinguish missing fields, explicit nulls, omitted WebSocket deltas and a service that never became ready.
3. Share the smallest sanitized fixture and relevant observations. Remove credentials, local paths, host identities and unrelated imagery. Keep whole run directories local.

## Add a regression

* Use a bounded simulation-only fixture with deterministic markers and enough time to observe each transition. Avoid heating and extrusion. Never connect to physical devices.
* Collect observations in `exercise.py`. Keep the fixture, commands and observation paths identical for both revisions.
* In `assess.py`, assign a stable ID and evaluate observed state. An accepted request alone cannot prove a transition. Explain which capability is required and how missing data is handled.
* Cover success and failure in `test_runner.py`. Only a documented negative control may expect missing functionality. Keep partial implementations and positive-candidate failures visible.
* Document untested behavior and unsupported features. Include a browser observation for a frontend claim and serial evidence for a wire claim.

Keep changes focused. Run `python -m unittest -v` before proposing a change. For integration changes include exact reproduction commands and report any skipped tiers. Preserve copyright notices and avoid vendoring upstream sources or build outputs.
