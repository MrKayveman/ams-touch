# Container distribution and Unraid installation

**Registry distribution preview.** The initial registry candidate was validated on the maintainer's x86-64 Unraid host; the native Community Apps template still requires a separate clean installation and catalog review before submission. The supported server stack remains the separate LinuxServer Bambu
Studio Linux container with Pelorus. Native Windows Bambu Studio is not
supported. This is not a standalone slicer or printer control daemon.

For a first-time Unraid installation, see the [field-by-field setup and defaults guide](UNRAID-SETUP.md) before opening the template.

## Build and publish

The container defaults to the web server (`serve`) on container port 8080,
with UID/GID 10001:10001 and no required Linux capabilities or Docker socket.
The existing Compose installation explicitly requests `serve` and remains
supported. Explicit CLI commands continue to be available as container arguments.

The Container build and distribution workflow builds a Linux AMD64 image and
runs the Python and JavaScript regression suite plus an isolated first-boot
smoke check. The smoke check has no printer access, no production credentials
and no network other than loopback. It verifies a writable new Docker volume,
HTTP authentication and the dashboard APIs with an empty catalog. It does
not validate the physical printer or Bambu Studio GUI.

- Pull requests to main validate without pushing.
- After merging and passing checks, run the workflow manually on main with
  **publish_candidate** selected. It pushes
  `ghcr.io/mrkayveman/ams-touch:candidate-<12-character-commit>` only.
- Complete the live Unraid candidate checklist below. Then prepare a new
  version (align VERSION, Python version, Compose image tag, application
  version display, release documentation and tests) and publish its GitHub
  release with tag `v<version>`. The release workflow repeats the build and
  checks before pushing the versioned image. Only GitHub's current stable
  release advances `latest`; prereleases do not.
- On first publication, verify the linked GHCR package and set its visibility
  to public when ready for external users. Test unauthenticated image pulls.
  Never claim availability before the pull succeeds. A candidate is not the
  stable release; never overwrite an existing version tag.
- The image contains the project license and third-party attribution; OCI
  labels provide the exact source revision, version, project and source URLs.
  Preserve the corresponding tagged source. For rollback, pin an earlier
  released version or digest; never retag the existing release.

### Fast GUI defaults and compatibility

Version 0.1.8 ships the maintainer-validated fast profile directly in the image, so registry users do not need to opt into ten settings manually. The source Docker build and fresh config.example use the same profile, and the staged Unraid template exposes each setting under Advanced View. Explicit existing environment values still override the image defaults.

| Setting | Distributed default |
|---|---|
| `AMS_DIRECT_SCROLL` | `true` |
| `AMS_FAST_COLOR` | `true` |
| `AMS_FAST_READBACK` | `true` |
| `AMS_ALT_SELECT` | `true` |
| `AMS_ALT_HEX` | `true` |
| `AMS_READBACK_SETTLE_SECONDS` | `0.5` |
| `AMS_FAST_PROFILE` | `true` |
| `AMS_DIRECT_HEX_ENTRY` | `true` |
| `AMS_PROFILE_READY_POLL` | `true` |
| `AMS_QUICK_TABS` | `true` |

These are the settings validated on the maintainer's English X11 P1S/Unraid installation. They do not remove exact pending/readback verification, the single-commit rule, idle admission or GUI locking. Other Studio versions, languages and desktops remain unvalidated. If navigation or a color shortcut fails, stop, inspect the uncommitted dialog, read AMS again and override the affected switch to false before recreating the container. Set `AMS_READBACK_SETTLE_SECONDS=1.5` for the previous pacing, or `AMS_FAST_READBACK=false` for the original three-second wait and independent detection. Never blindly repeat an uncertain write. MQTT fast reads and post-commit MQTT verification remain opt-in and require their separate verified configuration; no MQTT writes are added.

## Install a versioned registry image (manual Docker)

Complete the Bambu Studio prerequisites in [README](README.md#install). Create a new dedicated appdata directory, set owner 10001:10001 and mode 0700, and populate a private env.local from config.example (included in the release source archive). For first setup, set AMS_AUTO_READ_ON_START=false and AMS_MQTT_ENABLED=false; configure Pelorus credentials and trust, and unique WebUI credentials. The following example exposes the WebUI only on loopback; for trusted LAN access use your host's explicit LAN IP instead of 127.0.0.1, or use a trusted HTTPS reverse proxy.

```sh
# After the v0.1.8 release workflow has successfully published the image:
docker pull ghcr.io/mrkayveman/ams-touch:0.1.8
# From the directory containing your new, privately configured env.local:
install -d -o 10001 -g 10001 -m 0700 ./data
docker run -d --name ams-touch --restart unless-stopped \
  --network bridge --cap-drop ALL --security-opt no-new-privileges:true \
  -p 127.0.0.1:8080:8080 -v "$PWD/data:/data" \
  --env-file env.local ghcr.io/mrkayveman/ams-touch:0.1.8
```

Use a trusted CA read-only mount if required (see step 4 below); the optional host follower is not included in this manual command. Existing installs: stop the previous instance and suspend its follower, back up configuration/data, and use [DEPLOYMENT.md](DEPLOYMENT.md). The source-based Compose path remains supported. Use a unique container name and port for any isolated comparison, never two active instances against the same GUI. Verify the image before enabling any startup read.

## Unraid candidate test (not a production migration)

1. On a trusted x86-64 Unraid host, choose a **new** directory and unused port.
   For example, as root on Unraid, if the directory does not already exist:

       install -d -o 10001 -g 10001 -m 0700 /mnt/user/appdata/ams-touch-candidate

   Never recursively change ownership on someone else's existing data. Existing
   installs should follow [DEPLOYMENT.md](DEPLOYMENT.md) including backing up
   env.local and persistent data. Do not allow both old and new AMS-Touch
   instances to perform operations against the same Studio GUI.
2. Install LinuxServer Bambu Studio separately and follow the [README](README.md#install)
   prerequisites: Pelorus, HTTPS, username/password, network plug-in, login,
   intended printer visible. Reserve Studio before operation; keep the printer idle.
3. Create a manual Docker template from `packaging/unraid/ams-touch.xml`, replace
   its image tag with the exact tested candidate tag, map the new appdata path
   to `/data`, and select an unused host port (for example, 18080). Keep the
   template's independent start, bridge network, no privilege, all capabilities
   dropped, and no-new-privileges settings. Set unique WebUI credentials and
   the actual Pelorus address (for example, `https://YOUR_UNRAID_IP:3001/api/pelorus`).
   The Bambu Studio container WebUI username and password are its `CUSTOM_USER`
   and `PASSWORD` values, used to authenticate the browser-based desktop
   and Pelorus API. They are **not** the Bambu Lab cloud account login.
   The AMS-Touch WebUI uses its own separate credentials. Masking secrets in
   the UI does not encrypt Docker environment variables; Unraid may display
   them in the Docker command output, so do not share that output.
4. Keep TLS verification enabled using a trusted certificate. For local
   self-signed Pelorus certificates, mount a trusted CA file read-only at
   `/certs/pelorus-ca.pem`, set `PELORUS_CA_FILE=/certs/pelorus-ca.pem`, and
   follow the README. Only explicitly disable verification on a trusted,
   isolated LAN when necessary. The WebUI itself uses HTTP Basic authentication;
   restrict port access to trusted devices, prefer HTTPS, and never expose
   either service or Pelorus directly to the internet.
5. Leave MQTT off until configured; startup read defaults true but skips without a valid catalog and verified idle MQTT. Confirm the
   WebUI requires authentication, shows the initial setup screen, and can
   persist data at the new path. Stop the production AMS-Touch service
   (disable any live follower first) before testing actual GUI operations.
6. While the printer is idle and Studio reserved, validate catalog discovery,
   manual four-slot read, a single supervised change with matching physical
   filament and verified readback, and state restoration on container restart.
   Check active-print admission without attempting a material write during a
   print. Test optional [MQTT telemetry](MQTT-TELEMETRY.md) separately with
   verified idle reports and keep startup read enabled only after reserved-GUI
   behavior is established.
7. Stop/remove the candidate container; preserve candidate data/logs only if
   needed. Re-enable the verified original installation and any existing host
   follower. Never share the same data directory between active instances.

## Enable MQTT and automatic startup reads in Unraid

Initial native-template installation leaves **Optional MQTT telemetry** disabled until configured; **Automatic startup read** defaults true but cannot run without a valid catalog and verified idle MQTT. Set false if Studio is not reserved at startup. The first catalog refresh and Read AMS are supervised manual operations. Restoring a saved snapshot on restart does not by itself verify the current physical AMS or unlock editing.

After first setup, open **Docker → AMS-Touch → Edit → Show more settings**. Enable optional MQTT telemetry, then enter the printer's own private IPv4 address, exact serial and local LAN access code (or private read-only access-code file). These are separate from the Bambu Studio container WebUI credentials and Bambu Lab cloud login. Leave printer MQTT TLS verification enabled. For a verified dedicated printer certificate, fill **MQTT printer certificate host file** with the verified host file path. The template mounts it read-only at `/certs/printer-ca.pem`; keep **MQTT printer trusted certificate** at that default container path. Keep IP identity checks enabled unless the helper confirms the verified leaf does not match its IP. Leave legacy compatibility on auto; the container probes strict TLS and permits the known exception only for the exact verified leaf. Use the [host-side certificate helper](MQTT-TELEMETRY.md#automated-certificate-setup-on-the-docker-host) to automate certificate acquisition, serial verification and compatibility recommendations. See [MQTT-TELEMETRY.md](MQTT-TELEMETRY.md) for trust checks, compatibility options and secret handling. Never share serials, access codes or raw Unraid Apply output.

After Apply, wait for a fresh verified idle report. With an existing valid catalog and Bambu Studio reserved, the default-enabled **Automatic startup read** will be eligible on the next start. On subsequent container starts, AMS-Touch requests one read-only initial status snapshot after its verified MQTT subscription, then waits for fresh idle evidence (up to ten minutes) before its one-time read-only slot refresh. Set `AMS_MQTT_REQUEST_STATUS_ON_START=false` for strictly passive monitoring. If MQTT is missing, stale, unverified or the printer is active, the saved snapshot remains unverified until a successful authorized read. This is distinct from the optional MQTT fast-read and assignment-verification modes, which remain opt-in and may require read-only preset mounts.

## Troubleshooting: catalog refresh fails on fresh Unraid installation

If the WebUI starts but shows **Catalog refresh failed. Check Bambu Studio Device tab, close unexpected dialogs and retry.** even with the printer and AMS visible, check the Pelorus TLS configuration. LinuxServer's Bambu Studio container uses a self-signed HTTPS certificate by default, while the Unraid template enables TLS verification. Without a trusted certificate and matching hostname, the application may fail before any GUI interaction occurs. Accepting the browser's self-signed certificate warning does not establish trust inside AMS-Touch.

- **Preferred:** configure a trusted certificate matching the Pelorus URL; add a read-only path mapping for a verified CA/certificate at `/certs/pelorus-ca.pem` and set **Pelorus trusted CA file** to that container path if required. Keep **Verify Pelorus TLS** set to `true`.
- **Trusted isolated LAN only:** if the default self-signed certificate is not trusted and a trusted certificate cannot yet be configured, explicitly change **Verify Pelorus TLS** to `false` in the Unraid container editor and click Apply. This keeps HTTPS encryption but skips server identity verification and makes connections susceptible to interception or impersonation. The template retains the secure `true` default and never downgrades automatically.

After recreation, reserve Bambu Studio, confirm idle, and retry Refresh catalog. If the error remains, verify the URL, container WebUI credentials and network reachability before changing GUI settings. This setting is unrelated to MQTT's separate printer certificate trust. Do not expose AMS-Touch or Pelorus directly to the internet. See [the README troubleshooting guide](README.md#catalog-refresh-fails-even-though-bambu-studio-is-on-the-device-tab).

## Candidate validation record

- Candidate `candidate-40de94f29020` (v0.1.7 base) pulled successfully on FrankenNAS on December 28, 2026. The public download, Linux AMD64 architecture, authentication, non-root UID/GID, writable isolated appdata, catalog refresh, saved snapshot persistence, TLS-verified MQTT humidity/temperature and idle status, and gated automatic startup read were verified by the maintainer.
- The initial unconfigured candidate used slower conservative code defaults. Applying the ten performance settings listed above restored the maintainer's expected fast filament change. The v0.1.8 image bakes in those same settings and must pass CI before being published. Native Unraid template installation, the stable-image pull and wider compatibility testing are separate outstanding checks.

## Community Apps submission

The files in `packaging/unraid/` are **staging** assets, not a submitted app.
After a real pull of the stable public image and successful clean Unraid
installation:

1. Create a dedicated public template repository (recommended name
   `MrKayveman/unraid-templates`) from the official
   [Community Apps starter](https://github.com/unraid/unraid-community-apps-starter).
2. Copy the staged XML to `templates/ams-touch.xml` and
   `ca_profile.xml` to the repository root, with an OSI-approved LICENSE.
   Verify the icon, screenshot, documentation, issue tracker and package
   links resolve. The template points to the stable `latest` tag, while
   `Beta` truthfully identifies the preview; version pinning is possible.
   Confirm the Unraid scanner accepts the listed fields and their actual
   behavior on the target Unraid version.
3. In [Community Apps](https://ca.unraid.net/submit), validate and scan the
   repository, review the listing and resolve issues before submitting.
   A support forum topic can be added after establishment; the GitHub
   issue tracker is the current support link.
4. Only advertise Community Apps availability after approval/catalog listing.
   Keep the preview designation and current compatibility limitations visible.

The template intentionally does not install/manage the optional host-side live
follower or access Docker from inside AMS-Touch. If a user wants the existing
opt-in host manager, retain the source Compose deployment and follow
[FOLLOWER.md](FOLLOWER.md). Do not run the follower alongside a CA-managed
duplicate. Core MQTT parameters are provided under the template's advanced settings. Optional fast-read/assignment-verification parameters and read-only preset mounts can be added manually using the README and MQTT-TELEMETRY.md.
