# Third-party notices

The TechBenders authored the Chameleon runner, tests, fixtures and documentation, including adaptations of its earlier simulation tooling. The [MIT License](LICENSE) applies to that original material. The bundled [serial2moon notice](templates/serial2moon-LICENSE) retains Lukas Heiligenbrunner’s copyright. Mauricio Pessoa authored the layer metadata implementation tested in the comparison example.

Firmware, native executables, upstream source, dependencies and container images are acquired separately. Their licenses remain unchanged.

The source selection is recorded in examples/*.toml. Public upstream license files reviewed at the pinned revisions include the following.

|GitHub project|Upstream license text|Use|
|---|---|---|
|MarlinFirmware/Marlin and MarlinFirmware/Configurations|GNU GPL v3|Firmware and simulator profile|
|MarlinFirmware/MarlinSimUI|GNU GPL v2 or later|Simulator UI dependency|
|Lukas-Heiligenbrunner/serial2moon, Mauker1/serial2moon, MarlinFirmware/serial2moon|MIT, copyright 2026 Lukas Heiligenbrunner|Bridge under test. Notice preserved in templates/serial2moon-LICENSE|
|Arksine/moonraker at 44c800f5b01becb9d98e45ce5defc83baa16139f|GNU GPL v3|API, mkuf/moonraker image|
|mainsail-crew/mainsail at 770ef199f734f5543796e9e516a5cb1fcd6fed30|GNU GPL v3|Browser application 2.20.0|

Image digests and runtime version responses identify the deployed artifacts. Commit mappings for those images come from the reference environment. Rust, Debian, Ubuntu, Chromium, Docker, PlatformIO and Python dependencies remain external under their own terms. Review corresponding source obligations before redistributing binaries.

## Proxy configuration

`templates/proxy.conf` was carried over unchanged from earlier Techbenders simulator tooling. The origin of that earlier snippet has not been established. The [Mainsail setup guide](https://github.com/mainsail-crew/docs/blob/5974fc46d8742cc2f9d8d7c9d750f353baef19ca/docs/setup/manual.md) describes similar WebSocket and API locations with different upstream names, headers and request handling. The [Mainsail image configuration](https://github.com/mainsail-crew/mainsail/blob/770ef199f734f5543796e9e516a5cb1fcd6fed30/.docker/nginx.conf) provides the include point. These are references, not proof of derivation. No third-party rights in this snippet are asserted or relicensed here.
