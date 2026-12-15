"""Keep the written rubric in step with the script that scores it. The stack's own tests in the
repository's scripts/ folder check the skill's format."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure as M  # noqa: E402  (only the tests import it: the scripts never import each other)

BODY = (SKILL / 'SKILL.md').read_text(encoding='utf-8').split('---\n', 2)[2]
RUBRIC = (SKILL / 'references' / 'rubric.md').read_text(encoding='utf-8')


class WrittenRubricMatchesScriptTests(unittest.TestCase):
    """The same fact is written once in the script and read here, so the prose cannot drift from what scores."""

    def test_the_pillars_in_the_instructions_are_the_scripts_pillars(self):
        rows = re.findall(r'^\| ([A-Z][A-Za-z ]+) \| (?:Can|Is|Would)', BODY, re.M)
        self.assertEqual(rows, [name for _, name, _ in M.PILLARS])
        for key, name, _ in M.PILLARS:
            if key in M.NEEDS_JUDGED:                             # these three have a section that says how to grade them
                self.assertRegex(RUBRIC, r'(?m)^## %s$' % re.escape(name), name)

    def test_the_target_table_is_the_scripts_target_table(self):
        table = re.search(r'\| Pillar \| Prototype \| Product \| Critical \|\n\| --- \|.*\n((?:\|.*\n)+)', RUBRIC)
        self.assertTrue(table, 'the rubric has no target table')
        written = {}
        for line in table.group(1).splitlines():
            cells = [c.strip() for c in line.strip('|').split('|')]
            written[cells[0]] = [int(c) for c in cells[1:]]
        for key, name, _ in M.PILLARS:
            self.assertEqual(written[name], [M.TARGETS[bar][key] for bar in M.BARS], name)

    def test_the_example_grades_load_and_use_the_rubrics_check_names(self):
        example = re.search(r'```json\n(\{"legibility".*?\})\n```', BODY, re.S)
        self.assertTrue(example, 'SKILL.md has no judged.json example')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'judged.json'
            path.write_text(example.group(1), encoding='utf-8')
            loaded = M.load_judged(str(path))
        self.assertEqual(set(loaded), M.NEEDS_JUDGED)             # every pillar that needs grades is in the example
        for key, entry in loaded.items():
            self.assertEqual(len(entry['checks']), 3, key)
            for check in entry['checks']:
                self.assertIn('`%s`' % check, RUBRIC, '%s check %s is not named in the rubric' % (key, check))
            self.assertIsNotNone(entry['score'])

    def test_every_pillar_in_the_script_has_a_target_and_a_section(self):
        for key, name, _ in M.PILLARS:
            for bar in M.BARS:
                self.assertIn(key, M.TARGETS[bar])
        self.assertTrue(M.NEEDS_JUDGED <= {k for k, _, _ in M.PILLARS})


if __name__ == '__main__':
    unittest.main()
