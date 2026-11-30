import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from rebase import package_prefix, check_installed_xmls, rebase_pass, sha256


class InstalledGraphicsTests(unittest.TestCase):
    name = "lighting.xml"
    version = "test-mod"
    baseline = b'<A value="0"/>\n<B value="0"/>\n<C value="0"/>\n'
    enhanced = b'<A value="1"/>\n<B value="0"/>\n<C value="1"/>\n'

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.staging = Path(scratch.name)
        default = patch("rebase.DEFAULT_STAGING", self.staging)
        default.start()
        self.addCleanup(default.stop)
        self.original = self.pair(self.baseline, self.enhanced)
        self.previous = self.pair(self.baseline.replace(b'<B value="0"/>', b'<B value="2"/>'),
                                  self.enhanced.replace(b'<B value="0"/>', b'<B value="2"/>'))

    def pair(self, baseline, enhanced):
        return {f"baseline/{self.name}": baseline, f"enhanced/{self.name}": enhanced}

    def check(self, installed):
        check_installed_xmls(installed, original=self.original, updated=self.original,
                             staging=self.staging, mod_version=self.version)

    def record(self, pair, build="123", version=None):
        version = version or self.version
        package = self.staging / (package_prefix(version) + build)
        package.mkdir()
        entry = {"game_sha256": sha256(pair[f"baseline/{self.name}"]),
                 "enhanced_sha256": sha256(pair[f"enhanced/{self.name}"])}
        manifest = {"mod_version": version, "steam_build": build, "passes": {self.name: entry}}
        (package / "manifest.json").write_text(json.dumps(manifest))

    def test_consistent_paired_edits_are_preserved(self):
        base, tuned = self.previous.values()
        self.assertEqual(rebase_pass(self.name, base, self.baseline, self.enhanced).enhanced, tuned)
        with self.assertRaisesRegex(ValueError, "installed files are unchanged"):
            self.check(self.previous)

    def test_previous_record_must_match_both_files(self):
        self.record(self.previous)
        self.check(self.previous)
        for key in self.previous:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check({**self.previous, key: self.original[key]})

    def test_two_separate_records_cannot_be_combined(self):
        self.record(self.previous)
        self.record(self.original, build="456")
        with self.assertRaises(ValueError):
            self.check(self.pair(self.baseline, self.previous[f"enhanced/{self.name}"]))

    def test_another_mod_versions_record_cannot_authorize_a_swap(self):
        self.record(self.previous, version="different-mod")
        with self.assertRaises(ValueError):
            self.check(self.previous)

    def test_accept_original_and_current_game_pairs_without_history(self):
        for pair in (self.original, self.previous):
            check_installed_xmls(pair, original=self.original, updated=self.previous,
                                 staging=self.staging, mod_version=self.version)
