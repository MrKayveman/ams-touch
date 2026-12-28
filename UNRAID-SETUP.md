# AMS-Touch on Unraid — first-time setup

AMS-Touch is a community preview for a separate LinuxServer Bambu Studio Linux container with Pelorus, a Bambu Lab P1S and one original four-slot AMS. Native Windows Bambu Studio is unsupported. Keep the application on a trusted local network; never expose its HTTP interface or Pelorus directly to the internet. A trusted HTTPS reverse proxy is recommended.

## 1. Prepare Bambu Studio and appdata

- Configure the [LinuxServer Bambu Studio container](https://docs.linuxserver.io/images/docker-bambustudio/) with Pelorus enabled, its own `CUSTOM_USER` and `PASSWORD`, and mapped HTTPS port (usually 3001). Open its browser-based desktop, install the Bambu Network plug-in, sign in to your Bambu Lab account **inside Studio**, and verify the printer and AMS appear on Device.
- Reserve the Studio desktop during AMS-Touch operations. Stop other AMS-Touch instances, including any optional host follower, before installing another.
- Create a **new dedicated** appdata directory. The image runs as non-root UID:GID 10001:10001, so the host directory must be writable. For a fresh default installation, run on Unraid:

  ```sh
  install -d -o 10001 -g 10001 -m 0700 /mnt/user/appdata/ams-touch-unraid
  ```

  If this path already contains an installation, back it up and use a separate directory for a clean test. Do not recursively change existing data ownership or share appdata between active instances.

## 2. Install the container

Use the native Unraid template. Only four settings are required in the Docker editor:

| Field | Default / instruction |
|---|---|
| WebUI port | 8080 on an unused trusted-LAN host port |
| Appdata | `/mnt/user/appdata/ams-touch-unraid` → `/data` |
| WebUI username | admin (or your choice) |
| WebUI password | A unique password of 12+ characters |

Keep bridge networking and privileged mode off. Do not mount the Docker socket. Click Apply, then open the WebUI and sign in. Never post Unraid Apply output, which may reveal the WebUI password.

## 3. Configure AMS-Touch in the WebUI

**Use a desktop or laptop for the initial setup if possible.** Entering connection addresses, credentials and the printer serial is much easier with a keyboard. After configuration and the first catalog refresh, the normal AMS-Touch dashboard is designed for touchscreen use, including a dedicated tablet next to the printer. A desktop browser remains supported for everyday use too.

Open **Settings**. Supply the mapped HTTPS Bambu Studio address, e.g. `https://YOUR_NAS_IP:3001/api/pelorus`, and its **container WebUI** username and password, not its Bambu Lab cloud credentials. Select Celsius or Fahrenheit.

Keep **Verify Bambu Studio HTTPS certificate** enabled if the certificate is trusted and matches the address. LinuxServer may use a self-signed certificate. Prefer a trusted CA; if necessary on an isolated, trusted LAN, explicitly disable this check. HTTPS remains encrypted but server identity is no longer verified. Never disable printer MQTT TLS verification to solve a Pelorus error. To use a custom trusted Pelorus CA, advanced operators can mount it read-only and supply `PELORUS_CA_FILE` as an environment variable.

**Save and apply settings** tests the Studio desktop API (no clicks or changes), saves the connection privately in appdata and reloads the application automatically. A loading screen shows the verification and reconnection progress, then returns to the dashboard when the updated application is reachable. It does not restart the Docker container. If validation fails, correct the highlighted status message in Settings; if reconnection takes longer, use Retry connection rather than submitting again. On the dashboard refresh the filament catalog once after confirming the printer is idle and Studio is reserved. Four verified slots should appear.

Optional MQTT telemetry and automatic startup reads can be configured before or later. If MQTT is disabled, manual idle confirmation remains available.

## 4. Optional: printer status, humidity, temperature and startup read

In **Settings**, enable optional printer telemetry. Find the following on the physical P1S:

| Value | Where to find it |
|---|---|
| Printer IP address | Settings → WLAN; use the printer's own private IPv4 address |
| Printer serial | Settings → Device → Printer; [Bambu Lab Wiki: find the serial number](https://wiki.bambulab.com/en/general/find-sn) |
| LAN access code | Settings → WLAN; [Bambu Lab Wiki: local network settings](https://wiki.bambulab.com/en/knowledge-sharing/enable-lan-mode) |

Do not share the access code or serial publicly. LAN-only mode is not required on configurations that already allow compatible local MQTT. Consult Bambu Lab's documentation if access differs on your firmware.

**No terminal certificate preparation is normally required.** Save the printer settings. AMS-Touch uses the pinned public printer trust anchors shipped in the official Bambu Studio project to authenticate the actual printer's TLS chain and entered serial number, then saves its exact leaf certificate privately in appdata. Only the known legacy certificate-extension error may trigger a compatibility retry; certificate chain, validity and serial verification remain required. No printer access code is sent before trust is established, no cloud call is needed, and no Docker socket is mounted. If a printer's certificate changes, explicitly save again to enroll the new manufacturer-verified leaf; background reconnects never silently enroll a different certificate.

If automatic verification fails, check the IP and serial and verify that the installed AMS-Touch version contains current public Bambu CA certificates. The advanced certificate instructions and [verified host helper](scripts/prepare-mqtt-certificate.sh) remain available for special cases. They require independent trust; never accept a certificate merely because the printer presents it.

Save and apply. Check that printer status and AMS humidity/temperature populate. If MQTT cannot connect, review the specific diagnostic and adjust the settings. An enabled automatic startup read waits for a current, verified idle report and the ready Studio Device/AMS controls; it retries preflight within the startup window only before any GUI interaction has been attempted. It will not run if a catalog has not been created, and an interrupted slot read is not replayed.

## 5. Normal boot

Enable native Unraid **Auto Start** for both Bambu Studio and AMS-Touch, with Studio first if startup ordering is available. The toggles are independent. AMS-Touch waits for verified idle status and the ready Studio GUI (when needed). No host script or Docker socket is required for normal boot. The optional host follower is retained for operators specifically needing policy mirroring.

## 6. Existing installations and advanced options

Existing environment-only installations continue to work without saving WebUI settings. The settings form reads their non-secret values and accepts a blank password/access code to retain a previously configured secret for the same destination only; it never returns those secrets to the browser. Saving creates `/data/settings.json` (mode 0600) and saved fields take precedence over corresponding Docker environment variables. Legacy secret-file mounts remain supported. Back up appdata privately: this file contains credentials. Reverting to environment-only operation requires stopping the container and moving the saved settings file aside, not deleting the entire appdata directory.

A UI-managed connection uses a separate catalog and unverified slot-snapshot namespace per Studio/printer identity. The first save (including migration from an environment-only install) or a changed connection may require a fresh catalog refresh; existing files and usage history are retained. Once refreshed, the catalog survives application and container restarts.

The application retains the documented performance defaults from the image and advanced source/CLI configuration via environment variables. See [MQTT telemetry](MQTT-TELEMETRY.md), [packaging](PACKAGING.md), and [config.example](config.example). Catalog refresh reminders default to 30 minutes and never trigger an unattended catalog refresh; power users can override `AMS_CATALOG_REFRESH_MINUTES`.

### Troubleshooting

- **Appdata not writable:** create a dedicated host folder owned by UID:GID 10001:10001 with mode 0700; do not recursively change old installations.
- **Studio TLS error:** check the mapped HTTPS port, trust and certificate hostname. This is not the printer's certificate.
- **Studio credentials rejected:** use the LinuxServer container's CUSTOM_USER and PASSWORD, not your Bambu Lab account.
- **Printer certificate missing:** open Settings and save to perform automatic verification and recreate the trusted pin. The advanced helper can independently verify a leaf in appdata at `/data/printer-leaf.pem` if automatic verification fails.
- **Printer disconnected:** confirm the printer IP, serial, LAN access code and certificate. The initial verified status query is best effort; missing or stale idle evidence never authorizes automatic reads or writes.
