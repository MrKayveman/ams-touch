# AMS-Touch v0.1.4 — internal development preview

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
- No slot-level mid-print editing, unattended refresh or automatic startup
  reads. Usage-ranked filament picker remains planned (#15).

Local image: ams-touch:0.1.4. Preserve env.local, Compose customization and
persistent data. See DEPLOYMENT.md and MQTT-TELEMETRY.md for details.

## Validation

Parser/lifecycle tests and Node UI tests passed; mocked WebUI/first-run tests
passed with OpenCV stubbed. Docker, real OpenCV, real Chromium rendering
and P1S live integration are not available in the preparation executor.
Test on FrankenNAS before merging/releasing. Prior release remains v0.1.3.
