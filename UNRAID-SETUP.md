# AMS-Touch on Unraid — first-time setup and defaults

AMS-Touch is a community preview for a separate LinuxServer Bambu Studio Linux container with Pelorus, a Bambu Lab P1S and one original four-slot AMS. Native Windows Bambu Studio is unsupported. Keep both containers on a trusted local network; never expose the AMS-Touch HTTP interface or Pelorus directly to the internet.

## 1. Before opening the Docker template

- Configure LinuxServer Bambu Studio with `PELORUS=true`, its own `CUSTOM_USER` and `PASSWORD`, and its mapped HTTPS port (usually 3001). Open its browser-based desktop, install the Bambu Network plug-in, sign in to your Bambu Lab account **inside Bambu Studio**, and verify the intended printer and AMS appear on Device.
- Reserve Bambu Studio for AMS-Touch during operations. Stop other AMS-Touch instances and disable their optional host follower before installing another.
- Create a **new, dedicated** appdata directory on the Unraid terminal. Check that it does not already contain an installation or other data. For the default path on a new installation:

  ```sh
  install -d -o 10001 -g 10001 -m 0700 /mnt/user/appdata/ams-touch
  ```

  If that path already exists, back up existing installations and choose a new path for a clean test. Do not change ownership recursively or share it between active containers.

## 2. Basic settings: fill these in first

The following are the values presented by the **Unraid Docker template**, not necessarily the fallback defaults for an environment variable when running directly from source. The image is Linux AMD64.

| Field | Template default | What to do |
|---|---|---|
| Name | AMS-Touch | Keep unless another container already uses it. |
| Repository | `ghcr.io/mrkayveman/ams-touch:latest` | Keep for current release; pin a version if you prefer. |
| Network type | Bridge | Keep. |
| Privileged | Off | Keep off. Do not add the Docker socket or extra capabilities. |
| WebUI Port | `8080` | Choose an unused host port; internal port always 8080. Restrict access to the trusted LAN. |
| Appdata | `/mnt/user/appdata/ams-touch` | Use the dedicated directory created above; container path `/data`. |
| WebUI username | `admin` | Choose the username for AMS-Touch itself. |
| WebUI password | Blank (required) | Create a separate unique password at least 12 characters long. |
| Bambu Studio Pelorus URL | Blank (required) | Enter the HTTPS URL of the Bambu Studio container, e.g. `https://YOUR_UNRAID_IP:3001/api/pelorus`, using its actual mapped port. |
| Bambu Studio container WebUI username | Blank (required) | The separate Bambu Studio container's `CUSTOM_USER`, not the Bambu Lab account email. |
| Bambu Studio container WebUI password | Blank (required) | The separate Bambu Studio container's `PASSWORD`, not the Bambu Lab account password. |
| Verify Pelorus TLS | `true` | Keep on when the upstream certificate is trusted and hostname matches. LinuxServer normally uses a self-signed certificate; see below if the connection fails. |
| Temperature units | `C` | Keep Celsius or choose Fahrenheit (`F`). |
| Pelorus trusted CA file (advanced) | Blank | If using a private CA or separately verified certificate, add a read-only Path for it and enter the container path, e.g. `/certs/pelorus-ca.pem`. |

**Pelorus TLS:** LinuxServer's [Bambu Studio image](https://docs.linuxserver.io/images/docker-bambustudio/) normally presents a self-signed HTTPS certificate. AMS-Touch's template defaults to verifying server identity. Prefer a trusted certificate and matching hostname. If that is not available on your trusted isolated LAN, you may explicitly choose `false` for **Verify Pelorus TLS**: HTTPS remains encrypted but the server is no longer authenticated, making the connection vulnerable to interception or impersonation. Do not use this exception on an untrusted network. This is different from MQTT TLS, which must be verified for automatic idle authorization. See [catalog refresh troubleshooting](PACKAGING.md#troubleshooting-catalog-refresh-fails-on-fresh-unraid-installation).

Apply the template with MQTT and automatic startup read still disabled for initial setup. Open the AMS-Touch WebUI, sign in, reserve Studio, verify the printer is idle, refresh the filament catalog and read the AMS. Use a separate password for each service and never post the Unraid Apply output: it may print secrets in plaintext.

## 3. Advanced settings: what can stay at the default?

Open **Show more settings** in the Unraid container editor. Nothing in this section is required for a basic manual catalog and filament assignment.

| Field | Default | Recommended |
|---|---|---|
| Catalog due interval (minutes) | `30` | Keep 30 unless you want a different due reminder; 0 disables reminders. Refresh is manually initiated. |
| Automatic startup read | `false` | Keep off for initial setup. Enable after a valid catalog exists, MQTT has provided verified idle evidence, and Studio is reserved on startup. |
| Optional MQTT telemetry | `false` | Keep off for initial setup. Enable after configuring the fields and certificate below. |

The native template intentionally supplies `AMS_AUTO_READ_ON_START=false` on first install even though the application's fallback and source configuration default to true. The source config example also supplies `PELORUS_TLS_VERIFY=false` as a local compatibility choice; the Unraid template retains the secure true default. An automatic startup read is never authorized solely by setting its switch: it still requires fresh verified idle status.

### Performance settings

**Leave these unchanged for the tested Linux/X11 P1S setup.** The prebuilt image includes these exact defaults.

| Unraid field | Default |
|---|---|
| Native scrolling | `true` |
| Fast color selection | `true` |
| Fast verified readback | `true` |
| Color picker Alt+S | `true` |
| Color picker Alt+N | `true` |
| Readback settle (seconds) | `0.5` |
| Fast profile navigation | `true` |
| Direct guarded HEX entry | `true` |
| Profile readiness polling | `true` |
| Quick tab navigation | `true` |

These settings preserve the existing exact verification and idle safeguards. See [compatibility overrides](PACKAGING.md#fast-gui-defaults-and-compatibility) for troubleshooting a different desktop or Studio version.

## 4. Optional MQTT: defaults vs. the tested original P1S setup

MQTT is passive and read-only. It supplies temperature, humidity, printer status and verified idle evidence for the optional startup read. It is not required for manual filament management, and the printer can stay in cloud mode on compatible firmware.

**Do not simply copy every value from the compatibility column.** Start with the secure defaults; configure the printer's actual local identifiers and establish certificate trust. The right-hand column describes the original P1S whose certificate was verified against its serial, but did not match the IP address and required legacy X.509 compatibility.

| Unraid field | Shipped default | Tested P1S configuration once certificate trust is established |
|---|---|---|
| Optional MQTT telemetry | `false` | `true` after configuration |
| MQTT printer IP address | Blank | Printer's own private IPv4 address, not the NAS address |
| MQTT printer serial | Blank | Exact serial shown by the printer/device settings |
| MQTT printer LAN access code | Blank | Local code from the printer's WLAN screen, not the cloud or container password |
| MQTT access code file (optional) | Blank | Leave blank if entering the code directly. Alternatively enter a container path to a mounted private code file and leave the direct code blank. |
| Verify printer MQTT TLS | `true` | **true** |
| MQTT printer trusted certificate | Blank | `/certs/printer-ca.pem` after mounting the verified individual leaf certificate |
| MQTT verify printer IP identity | `true` | `false` **only** after independently verifying the printer's serial and using its dedicated certificate when the IP doesn't match the certificate |
| MQTT legacy certificate compatibility | `false` | `true` **only** for the verified older certificate rejected for strict X.509 extension checks |
| MQTT stale report timeout (seconds) | `300` | Keep 300 (5 minutes) unless troubleshooting field freshness; accepted range 30–3600 |
| Automatic startup read | `false` | `true` after verified MQTT idle and successful catalog discovery |

### Get and verify a printer certificate

Use the [host-side certificate helper](MQTT-TELEMETRY.md#automated-certificate-setup-on-the-docker-host) from the Unraid terminal. It copies the trusted local Bambu Studio CA, verifies the printer's serial and certificate, and saves the individual leaf in your dedicated appdata directory. It reports the certificate path and which compatibility options are needed. No Docker socket inside AMS-Touch, access code, or unverified trust-on-first-use is required. Replace the printer address, exact serial, appdata directory and Studio container name with your own values:

```sh
curl -fsSL https://raw.githubusercontent.com/MrKayveman/ams-touch/main/scripts/prepare-mqtt-certificate.sh -o /tmp/prepare-mqtt-certificate.sh
# Review the helper before running it.
bash /tmp/prepare-mqtt-certificate.sh bambustudio 192.168.1.100 YOURPRINTERSERIAL /mnt/user/appdata/ams-touch
```

Do not proceed if verification fails. The helper will not overwrite a different existing certificate; review any certificate/firmware change before replacing it. The [manual certificate process](MQTT-TELEMETRY.md#tested-secure-setup-using-bambu-studios-installed-ca) is still available. Pelorus TLS and printer MQTT TLS are independent; do not mix their certificates.

Once you have independently verified the printer leaf certificate, make it readable to UID 10001 and add a mapping in the container editor using **Add another Path, Port, Variable, Label or Device**:

| Path field | Value |
|---|---|
| Config type | Path |
| Name | MQTT printer certificate |
| Container path | `/certs/printer-ca.pem` |
| Host path | Full path to the verified `printer-leaf.pem` on your Unraid server |
| Access mode | Read Only |

Set **MQTT printer trusted certificate** to `/certs/printer-ca.pem`. The variable contains the container path; the mapping makes the actual file accessible. If using a private access-code file, add a separate read-only path mapping and ensure the application UID can read it.

Apply the configuration. MQTT reports may take time to arrive; the telemetry display initially says Waiting. Once live **verified idle** status is present, and your catalog has been refreshed, enable **Automatic startup read** and Apply again. On subsequent startups, the application waits up to ten minutes for verified idle evidence and reads the slots once. If the printer is active, telemetry is stale or unavailable, or the read fails, the saved snapshot remains unverified until an authorized read succeeds. This behavior is deliberate.

MQTT fast Read AMS and post-commit MQTT verification are additional opt-in features that require separate validated preset mounts and exact readback matching. They are not required for humidity/temperature or automatic startup reading.

## 5. Final checks

1. Verify the AMS-Touch WebUI requires a login and the correct slots/catalog appear after refresh and read.
2. Confirm safe fast assignment to a slot while the printer is idle and Bambu Studio is reserved.
3. Restart the container. The catalog and saved snapshot should persist. With startup read disabled the snapshot should be unverified; with verified MQTT configured and a fresh idle report, the enabled startup read should verify the slots.
4. Confirm live humidity/temperature if MQTT is enabled. If these are still waiting, see [MQTT troubleshooting](MQTT-TELEMETRY.md#troubleshooting-and-validation).
5. Confirm no other AMS-Touch container or follower is operating against the same Studio instance.

For migration, rollback, manual Docker installation or template development, see [PACKAGING.md](PACKAGING.md) and [DEPLOYMENT.md](DEPLOYMENT.md). The Community Applications listing is pending submission and approval; manual template testing does not mean the app is already listed.
