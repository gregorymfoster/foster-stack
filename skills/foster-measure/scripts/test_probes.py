"""Tests for probes.py: that a probe is a fair question that cannot leak its answer, and that scoring is exact."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probes as P  # noqa: E402
from test_measure import add_commit, make_repo, scratch, tearDownModule  # noqa: E402,F401

BODY = 'def work(x):\n    return x + {n}\n'


def fixture():
    """A project with a measurement record in it, and later commits that change one file each."""
    root = make_repo({
        'src/billing/invoice.py': BODY.format(n=0),
        'src/auth/login.py': BODY.format(n=0),
        'src/search/indexer.py': BODY.format(n=0),
        'docs/foster/measure/2026-01-01/report.md': 'Hot file: src/auth/login.py\n',
    }, 'Start the project')
    add_commit(root, {'src/billing/invoice.py': BODY.format(n=1)}, 'Round invoice totals to two decimals when tax applies')
    add_commit(root, {'src/auth/login.py': BODY.format(n=1)}, 'Lock the account after five failed sign in attempts')
    add_commit(root, {'src/search/indexer.py': BODY.format(n=1)}, 'Skip hidden folders when building the search index')
    add_commit(root, {'src/auth/login.py': BODY.format(n=2)}, 'Fix the crash in src/auth/login.py when the password is empty')   # names its file
    add_commit(root, {'src/billing/invoice.py': BODY.format(n=2)}, 'chore: bump dependencies for the billing module')            # boring
    return root


class WorkItemTests(unittest.TestCase):
    def test_a_conventional_commit_scope_is_dropped_because_it_names_the_module(self):
        task = P.work_item('fix(context): load Keys under the mutex in Copy (#4854)', 'Copy read c.Keys before RLock.')
        self.assertTrue(task.startswith('load Keys under the mutex in Copy'), task)
        self.assertNotIn('context', task)
        self.assertNotIn('#4854', task)


class SelectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = fixture()
        cls.work = scratch('probe-work-')
        cls.key = os.path.join(scratch('probe-key-'), 'key.json')
        out = subprocess.run([sys.executable, str(Path(P.__file__)), 'select', cls.root, '--out', cls.work, '--key', cls.key,
                              '--n', '10', '--since', '10 years ago'], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr + out.stdout
        cls.key_data = json.loads(Path(cls.key).read_text())['key']
        cls.tasks = json.loads(Path(cls.work, 'tasks.json').read_text())

    def test_only_fair_commits_become_tasks(self):
        subjects = [k['subject'] for k in self.key_data]
        self.assertEqual(len(subjects), 3)
        self.assertFalse(any('src/auth/login.py' in s for s in subjects))   # a message that names its file gives the answer away
        self.assertFalse(any(s.startswith('chore') for s in subjects))
        self.assertFalse(any(s.startswith('Start') for s in subjects))      # the first commit adds files, it changes none

    def test_the_key_is_the_files_the_commit_changed_as_they_were_before_it(self):
        truth = {k['subject'].split()[0]: k['truth'] for k in self.key_data}
        self.assertEqual(truth['Round'], ['src/billing/invoice.py'])
        self.assertEqual(truth['Lock'], ['src/auth/login.py'])

    def test_a_probe_sees_the_code_before_the_commit_and_no_history_or_records(self):
        for task in self.tasks:
            repo = Path(task['repo'])
            self.assertFalse((repo / '.git').exists())
            self.assertFalse((repo / 'docs' / 'foster' / 'measure').exists())
            self.assertTrue((repo / 'src').is_dir())
        round_task = next(t for t, k in zip(self.tasks, self.key_data) if k['subject'].startswith('Round'))
        self.assertEqual((Path(round_task['repo']) / 'src/billing/invoice.py').read_text(), BODY.format(n=0))

    def test_nothing_a_probe_is_given_names_the_answer(self):
        for task, entry in zip(self.tasks, self.key_data):
            prompt = Path(task['prompt_file']).read_text()
            self.assertNotIn('"truth"', prompt)
            for path in entry['truth']:
                self.assertNotIn(path, prompt)
            self.assertIn('at most 15 tool calls', prompt)
        self.assertNotIn('truth', Path(self.work, 'tasks.json').read_text())
        self.assertFalse(os.path.realpath(self.key).startswith(os.path.realpath(self.work) + os.sep))   # the key is kept outside the probes' folder

    def test_the_key_records_how_many_files_a_guess_has_to_cover(self):
        self.assertTrue(all(k['source_files'] == 3 for k in self.key_data))   # three source files in the fixture, so a guess does well

    def test_the_same_seed_picks_the_same_tasks(self):
        again = os.path.join(scratch('probe-key-'), 'key.json')
        subprocess.run([sys.executable, str(Path(P.__file__)), 'select', self.root, '--out', scratch(), '--key', again,
                        '--n', '2', '--since', '10 years ago'], capture_output=True, check=True)
        first = [k['commit'] for k in json.loads(Path(again).read_text())['key']]
        second = [k['commit'] for k in json.loads(Path(self.key).read_text())['key']][:2]
        self.assertEqual(first, second)

    def test_the_cap_holds_unless_told_otherwise(self):
        out = subprocess.run([sys.executable, str(Path(P.__file__)), 'select', self.root, '--out', scratch(),
                              '--key', os.path.join(scratch(), 'k.json'), '--n', '500', '--since', '10 years ago'],
                             capture_output=True, text=True)
        self.assertIn('Capped at %d' % P.MAX_PROBES, out.stdout)

    def test_a_project_without_history_is_refused_with_a_reason(self):
        folder = scratch()
        out = subprocess.run([sys.executable, str(Path(P.__file__)), 'select', folder, '--out', scratch(),
                              '--key', os.path.join(scratch(), 'k.json')], capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('history', out.stderr)

    def test_the_keyword_ranker_finds_a_file_whose_name_matches_the_work_item(self):
        repo = next(t['repo'] for t, k in zip(self.tasks, self.key_data) if k['subject'].startswith('Skip hidden'))
        self.assertEqual(P.rank_files(repo, 'Skip hidden folders when building the search indexer')[0], 'src/search/indexer.py')


class ScoreTests(unittest.TestCase):
    ENTRY = {'id': 'p01', 'truth': ['a.py', 'b.py']}

    def test_the_interval_is_wide_for_ten_probes_and_total_for_none(self):
        low, high = P.wilson(5, 10)
        self.assertAlmostEqual(low, 0.237, places=2)
        self.assertAlmostEqual(high, 0.763, places=2)
        self.assertEqual(P.wilson(0, 0), (0.0, 1.0))
        self.assertLess(P.wilson(50, 100)[1] - P.wilson(50, 100)[0], 0.21)

    def test_found_needs_every_changed_file_and_hit_needs_the_right_one_first(self):
        both = P.score_one(self.ENTRY, {'files': ['a.py', 'x.py', 'b.py'], 'confidence': 0.9, 'calls': 7})
        self.assertTrue(both['found'] and both['hit'])
        partial = P.score_one(self.ENTRY, {'files': ['x.py', 'a.py']})
        self.assertFalse(partial['found'] or partial['hit'])
        self.assertEqual(partial['recall'], 0.5)

    def test_confident_wrong_invented_and_gave_up_are_told_apart(self):
        wrong = P.score_one(self.ENTRY, {'files': ['x.py'], 'confidence': 0.95}, repo_exists=lambda f: f != 'x.py')
        self.assertTrue(wrong['confident_wrong'])
        self.assertEqual(wrong['invented'], ['x.py'])
        unsure = P.score_one(self.ENTRY, {'files': ['x.py'], 'confidence': 0.3})
        self.assertFalse(unsure['confident_wrong'])
        nothing = P.score_one(self.ENTRY, None)
        self.assertTrue(nothing['gave_up'])
        self.assertFalse(nothing['found'])

    def test_paths_are_compared_after_cleaning_and_only_five_count(self):
        result = P.score_one(self.ENTRY, {'files': ['./a.py', 'a.py', 'b.py', 'c', 'd', 'e', 'f']})
        self.assertEqual(result['files'], ['a.py', 'b.py', 'c', 'd', 'e'])
        self.assertTrue(result['found'])

    def test_a_simulated_run_is_labelled_and_not_compared_with_a_subagent_run(self):
        results = [dict(P.score_one(self.ENTRY, {'files': ['a.py', 'b.py']}), subject='s')]
        summary = P.summarise(results)
        base = {'mode': 'subagent', 'summary': summary}
        text = P.render(summary, results, 'simulated', base)
        self.assertIn('weaker evidence', text)
        self.assertIn('Not comparable', text)

    def test_overlapping_intervals_are_not_called_a_change(self):
        now = P.summarise([P.score_one(self.ENTRY, {'files': ['a.py', 'b.py']}) if i < 6 else P.score_one(self.ENTRY, None) for i in range(10)])
        was = P.summarise([P.score_one(self.ENTRY, {'files': ['a.py', 'b.py']}) if i < 4 else P.score_one(self.ENTRY, None) for i in range(10)])
        text = P.render(now, [dict(P.score_one(self.ENTRY, None), subject='s')], 'subagent', {'mode': 'subagent', 'summary': was})
        self.assertIn('not evidence of change', text)


class ChanceTests(unittest.TestCase):
    def test_guessing_at_random_is_a_hypergeometric_draw(self):
        self.assertAlmostEqual(P.chance(7, 1), 15 / 21)          # five of seven files cover a given one with odds 5/7
        self.assertAlmostEqual(P.chance(100, 1), 0.05)
        self.assertEqual(P.chance(100, 6), 0.0)                  # more changed files than answers allowed: cannot be found
        self.assertEqual(P.chance(3, 2), 1.0)                    # fewer files than answers: always found
        self.assertIsNone(P.chance(None, 1))

    def test_a_small_project_says_so_in_the_report(self):
        entry = {'id': 'p01', 'truth': ['a.py'], 'source_files': 4}
        result = P.score_one(entry, {'files': ['a.py']})
        text = P.render(P.summarise([result]), [result], 'lexical')
        self.assertIn('probes say little here', text)


if __name__ == '__main__':
    unittest.main()
