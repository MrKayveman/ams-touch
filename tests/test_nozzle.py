import subprocess
import unittest
from unittest.mock import Mock, patch
import numpy as np
from ams_touch.nozzle import parse_nozzle, nozzle_pgm, read_nozzle, corroborate


class Nozzle(unittest.TestCase):
    def test_strict_current_and_target(self):
        for text, expected in [('229 /230 °C', (229,230)), ('24 / 0 °C', (24,0)),
                               ('198 / 200 °C', (198,200)), ('200/230 °C', (200,230))]:
            self.assertEqual(parse_nozzle(text), expected)
        for text in ('229 230 °C', '229/230', '229/230 °F', '— /230 °C',
                     '600/230 °C', '229/230 °C 45/45 °C', '229 (230 °C'):
            self.assertIsNone(parse_nozzle(text))

    def test_crop_and_unsupported_layout(self):
        screen = np.full((1091,2048,3), 45, dtype=np.uint8)
        self.assertIsNone(nozzle_pgm(screen))
        screen[132:151,1570:1590] = 200
        pgm = nozzle_pgm(screen, (.77,.50))
        self.assertTrue(pgm.startswith(b'P5\n470 135\n255\n'))
        self.assertIsNone(nozzle_pgm(screen, (.5,.5)))
        self.assertIsNone(nozzle_pgm(screen[:800,:800]))

    def test_ocr_failure_is_unknown(self):
        with patch('ams_touch.nozzle.nozzle_pgm',return_value=b'pgm'):
            with patch('ams_touch.nozzle.subprocess.run',side_effect=FileNotFoundError):
                self.assertIsNone(read_nozzle(None))
            with patch('ams_touch.nozzle.subprocess.run',side_effect=subprocess.TimeoutExpired('ocr',5)):
                self.assertIsNone(read_nozzle(None))
            with patch('ams_touch.nozzle.subprocess.run',return_value=Mock(returncode=0,stdout='229 /230 °C'.encode())):
                self.assertEqual(read_nozzle(None),(229,230))

    def test_hot_current_with_active_pair_is_high_confidence(self):
        r=corroborate({'state':'running'},(229,230))
        self.assertEqual((r['state'],r['confidence']),('running','high'))
        self.assertEqual((r['nozzle_current_c'],r['nozzle_target_c']),(229,230))

    def test_cold_or_missing_never_overrides_active_controls(self):
        for temperature in ((198,230),(200,250),None):
            r=corroborate({'state':'running'},temperature)
            self.assertEqual((r['state'],r['confidence']),('running','controls-only'))

    def test_hot_without_controls_is_busy_not_printing(self):
        for state in ('unknown','busy'):
            self.assertEqual(corroborate({'state':state},(229,0))['state'],'busy')
        self.assertEqual(corroborate({'state':'unknown'},(24,230))['state'],'unknown')
        self.assertEqual(corroborate({'state':'paused'},(229,230))['state'],'paused')
        self.assertEqual(corroborate({'state':'unknown'},None)['state'],'unknown')
