# AMS-Touch v0.1.6 — AMS viewport recovery

A patch release for [#25](https://github.com/MrKayveman/ams-touch/issues/25), which could prevent GUI-backed reads and filament changes when the Bambu Studio AMS viewport extended outside its virtual desktop.

## What's fixed

- Safely detect the five edit icons within the visible portion of a clipped AMS viewport. Refuse clicks if the required icon geometry or confidence cannot be verified.
- Show a specific viewport error rather than the generic Bambu Studio not ready message.
- Optional automatic window fitting and display growth before a GUI operation. When Selkies Wayland exposes no larger advertised XRandR mode, use its native resize command on a recognized HEADLESS virtual output.
- Calculate the requested resolution from the actual viewport and display geometry. Never shrink the display, resize a physical output or proceed without fresh icon verification.

## Enable automatic recovery

The clipped-viewport detector is enabled automatically. To opt into recovery on a dedicated virtual Studio desktop, add these settings to your existing `env.local`:

```ini
AMS_GUI_AUTO_RECOVER_WINDOW=true
AMS_GUI_AUTO_RESIZE_DISPLAY=true
```

Both switches default to false. Recreate AMS-Touch to apply changes. The second switch may change the remote desktop size; incompatible setups should leave it disabled and adjust the desktop manually.

## Upgrade and validation

Builds locally as `ams-touch:0.1.6`. Preserve your existing environment, certificate/secret mounts, Compose customization and persistent data. See [DEPLOYMENT.md](DEPLOYMENT.md) and [config.example](config.example).

Maintainer confirmed the viewport fix on FrankenNAS with the original P1S/AMS setup; 86 focused regression tests passed with OpenCV mocked. Full real-image regression and compatibility outside that setup remain outstanding.

No changes to MQTT, the touchscreen picker, existing assignment/readback safety checks, or printer firmware. No MQTT writes and no mid-print edits.
