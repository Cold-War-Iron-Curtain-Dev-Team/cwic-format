"""Regression tests: formatting may change layout, never what the game reads."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from pdx_format.config import FormatConfig  # noqa: E402
from pdx_format.file_io import format_file, process_text  # noqa: E402
from pdx_format.verify import layout_only  # noqa: E402
from pdx_format._shared.scanner import structural_balance  # noqa: E402


def fmt(text):
    return process_text(text, FormatConfig())[0]


class KeepsCode(unittest.TestCase):
    def assertLayoutOnly(self, before):
        after = fmt(before)
        self.assertIsNone(layout_only(before, after), after)
        self.assertEqual(fmt(after), after, "not idempotent")
        return after

    def test_escaped_quotes_stay_in_one_string(self):
        src = ('effect = {\n\tload_oob = { division = "name = \\"1st Infantry Division\\" '
               'division_template = \\"Infantry Division\\" start_experience_factor = 0.3" }\n}\n')
        out = self.assertLayoutOnly(src)
        self.assertIn('"name = \\"1st Infantry Division\\" division_template = '
                      '\\"Infantry Division\\" start_experience_factor = 0.3"', out)

    def test_question_mark_fallback_not_spaced(self):
        out = self.assertLayoutOnly('decision = {\n\tdays_re_enable = some_var?365\n}\n')
        self.assertIn('some_var?365', out)

    def test_case_is_never_changed(self):
        src = ('effect = {\n\tset_variable = { ROOT.currentMoney = FROM.PolReform }\n'
               '\tif = { limit = { or = { has_war = YES } } PREV = { Yes } }\n}\n')
        out = self.assertLayoutOnly(src)
        for word in ('ROOT.currentMoney', 'FROM.PolReform', 'or', 'YES', 'PREV', 'Yes'):
            self.assertIn(word, out)

    def test_no_blank_line_at_start(self):
        self.assertTrue(fmt('a = {\n\tb = c\n}\n').startswith('a = {'))

    def test_nested_raw_block_keeps_both_braces(self):
        src = 'x = {\n\tinverted_switch = {\n\t\tfoo = { bar = 1 }\n\t\tbaz = { qux = 2 }}\n}\n'
        out = self.assertLayoutOnly(src)
        self.assertEqual(structural_balance(out), 0)

    def test_refuses_instead_of_breaking(self):
        # Prose saved as .txt: formatting it would change words, so it is left alone.
        src = 'Notes: keep the atlas small ("larger than MAX_TEXTURE_SIZE" in error.log).\n'
        self.assertEqual(fmt(src), src)

    def test_brace_check_ignores_escaped_quote(self):
        self.assertEqual(structural_balance('a = "x \\" { y"\n'), 0)


class Verifier(unittest.TestCase):
    def test_catches_changed_token(self):
        self.assertIsNotNone(layout_only('a = ROOT.x', 'a = root.x'))

    def test_catches_split_word(self):
        self.assertIsNotNone(layout_only('a = b?1', 'a = b ? 1'))

    def test_catches_split_string(self):
        self.assertIsNotNone(layout_only('a = "x \\" y"', 'a = "x \\"\n y"'))

    def test_catches_unglued_strings(self):
        self.assertIsNotNone(layout_only('a = { "x""y" }', 'a = { "x" "y" }'))

    def test_catches_lost_comment(self):
        self.assertIsNotNone(layout_only('a = b # keep', 'a = b'))

    def test_allows_layout(self):
        self.assertIsNone(layout_only('a={b=c #x\n}', 'a = {\n\tb = c # x\n}\n'))


class Files(unittest.TestCase):
    def _roundtrip(self, name, data):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, name)
            with open(p, 'wb') as f:
                f.write(data)
            format_file(p, FormatConfig())
            with open(p, 'rb') as f:
                return f.read()

    def test_bom_kept(self):
        self.assertTrue(self._roundtrip('a.txt', b'\xef\xbb\xbfa={b=c}\n').startswith(b'\xef\xbb\xbfa'))

    def test_no_bom_added(self):
        self.assertTrue(self._roundtrip('a.txt', b'a={b=c}\n').startswith(b'a'))

    def test_localisation_untouched(self):
        data = b'\xef\xbb\xbfl_english:\n key:0  "Text"   \n'
        self.assertEqual(self._roundtrip('a_l_english.yml', data), data)


class Ignore(unittest.TestCase):
    def test_patterns(self):
        from pdx_format import ignore
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, ignore.IGNORE_FILE), 'w') as f:
                f.write('# generated\nhistory/states/\ncommon/*/gen_*.txt\natlas.txt\n')
            ignore._cache.clear()
            j = lambda *p: os.path.join(d, *p)
            self.assertTrue(ignore.is_ignored(j('history', 'states', '1-A.txt')))
            self.assertTrue(ignore.is_ignored(j('common', 'ideas', 'gen_x.txt')))
            self.assertTrue(ignore.is_ignored(j('map', 'terrain', 'atlas.txt')))
            self.assertFalse(ignore.is_ignored(j('history', 'countries', 'A.txt')))
            self.assertFalse(ignore.is_ignored(j('common', 'ideas', 'x.txt')))


class ExitCode(unittest.TestCase):
    def test_refused_file_exits_1(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bad.txt')
            with open(p, 'w') as f:
                f.write('a = { b = c }}\n')
            exe = os.path.join(os.path.dirname(__file__), '..', 'pdx-format')
            r = subprocess.run([sys.executable, exe, '-q', p], capture_output=True)
            self.assertEqual(r.returncode, 1)


if __name__ == '__main__':
    unittest.main()
