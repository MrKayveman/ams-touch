# Third-party provenance

The icon template in `ams_touch/vision.py` was reconstructed from geometry of Bambu Studio's `resources/images/ams_editable.svg` and `ams_editable_light.svg`, inspected in the installed application. Upstream: https://github.com/bambulab/BambuStudio (GNU Affero General Public License v3, https://github.com/bambulab/BambuStudio/blob/master/LICENSE). The exact upstream revision and asset-specific notices have not yet been recorded. Before public redistribution, verify these notices and include the required license text and attribution, or replace the template with an independently authored detector. AGPL-3.0 is the proposed license for the combined distribution, pending owner approval and verification. This candidate does not redistribute the Bambu Studio binary.

Runtime dependencies are installed from their upstream packages: OpenCV Python headless (https://github.com/opencv/opencv-python), NumPy (https://numpy.org), and the Python base image (https://hub.docker.com/_/python). Their respective notices and any bundled dependency licenses apply. Pelorus, AT-SPI and xdotool run in the separately installed LinuxServer container; this package does not distribute their binaries. Do not imply endorsement by upstream projects.

### Upstream Version and Tested Environment

- Bambu Studio version: 2.9.2.62
- Upstream release tag: v02.09.02.62
- Upstream release commit: 23a3375
- Tested environment: Bambu Studio running in Docker on Unraid
- Copyright (C) 2021-2025 Lunkuo

Upstream source:
https://github.com/bambulab/BambuStudio/tree/v02.09.02.62

Upstream license:
https://github.com/bambulab/BambuStudio/blob/v02.09.02.62/LICENSE

AMS-Touch is an independent community project and is
not affiliated with, endorsed by, or sponsored by Bambu Lab.
