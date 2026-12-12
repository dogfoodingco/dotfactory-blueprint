"""Real Git comparisons, including a shrink followed by a regression."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from python_noqa import suppressions


class NoqaTests(unittest.TestCase):
    def test_directives_only_in_comments(self):
        source = """text = '# noqa: E402'
# the reason for this import
import example  # NOQA: E402, F401
# ruff: noqa
# flake8: noqa: F401
"""
        self.assertEqual(list(suppressions(source)), [
            ('line', 'E402'), ('line', 'F401'), ('ruff', '*'), ('flake8', 'F401'),
        ])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.git('init', '-q')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'user.name', 'Fixture')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, env=self.env, text=True).strip()

    def commit(self, text):
        (self.root / 'one file.py').write_text(text)
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def check(self, expected, *options):
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().with_name('python_noqa.py')),
                                 '--root', str(self.root), *options],
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
        return result.stdout

    def test_inventory_growth_shrink_and_reintroduction(self):
        line = 'import module  # noqa: E402\n'
        base = self.commit(line)
        self.assertIn('1 paths, 1 noqa', self.check(0))
        self.commit('\n' + line)
        self.check(0, '--base', base)
        reduced = self.commit('')
        self.check(0, '--base', base)
        self.commit(line)
        self.assertIn('E402', self.check(1, '--base', reduced))
        self.check(0, '--revision', reduced, '--base', base)
        self.check(2, '--base', 'missing')

    def test_deletions_do_not_pay_for_new_scopes_rules_or_paths(self):
        base = self.commit('x = 1  # noqa: F401\n')
        (self.root / 'other.pyi').write_text('x: int  # noqa: F401\n')
        self.commit('# ruff: noqa: F401\ny = 2  # noqa: F402\nz = 3  # noqa\n')
        (self.root / 'other.pyi').unlink()
        report = self.check(1, '--base', base)
        for expected in ['other.pyi', 'ruff noqa F401', 'line noqa F402', 'line noqa *']:
            self.assertIn(expected, report)

    def test_unreadable_candidate_fails_without_source(self):
        self.commit('value = (  # noqa: F401\n')
        self.check(2)


if __name__ == '__main__':
    unittest.main()
