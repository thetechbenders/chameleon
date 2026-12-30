# Third-party notices

The TechBenders authored the Chameleon runner, tests, fixtures and documentation, including adaptations of its earlier simulation tooling. The [MIT License](LICENSE) applies to that original material. The bundled [serial2moon notice](templates/serial2moon-LICENSE) retains Lukas Heiligenbrunner’s copyright. Mauricio Pessoa authored the layer metadata implementation tested in the [comparison case study](docs/case-studies/serial2moon-layer-metadata.md). [Upstream PR #8](https://github.com/Lukas-Heiligenbrunner/serial2moon/pull/8)

Firmware, native executables, upstream source, dependencies and container images are acquired separately. Their licenses remain unchanged.

The source selection is recorded in [the example profiles](examples/). Public upstream license files reviewed at the pinned revisions include the following.

|GitHub project|Upstream license text|Use|
|---|---|---|
|[Marlin](https://github.com/MarlinFirmware/Marlin) and [Marlin Configurations](https://github.com/MarlinFirmware/Configurations)|GNU GPL v3|Firmware and simulator profile|
|[MarlinSimUI](https://github.com/MarlinFirmware/MarlinSimUI)|GNU GPL v2 or later|Simulator UI dependency|
|[Original serial2moon](https://github.com/Lukas-Heiligenbrunner/serial2moon), [Mauker1 fork](https://github.com/Mauker1/serial2moon), [Marlin fork](https://github.com/MarlinFirmware/serial2moon)|MIT, copyright 2026 Lukas Heiligenbrunner|Bridge under test. Notice preserved in `templates/serial2moon-LICENSE`|
|[Moonraker](https://github.com/Arksine/moonraker) at `44c800f5b01becb9d98e45ce5defc83baa16139f`|GNU GPL v3|API, `mkuf/moonraker` image|
|[Mainsail](https://github.com/mainsail-crew/mainsail) at `770ef199f734f5543796e9e516a5cb1fcd6fed30`|GNU GPL v3|Browser application 2.20.0|

Image digests and runtime version responses identify the deployed artifacts. Commit mappings for those images come from the reference environment. Rust, Debian, Ubuntu, Chromium, Docker, PlatformIO and Python dependencies remain external under their own terms. Review corresponding source obligations before redistributing binaries.

## Proxy configuration

`templates/proxy.conf` was carried over unchanged from earlier Techbenders simulator tooling. The origin of that earlier snippet has not been established. The [Mainsail setup guide](https://github.com/mainsail-crew/docs/blob/5974fc46d8742cc2f9d8d7c9d750f353baef19ca/docs/setup/manual.md) describes similar WebSocket and API locations with different upstream names, headers and request handling. The [Mainsail image configuration](https://github.com/mainsail-crew/mainsail/blob/770ef199f734f5543796e9e516a5cb1fcd6fed30/.docker/nginx.conf) provides the include point. These are references, not proof of derivation. No third-party rights in this snippet are asserted or relicensed here.
