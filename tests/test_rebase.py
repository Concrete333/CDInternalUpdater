from pathlib import Path
import unittest

from rebase import check_installed_xmls, rebase_pass


class InstalledGraphicsTests(unittest.TestCase):
    name = "lighting.xml"
    baseline = b'<A value="0"/>\n<B value="0"/>\n<C value="0"/>\n'
    enhanced = b'<A value="1"/>\n<B value="0"/>\n<C value="1"/>\n'

    def test_recognize_previous_update_without_its_staging_folder(self):
        patched = self.baseline.replace(b'<B value="0"/>', b'<B value="2"/>')
        expected = self.enhanced.replace(b'<B value="0"/>', b'<B value="2"/>')
        self.assertEqual(rebase_pass(self.name, patched, self.baseline, self.enhanced).enhanced, expected)
        check_installed_xmls(
            Path("mod"), {"baseline/lighting.xml": patched, "enhanced/lighting.xml": expected},
            original={"baseline/lighting.xml": self.baseline, "enhanced/lighting.xml": self.enhanced},
        )

    def test_refuse_new_mod_settings_even_with_original_baseline(self):
        original = {"baseline/lighting.xml": self.baseline, "enhanced/lighting.xml": self.enhanced}
        installed = {**original, "enhanced/lighting.xml": self.enhanced.replace(b'"1"', b'"2"')}
        with self.assertRaisesRegex(ValueError, "may be from a newer mod"):
            check_installed_xmls(Path("mod"), installed, original=original)
