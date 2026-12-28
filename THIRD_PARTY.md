
# Third-Party Attribution

## Bambu Studio

AMS-Touch incorporates reconstructed icon geometry in
`ams_touch/vision.py` for visual detection of AMS editing controls.

- Upstream project: https://github.com/bambulab/BambuStudio
- Copyright (C) 2021-2025 Lunkuo
- Upstream license: GNU Affero General Public License v3.0
- Installed version inspected: 2.9.2.62
- Corresponding upstream release: v02.09.02.62
- Tested environment: Docker on Unraid

### Original Assets

- `resources/images/ams_editable.svg`
- `resources/images/ams_editable_light.svg`

The original SVG geometry was adapted into Python-based
image detection templates. Neither installed SVG contained
a separate copyright or license declaration.

### Installed Asset SHA-256 Checksums

ams_editable.svg:
2181a4f0d28bcd1340606e9caf17a0bb9b59ea31da431f8c159e260d6ea1fe88

ams_editable_light.svg:
057fa45d5759290d1d6fca24475ade0b3c820235c1f5d07860d6402a51a4c9ab

### Upstream Source and License

Source:
https://github.com/bambulab/BambuStudio/tree/v02.09.02.62

License:
https://github.com/bambulab/BambuStudio/blob/v02.09.02.62/LICENSE

AMS-Touch is distributed under AGPL-3.0.
See the LICENSE file for the full license terms.

AMS-Touch does not redistribute the Bambu Studio binary.

The experimental activity detector also uses the normalized geometry and colors of the upstream Pause, Stop and Resume print control SVGs from the same version.


### Public printer trust anchors

`ams_touch/certificates/bambu-printer-ca.pem` is the unmodified public `resources/cert/printer.cer` CA bundle from Bambu Studio's AGPL-3.0 repository, pinned to commit `9d78c04efd9d0bb9354c1b7ee547a291c5d9f50e`. It contains public CA certificates, no private keys or user printer certificates. It is used solely for local printer TLS enrollment.

- Source: https://github.com/bambulab/BambuStudio/blob/9d78c04efd9d0bb9354c1b7ee547a291c5d9f50e/resources/cert/printer.cer
- License: https://github.com/bambulab/BambuStudio/blob/9d78c04efd9d0bb9354c1b7ee547a291c5d9f50e/LICENSE
- Git blob: `6d8dbcb39bdc068c9adac668193fba6a6b85b1d5`
- SHA-256: `36f2bcee347ec7adce719b5fd350099591a4d3d0ec4e039c7019890d78e152a0`

The bundle is verified in the application and CI; updates require a reviewed upstream revision and new pinned digest. No network download or system CA installation occurs at runtime.

## Runtime Dependencies

- Eclipse Paho MQTT Python (2.1.0; EPL-2.0 / EDL-1.0): https://github.com/eclipse-paho/paho.mqtt.python
- OpenCV Python Headless: https://github.com/opencv/opencv-python
- NumPy: https://numpy.org
- Tesseract OCR (Apache-2.0): https://github.com/tesseract-ocr/tesseract
- English trained data: https://github.com/tesseract-ocr/tessdata
- Python Docker base image: https://hub.docker.com/_/python

These dependencies retain their respective licenses and
copyright notices.

## External Components

Pelorus, AT-SPI and xdotool run in the separately installed
LinuxServer container. AMS-Touch does not distribute their
binaries.

## Independence

AMS-Touch is an independent community project and is not
affiliated with, endorsed by, or sponsored by Bambu Lab
or any of the upstream projects.

