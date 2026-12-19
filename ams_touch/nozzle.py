"""Experimental read-only OCR of the nozzle row in the tested wide Device layout."""
import re
import subprocess

import numpy as np


def parse_nozzle(text):
    """Require both current and target temperatures and the Celsius unit."""
    match = re.fullmatch(r'\s*([0-9]{1,3})\s*/\s*([0-9]{1,3})\s*°\s*C\s*', text)
    if not match:
        return None
    current, target = map(int, match.groups())
    if not (0 <= current <= 350 and 0 <= target <= 350):
        return None
    return current, target


def nozzle_pgm(image, anchor=None):
    """Crop only the demonstrated nozzle row, not the bed or chamber.

    Anchor is the normalized A1 edit-icon location, when supplied by vision.detect.
    Reject substantially different layouts rather than interpreting unrelated text.
    RGB/BGR order is immaterial to this grayscale conversion.
    """
    if image is None or image.ndim != 3 or image.shape[2] != 3:
        return None
    height, width = image.shape[:2]
    if height < 600 or not 1.7 <= width / height <= 2.05:
        return None
    if anchor is not None and not (.72 <= anchor[0] <= .83 and .42 <= anchor[1] <= .58):
        return None
    # Measured from the supplied 2048 x 1091 Device screenshot.
    x1, x2 = round(width * 1562 / 2048), round(width * 1656 / 2048)
    y1, y2 = round(height * 129 / 1091), round(height * 156 / 1091)
    gray = image[y1:y2, x1:x2].astype(np.float32).mean(axis=2)
    if gray.size == 0:
        return None
    low, high = np.percentile(gray, [3, 97])
    if high - low < 12:
        return None
    gray = np.clip((gray - low) * 255 / (high - low), 0, 255).astype(np.uint8)
    if np.median(gray) < 127:
        gray = 255 - gray
    # Bilinear 5x enlargement for small, antialiased temperature text. PGM bytes
    # keep the OCR entirely in memory, with no extra Python imaging dependency.
    h, w = gray.shape
    xs = (np.arange(w * 5) + .5) / 5 - .5
    ys = (np.arange(h * 5) + .5) / 5 - .5
    up = np.array([np.interp(xs, np.arange(w), row) for row in gray])
    up = np.array([np.interp(ys, np.arange(h), col) for col in up.T]).T.round().astype(np.uint8)
    return f'P5\n{up.shape[1]} {up.shape[0]}\n255\n'.encode('ascii') + up.tobytes()


def read_nozzle(image, anchor=None):
    pgm = nozzle_pgm(image, anchor)
    if pgm is None:
        return None
    try:
        result = subprocess.run(
            ['tesseract', 'stdin', 'stdout', '--psm', '7', '-l', 'eng'],
            input=pgm, capture_output=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode:
        return None
    return parse_nozzle(result.stdout.decode('utf-8', errors='replace'))


def corroborate(result, temperature):
    """Temperature corroborates activity; it never establishes an idle state."""
    out = dict(result)
    current, target = temperature if temperature is not None else (None, None)
    out.update(nozzle_current_c=current, nozzle_target_c=target,
               confidence='uncertain')
    if out['state'] == 'running':
        out['confidence'] = 'high' if current is not None and current > 200 else 'controls-only'
        if out['confidence'] == 'high':
            out['reason'] = 'Active pause and stop SVG shapes; current nozzle above 200 C'
        else:
            out['reason'] = 'Active pause and stop SVG shapes; temperature low or unavailable'
    elif out['state'] == 'paused':
        out['confidence'] = 'controls-only'
    elif current is not None and current > 200:
        out['state'] = 'busy'
        out['reason'] = 'Current nozzle above 200 C; heating/cooling or other activity possible'
    return out
