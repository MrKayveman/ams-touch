# Container distribution and Unraid installation

**Preview packaging; do not submit the Community Apps listing or switch a working
installation until a candidate has been validated on an isolated x86-64 Unraid
deployment.** The supported server stack remains the separate LinuxServer Bambu
Studio Linux container with Pelorus. Native Windows Bambu Studio is not
supported. This is not a standalone slicer or printer control daemon.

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
   the actual Pelorus address and credentials. Masking secrets in the UI does
   not encrypt Docker environment variables.
4. Keep TLS verification enabled using a trusted certificate. For local
   self-signed Pelorus certificates, mount a trusted CA file read-only at
   `/certs/pelorus-ca.pem`, set `PELORUS_CA_FILE=/certs/pelorus-ca.pem`, and
   follow the README. Only explicitly disable verification on a trusted,
   isolated LAN when necessary. The WebUI itself uses HTTP Basic authentication;
   restrict port access to trusted devices, prefer HTTPS, and never expose
   either service or Pelorus directly to the internet.
5. Leave MQTT and automatic startup read off for initial setup. Confirm the
   WebUI requires authentication, shows the initial setup screen, and can
   persist data at the new path. Stop the production AMS-Touch service
   (disable any live follower first) before testing actual GUI operations.
6. While the printer is idle and Studio reserved, validate catalog discovery,
   manual four-slot read, a single supervised change with matching physical
   filament and verified readback, and state restoration on container restart.
   Check active-print admission without attempting a material write during a
   print. Test optional [MQTT telemetry](MQTT-TELEMETRY.md) separately with
   verified idle reports and enable startup read only after reserved-GUI
   behavior is established.
7. Stop/remove the candidate container; preserve candidate data/logs only if
   needed. Re-enable the verified original installation and any existing host
   follower. Never share the same data directory between active instances.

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
duplicate. Optional MQTT parameters and read-only preset mounts can be added
manually using the README and MQTT-TELEMETRY.md.
