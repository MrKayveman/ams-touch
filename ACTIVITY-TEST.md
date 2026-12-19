# 0.1.1 read-only printer activity diagnostic

This feature is experimental, not an idle interlock. In the running 0.1.1
container, with Bambu Studio already on Device and one connected AMS visible:

    docker compose --env-file env.local exec -T ams-touch python -m ams_touch activity

Add your usual Compose project option (for example `-p ams-touch-rc4`)
before `--env-file` if you use a named project. This command takes
screenshots and reads accessibility information under the local operation
lock. It does not click any printer control and does not change material
settings. Do not start a GUI write or catalog refresh during printing.

Expected classifications:

| Printer condition | Expected diagnostic |
| --- | --- |
| Active Pause and Stop, current nozzle above 200°C | running, high |
| Active Pause and Stop, low or unreadable temperature | running, controls-only |
| Active Resume and Stop | paused, controls-only |
| Hot nozzle without recognized controls | busy, uncertain |
| Cold/idle, absent or disabled controls | unknown, uncertain |
| Disconnected, unsupported view or layout | unknown, uncertain |

Nozzle OCR is calibrated to the known wide 2048×1091 Device view and A1 anchor.
Unrecognized readings are null. Above 200°C alone never proves a print is in
progress. Absent buttons do not prove idle. Test naturally occurring printing,
preparing, paused, completed and disconnected states against Bambu Studio;
report sanitized diagnostic JSON and actual printer state. Do not create
unattended writes based on this experimental result. Automatic idle
authorization, automatic background catalog refresh and startup GUI reads
are not enabled in the 0.1.1 WebUI.
