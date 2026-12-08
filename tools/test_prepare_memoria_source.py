"""Behavioral tests for source preparation; no game or network required."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import prepare_memoria_source as integration


class PrepareSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.checkout = self.root / 'checkout'
        self.checkout.mkdir()
        self.source = self.root / 'source'
        self.source.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.file = self.checkout / 'Assembly-CSharp/Example.cs'
        self.file.parent.mkdir()
        self.file.write_text('before\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        self.file.write_text('after\n')
        diff = self.git('diff')
        (self.source / 'memoria-hooks.patch').write_text(diff + '\n')
        self.git('restore', '.')
        (self.source / 'upstream.json').write_text(json.dumps({'targets': [
            {'name': 'fixture', 'commit': self.git('rev-parse', 'HEAD')}]}))
        (self.source / 'FF9DepthVRFieldRenderer.cs').write_text('renderer\n')
        self.addCleanup(patch.stopall)
        patch.object(integration, 'SOURCE', self.source).start()

    def git(self, *args):
        return integration.git(self.checkout, *args)

    def run_prepare(self, apply=False):
        with contextlib.redirect_stdout(io.StringIO()):
            integration.prepare(self.checkout, apply)

    def test_check_does_not_modify_checkout(self):
        self.run_prepare()
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertFalse((self.checkout / integration.TARGET).exists())

    def test_apply_and_refuse_reapplication(self):
        self.run_prepare(True)
        self.assertEqual(self.file.read_text(), 'after\n')
        self.assertEqual((self.checkout / integration.TARGET).read_text(), 'renderer\n')
        with self.assertRaises(ValueError):
            self.run_prepare(True)
        self.assertEqual(self.file.read_text(), 'after\n')

    def test_unknown_revision_refused(self):
        self.git('commit', '--allow-empty', '-qm', 'unknown')
        with self.assertRaisesRegex(ValueError, 'Unreviewed'):
            self.run_prepare(True)
        self.assertEqual(self.file.read_text(), 'before\n')

    def test_local_changes_preserved(self):
        for staged in (False, True):
            with self.subTest(staged=staged):
                self.file.write_text('user edit\n')
                if staged:
                    self.git('add', '.')
                with self.assertRaises(ValueError):
                    self.run_prepare(True)
                self.assertEqual(self.file.read_text(), 'user edit\n')

    def test_unrelated_changes_allowed(self):
        (self.checkout / 'notes.txt').write_text('user notes')
        self.run_prepare(True)
        self.assertEqual((self.checkout / 'notes.txt').read_text(), 'user notes')

    def test_existing_ignored_renderer_preserved(self):
        target = self.checkout / integration.TARGET
        target.parent.mkdir(parents=True)
        target.write_text('local renderer')
        (self.checkout / '.git/info/exclude').write_text(integration.TARGET + '\n')
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            self.run_prepare(True)
        self.assertEqual(target.read_text(), 'local renderer')
        self.assertEqual(self.file.read_text(), 'before\n')

    def test_patch_failure_does_not_copy_renderer(self):
        p = self.source / 'memoria-hooks.patch'
        p.write_text(p.read_text().replace('-before', '-not the base'))
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_prepare(True)
        self.assertEqual(self.file.read_text(), 'before\n')
        self.assertFalse((self.checkout / integration.TARGET).exists())


if __name__ == '__main__':
    unittest.main()
