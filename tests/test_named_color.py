"""Regressions for Studio's named palette colors, including pure black."""
import unittest
from unittest.mock import Mock, patch
from ams_touch.slots import parse_settings, color_icon, SettingsUnreadable
from ams_touch.assign import assign_slot, PendingSettingsError, select_color

def material(profile, color_display):
    return f'label "Filament"\nlabel "{profile}"\n[e5] icon\nlabel "Color"\nlabel "{color_display}"\n[e9] icon'

OLD=material('eSUN PETG Translucent Blue','(#0000FFFF)')
BLUE=material('Bambu PLA Basic','(#0000FFFF)')
BLACK=material('Bambu PLA Basic','Black (#000000FF)')

class NamedColor(unittest.TestCase):
    def test_named_black(self):
        self.assertEqual(parse_settings(BLACK),{'profile':'Bambu PLA Basic','color':'#000000FF'})
        self.assertEqual(color_icon(BLACK),'e9')

    def test_custom_and_other_named_colors(self):
        for value,expected in [('(#abcdefFF)','#ABCDEFFF'),
                               ('White (#ffffffff)','#FFFFFFFF'),
                               ('Light Blue (#00aaffFF)','#00AAFFFF'),
                               ('Black (#00000000)','#00000000')]:
            with self.subTest(value=value):
                text=material('PLA',value)
                self.assertEqual(parse_settings(text)['color'],expected)
                self.assertEqual(color_icon(text),'e9')

    def test_fail_closed_on_unreadable_and_duplicate_colors(self):
        for value in ['Black','Black (#000000)','Black (#000000FG)',
                      'Black (#000000FF) extra','Black (#000000FF) (#FFFFFFFF)']:
            text=material('PLA',value)
            with self.subTest(value=value):
                with self.assertRaises(SettingsUnreadable): parse_settings(text)
                with self.assertRaises(SettingsUnreadable): color_icon(text)
        duplicate=BLACK+'\nlabel "Color"\nlabel "(#FFFFFFFF)"'
        with self.assertRaises(SettingsUnreadable): parse_settings(duplicate)
        with self.assertRaises(SettingsUnreadable): color_icon(duplicate)

    @patch.dict('os.environ',{'AMS_FAST_COLOR':'true','AMS_ALT_HEX':'true','AMS_ALT_SELECT':'true','AMS_DIRECT_HEX_ENTRY':'false'})
    @patch('ams_touch.assign.require_focus')
    @patch('ams_touch.assign.wait_dialog',side_effect=[7,3])
    @patch('ams_touch.assign.hex_shortcut',return_value='12345')
    @patch('ams_touch.assign.refclick')
    @patch('ams_touch.assign.select_shortcut')
    def test_named_black_source_can_be_changed(self,select,ref,hexkey,wait,focus):
        client=Mock()
        select_color(client,2,3,'#FFFFFF',BLACK)
        ref.assert_called_once_with(client,3,'e9')
        client.tool.assert_called_once_with('type',text='#FFFFFF',replace=True,enter=True)

    def test_real_parser_assign_and_readback_named_black(self):
        for final,success in [(BLACK,True),
                              (material('Bambu PLA Basic','Black (#00000000)'),False),
                              (material('Bambu PLA Basic','Black'),False)]:
            with self.subTest(final=final):
                c=Mock()
                c.look.side_effect=[OLD,OLD,final,BLACK]
                with patch('ams_touch.assign.open_slot',side_effect=[(2,3,.98),(2,4,.98)]), \
                     patch('ams_touch.assign.require_focus'), \
                     patch('ams_touch.assign.require_material_only'), \
                     patch('ams_touch.assign.select_profile',return_value=(parse_settings(BLUE),BLUE)), \
                     patch('ams_touch.assign.select_color') as color, \
                     patch('ams_touch.assign.buttons',return_value=[{'bounds':{'x':10,'y':20,'w':90,'h':24}}]*3), \
                     patch('ams_touch.assign.click') as commit, \
                     patch('ams_touch.assign.wait_closed'), \
                     patch('ams_touch.assign.wait_for_ready'), \
                     patch('ams_touch.assign.close_readback') as close:
                    if success:
                        result=assign_slot(c,'A2','Bambu Lab','Bambu PLA Basic','#000000',lambda:True)
                        self.assertEqual(result['status'],'verified-readback')
                        self.assertEqual(result['color'],'#000000FF')
                        commit.assert_called_once()
                        close.assert_called_once_with(c,4)
                    else:
                        with self.assertRaises(PendingSettingsError):
                            assign_slot(c,'A2','Bambu Lab','Bambu PLA Basic','#000000',lambda:True)
                        commit.assert_not_called()
                    color.assert_called_once_with(c,2,3,'#000000',BLUE)
