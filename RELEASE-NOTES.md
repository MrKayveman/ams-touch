# AMS-Touch v0.1.4 — printer status and automatic startup reads

Extends v0.1.3's passive MQTT subscriber with printer status and availability
([#23](https://github.com/MrKayveman/ams-touch/issues/23)).

- Printer status, progress, estimated minutes, current/total layers, selected
  slot and advisory job mapping; no added MQTT control commands.
- Independent freshness and missing-data handling. A mid-print reconnect
  may not receive a job mapping; unavailable mappings never unlock slots.
- Remove permanent idle checkbox. Fresh verified idle/quiescent printer
  telemetry allows manually initiated reads, refreshes and assignments;
  otherwise on-demand confirmation is required. Known activity blocks.
- Retain GUI reservation/physical filament review, lock, preflight, pending
  settings verification and post-submit readback. Recheck before commit.
- Display Slot 1–Slot 4 consistently across the UI, preserving internal and saved identifiers.
- Show a dismissible, touchscreen-friendly warning when a protected slot is tapped, distinguishing mapped/selected slots from unknown availability.
- No slot-level mid-print editing in AMS-Touch yet (unused-slot editing in Bambu Studio was confirmed by the maintainer), unattended catalog refresh. Usage-ranked filament picker remains planned (#15).
- Default-enabled automatic Read AMS on container start (#17): `AMS_AUTO_READ_ON_START=true`
  waits up to ten minutes for verified idle MQTT and reads once with an existing
  catalog and reserved Studio. Manual operations supersede a waiting read.
  No automatic writes or catalog refresh. Omitting the setting enables it; explicitly set false to disable. No manual fallback.

Local image: ams-touch:0.1.4. Preserve env.local, Compose customization and
persistent data. See DEPLOYMENT.md and MQTT-TELEMETRY.md for details.

## Validation

Five printer-state tests, 13 MQTT telemetry tests and all six Node UI test scripts passed (including selected/reserved/unknown/cached slot warnings and slot labels); 22 mocked WebUI/first-run tests
passed with OpenCV stubbed. Docker, real OpenCV, real Chromium rendering
and P1S live integration are not available in the preparation executor.
The maintainer ran all 197 Python tests successfully in the internal1 NAS image. Internal2 passed 38 focused Python tests (including 11 new startup cases, with OpenCV stubbed), 13 MQTT tests, and six Node UI scripts. Internal3 changes startup reads to default on and passes all 39 focused Python tests, including a regression test for an omitted variable. The maintainer confirmed the default-enabled startup read worked on FrankenNAS, including the verified slot dashboard. The final image’s complete regression suite, live print/pause protection scenarios, reconnect behavior and wider hardware/layout validation remain outstanding. This release is a maintainer-approved public preview.
