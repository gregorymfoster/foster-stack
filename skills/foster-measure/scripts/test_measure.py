"""Tests for measure.py: the function readers against hand-counted code, the repeat and dead-code finders against
small fixtures, scoring against its anchors, and the whole run against a throwaway git repository."""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure as M  # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com', GIT_COMMITTER_NAME='t',
               GIT_COMMITTER_EMAIL='t@example.com')


SCRATCH = []


def scratch(prefix='measure-test-'):
    """A throwaway folder, removed when the tests in this module finish."""
    SCRATCH.append(tempfile.mkdtemp(prefix=prefix))
    return SCRATCH[-1]


def tearDownModule():
    for folder in SCRATCH:
        shutil.rmtree(folder, ignore_errors=True)


def make_repo(files, message='first'):
    """A throwaway git repository holding these files (path -> text). Returns its folder."""
    root = scratch()
    subprocess.run(['git', '-C', root, 'init', '-q'], check=True, env=GIT_ENV)
    add_commit(root, files, message)
    return root


def add_commit(root, files, message):
    for path, text in files.items():
        full = os.path.join(root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'w', encoding='utf-8') as handle:
            handle.write(text)
    subprocess.run(['git', '-C', root, 'add', '-A'], check=True, env=GIT_ENV)
    subprocess.run(['git', '-C', root, 'commit', '-q', '-m', message], check=True, env=GIT_ENV)


def by_name(funcs):
    return {f['name']: f for f in funcs}


PY = '''
def plain(a):
    return a


def branchy(a, b):
    """Docstring lines do not count."""
    if a and b:
        for i in range(a):
            if i % 2 or b:
                a += 1
    elif b:
        a -= 1
    return [x for x in range(a) if x]


class Base:
    def method(self, x, *rest, **named):
        try:
            return x
        except ValueError:
            return None
'''

JS = '''
// a comment with if and { brace
function plain(a) { return a; }

function branchy(a, b) {
  if (a && b) {
    for (let i = 0; i < a; i++) {
      if (i % 2 || b) { a += 1; }
    }
  } else if (b) {
    a -= 1;
  }
  const s = "if (x) { not code }";
  return a ? s : null;
}

const arrow = (x) => {
  while (x) { x--; }
  return x;
};

class Box {
  size(n) { return n > 1 ? n : 1; }
}
'''

GO = '''
package demo

func Plain(a int) int { return a }

func (s *Server) Handle(a, b int) int {
	switch a {
	case 1:
		return 1
	case 2:
		return 2
	}
	if a > 0 && b > 0 {
		for i := 0; i < a; i++ {
			a += i
		}
	}
	return a
}
'''

RUST = '''
pub fn pick(x: Option<u8>) -> u8 {
    match x {
        Some(1) => 1,
        Some(_) => 2,
        None => 0,
    }
}

fn private<'a>(s: &'a str) -> &'a str { s }

#[cfg(test)]
mod tests {
    fn only_in_tests() { if true { } }
}
'''

JAVA = '''
public class Demo {
    @Override
    public int count(int a, int b) throws Exception {
        if (a > 0) { return a; }
        return b;
    }
    private void helper() { }
}
'''


class FunctionReaderTests(unittest.TestCase):
    def test_python_complexity_nesting_and_size_are_exact(self):
        funcs = by_name(M.python_functions('demo.py', PY))
        self.assertEqual(funcs['plain']['cc'], 1)
        # 1 + if + (and) + for + if + (or) + elif + comprehension + its if = 9
        self.assertEqual(funcs['branchy']['cc'], 9)
        self.assertEqual(funcs['branchy']['depth'], 3)       # if > for > if
        self.assertEqual(funcs['branchy']['params'], 2)
        self.assertEqual(funcs['branchy']['nloc'], 8)        # the docstring and blank lines are left out
        self.assertEqual(funcs['method']['params'], 3)       # self is not counted; *rest and **named are
        self.assertEqual(funcs['method']['cc'], 2)

    def test_python_that_does_not_parse_is_reported_not_guessed(self):
        self.assertIsNone(M.python_functions('old.py', 'print "hello"\n'))

    def test_javascript_functions_are_found_with_complexity_and_nesting(self):
        funcs = by_name(M.brace_functions('demo.js', M.clean_brace(JS, 'js'), 'js'))
        self.assertEqual(funcs['plain']['cc'], 1)
        # 1 + if + (&&) + for + if + (||) + else-if + ternary = 8; the "if" in the string and comment are not counted
        self.assertEqual(funcs['branchy']['cc'], 8)
        self.assertEqual(funcs['branchy']['depth'], 3)
        self.assertEqual(funcs['arrow']['cc'], 2)
        self.assertEqual(funcs['size']['cc'], 2)
        self.assertEqual(funcs['arrow']['params'], 1)

    def test_go_methods_and_switch_cases(self):
        funcs = by_name(M.brace_functions('demo.go', M.clean_brace(GO, 'go'), 'go'))
        self.assertEqual(funcs['Plain']['cc'], 1)
        self.assertEqual(funcs['Handle']['cc'], 6)           # 1 + case + case + if + && + for
        self.assertEqual(funcs['Handle']['params'], 2)

    def test_rust_match_arms_count_and_lifetimes_do_not_break_the_reader(self):
        funcs = by_name(M.brace_functions('demo.rs', M.clean_brace(RUST, 'rust'), 'rust'))
        self.assertEqual(funcs['pick']['cc'], 4)             # 1 + three arms
        self.assertIn('private', funcs)
        self.assertTrue(funcs['private']['private'])
        self.assertFalse(funcs['pick']['private'])

    def test_java_annotation_and_throws_do_not_hide_the_method(self):
        funcs = by_name(M.brace_functions('Demo.java', M.clean_brace(JAVA, 'jvm'), 'jvm'))
        self.assertEqual(funcs['count']['cc'], 2)
        self.assertEqual(funcs['count']['params'], 2)
        self.assertTrue(funcs['count']['hook'])              # @Override: called by a framework or caller we cannot see
        self.assertTrue(funcs['helper']['private'])

    def test_rust_inline_tests_are_not_counted_as_code(self):
        root = make_repo({'src/lib.rs': RUST})
        project = M.Project(root)
        self.assertNotIn('only_in_tests', project.clean('src/lib.rs'))
        self.assertIn('src/lib.rs', project.inline_tests)


class ScoringTests(unittest.TestCase):
    def test_interpolation_runs_between_anchors_and_stops_at_the_ends(self):
        anchors = [(10, 5), (20, 4), (30, 3)]
        self.assertEqual(M.interpolate(0, anchors), 5)
        self.assertEqual(M.interpolate(15, anchors), 4.5)
        self.assertEqual(M.interpolate(99, anchors), 3)
        self.assertEqual(M.interpolate(2, [(0, 1), (4, 5)]), 3)   # works where a higher value is better

    def test_every_metric_belongs_to_a_pillar_and_its_anchors_are_ordered(self):
        pillars = {p[0] for p in M.PILLARS}
        for key, (pillar, label, unit, anchors) in M.METRICS.items():
            with self.subTest(metric=key):
                self.assertIn(pillar, pillars)
                values, scores = [a[0] for a in anchors], [a[1] for a in anchors]
                self.assertEqual(values, sorted(values))
                self.assertEqual(scores, sorted(scores) if scores[0] < scores[-1] else sorted(scores, reverse=True))
                self.assertEqual({min(scores), max(scores)}, {1, 5})
        for bar in M.BARS:
            self.assertEqual(set(M.TARGETS[bar]), pillars)
        self.assertLessEqual(M.NEEDS_JUDGED, pillars)

    def test_the_rubric_listing_names_every_metric_and_target(self):
        text = M.print_rubric()
        for pillar in M.PILLARS:
            self.assertIn(pillar[1], text)
        for metric in M.METRICS.values():
            self.assertIn(metric[1], text)

    def test_graded_pillars_have_no_score_until_graded_and_overall_waits_for_all_five(self):
        metrics = {'long_share': {'pillar': 'simplicity', 'score': 4.0}, 'net_gap': {'pillar': 'safety_net', 'score': 2.0}}
        pillars = M.pillar_scores(metrics, {})
        self.assertEqual(pillars['simplicity']['score'], 4.0)
        self.assertIsNone(pillars['safety_net']['score'])
        self.assertEqual(pillars['safety_net']['measured'], 2.0)
        graded = M.pillar_scores(metrics, {'safety_net': {'score': 4}})
        self.assertEqual(graded['safety_net']['score'], 3.0)       # the mean of the measured part and the grade
        self.assertIsNone(M.overall({'pillars': graded})[0])
        full = {k: {'score': 3.0} for k, _, _ in M.PILLARS}
        self.assertEqual(M.overall({'pillars': full}), (3.0, 5))

    def test_grades_come_from_checks_and_must_be_one_to_five(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'judged.json')
            Path(path).write_text(json.dumps({'legibility': {'checks': {'names': 4, 'map': 3, 'why': 2}, 'evidence': 'x'},
                                              'modularity': {'score': 4, 'evidence': 'y'}}))
            graded = M.load_judged(path)
            self.assertEqual(graded['legibility']['score'], 3.0)
            self.assertEqual(graded['modularity']['score'], 4)
            Path(path).write_text(json.dumps({'modularity': 4}))                 # a grade with no evidence is refused
            with self.assertRaises(SystemExit):
                M.load_judged(path)
            Path(path).write_text(json.dumps({'legibility': {'checks': {'names': 7}}}))
            with self.assertRaises(SystemExit):
                M.load_judged(path)
            Path(path).write_text(json.dumps({'beauty': 3}))
            with self.assertRaises(SystemExit):
                M.load_judged(path)


class FinderTests(unittest.TestCase):
    BLOCK = '\n'.join('    value_%d = compute(%d) + offset' % (i, i) for i in range(8))

    def test_a_copied_block_is_found_and_a_repeating_pattern_in_one_file_is_not(self):
        root = make_repo({
            'a.py': 'def one(offset):\n' + self.BLOCK + '\n    return value_0\n',
            'b.py': 'def two(offset):\n' + self.BLOCK + '\n    return value_7\n',
            'c.py': 'x = 1\n' * 40,
        })
        share, lines, blocks = M.duplication(M.Project(root))
        self.assertGreaterEqual(blocks[0]['lines'], 8)
        self.assertEqual({blocks[0]['a'].split(':')[0], blocks[0]['b'].split(':')[0]}, {'a.py', 'b.py'})
        self.assertTrue(all('c.py' not in b['a'] for b in blocks))
        self.assertGreater(share, 10)

    def test_imports_and_comments_alone_are_not_duplication(self):
        header = '\n'.join('import module_%d' % i for i in range(10)) + '\n' + '\n'.join('# note %d' % i for i in range(10)) + '\n'
        root = make_repo({'a.py': header + 'a = 1\n', 'b.py': header + 'b = 2\n'})
        self.assertEqual(M.duplication(M.Project(root))[0], 0)

    def test_dead_code_finds_a_name_nothing_mentions_and_skips_hooks_and_apis(self):
        root = make_repo({
            'app.py': 'def used():\n    return 1\n\n\ndef orphan_function():\n    return 2\n\n\ndef public_api():\n    return 3\n\n\n'
                      '@register\ndef decorated_hook():\n    return 4\n\n\nprint(used())\n',
            'notes.md': 'public_api is documented here\n',
        })
        project = M.Project(root)
        funcs, _, _ = M.all_functions(project)
        tokens, files = M.read_tokens(project)
        share, orphans, _ = M.dead_code(project, funcs, tokens, files, library=False)
        self.assertEqual([f['name'] for f in orphans], ['orphan_function'])
        self.assertGreater(share, 0)
        _, library_orphans, _ = M.dead_code(project, funcs, tokens, files, library=True)
        self.assertEqual(library_orphans, [])                      # public, so it may be someone's API

    def test_shared_state_counts_what_code_really_changes(self):
        root = make_repo({
            'a.py': 'REGISTRY = {}\nCOLORS = ["red"]\n\n\ndef add(k, v):\n    REGISTRY[k] = v\n\n\ndef bump():\n    global COUNT\n    COUNT = 1\n',
            'b.js': 'var fs = require("fs");\nlet cache = null;\nfunction fill() { cache = 1; }\n',
        })
        found, kloc = M.shared_state(M.Project(root))
        kinds = sorted((path, what) for path, _, what in found)
        self.assertEqual(kinds, [('a.py', 'global statement'), ('a.py', 'module-level value that code changes'),
                                 ('b.js', 'module-level variable that is reassigned')])
        self.assertGreater(kloc, 0)


class WholeRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        body = '\n'.join('def f%d(a):\n    if a > %d:\n        return a\n    return %d\n' % (i, i, i) for i in range(30))
        cls.root = make_repo({'pkg/core.py': body, 'pkg/util.py': 'def helper():\n    return 1\n',
                              'tests/test_core.py': 'from pkg.core import f1\n\n\ndef test_it():\n    assert f1(5) == 5\n',
                              '.github/workflows/ci.yml': 'name: ci\n'}, 'add core and tests')
        add_commit(cls.root, {'pkg/core.py': body + '\n\ndef extra(a):\n    return a\n'}, 'add extra')

    def test_a_run_scores_the_measured_pillars_and_holds_back_the_graded_ones(self):
        result = M.analyse(self.root)
        self.assertEqual(result['size']['functions'], 32)
        self.assertEqual(set(result['pillars']), {p[0] for p in M.PILLARS})
        self.assertIsNotNone(result['pillars']['simplicity']['score'])
        self.assertIsNone(result['pillars']['legibility']['score'])
        self.assertIsNotNone(result['pillars']['legibility']['measured'])
        self.assertIsNone(M.overall(result)[0])

    def test_the_same_commit_measures_the_same_twice(self):
        first, second = M.analyse(self.root), M.analyse(self.root)
        self.assertEqual(first['metrics'], second['metrics'])
        self.assertEqual(first['worst'], second['worst'])

    def test_grades_complete_the_scorecard_and_the_report_reads_them(self):
        judged = {k: {'score': 4, 'checks': {}, 'evidence': 'looked'} for k in M.NEEDS_JUDGED}
        result = M.analyse(self.root, judged=judged)
        result['overall'] = M.overall(result)[0]
        self.assertIsNotNone(result['overall'])
        text = M.render(result)
        self.assertIn('Overall', text)
        self.assertIn('| Legibility |', text)

    def test_a_changed_setting_is_called_out_before_the_trend_is_read(self):
        before = M.analyse(self.root)
        after = M.analyse(self.root, library=True, exclude=['pkg/util.py'])
        notes = M.comparable(after, json.loads(json.dumps(before)))
        self.assertTrue(any('--library' in n for n in notes))
        self.assertTrue(any('exclude' in n for n in notes))
        before['settings']['rubric'] = 0
        self.assertTrue(any('rubric changed' in n for n in M.comparable(after, before)))

    def test_movement_under_the_noise_floor_is_flat(self):
        self.assertEqual(M.move_of(3.2, 3.0), 'flat')
        self.assertEqual(M.move_of(3.4, 3.0), 'up')
        self.assertEqual(M.move_of(2.6, 3.0), 'down')
        self.assertEqual(M.move_of(None, 3.0), '')

    def test_an_earlier_commit_can_be_measured_without_touching_the_project(self):
        head_before = subprocess.run(['git', '-C', self.root, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout
        out = subprocess.run([sys.executable, str(Path(M.__file__)), self.root, '--at', 'HEAD~1'], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('31 functions', out.stdout)                     # before 'add extra'
        self.assertEqual(subprocess.run(['git', '-C', self.root, 'status', '--porcelain'], capture_output=True, text=True).stdout, '')
        self.assertEqual(subprocess.run(['git', '-C', self.root, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout, head_before)

    def test_the_command_line_saves_json_the_next_run_can_use_as_a_baseline(self):
        with tempfile.TemporaryDirectory() as out:
            path = os.path.join(out, 'run', 'measure.json')
            first = subprocess.run([sys.executable, str(Path(M.__file__)), self.root, '--json', path], capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            second = subprocess.run([sys.executable, str(Path(M.__file__)), self.root, '--baseline', path], capture_output=True, text=True)
            self.assertIn('Compared with the run of', second.stdout)
            self.assertNotIn('Not comparable', second.stdout)

    def test_a_folder_with_no_git_still_measures(self):
        root = scratch('measure-nogit-')
        Path(root, 'a.py').write_text('def a():\n    return 1\n')
        result = M.analyse(root)
        self.assertIsNone(result['history'])
        self.assertTrue(any('No git history' in c for c in result['caveats']))


class SourceTests(unittest.TestCase):
    def test_the_scripts_parse_under_python_3_8(self):
        # The skill promises Python 3.8: parse both scripts with its grammar.
        for name in ('measure.py', 'probes.py'):
            source = Path(__file__).resolve().parent.joinpath(name).read_text(encoding='utf-8')
            ast.parse(source, feature_version=(3, 8))

    def test_both_scripts_agree_on_what_a_test_and_a_source_file_are(self):
        import probes
        self.assertEqual(M.TESTS.pattern, probes.TESTS.pattern)
        self.assertEqual(M.GENERATED.pattern, probes.GENERATED.pattern)
        self.assertEqual(M.NOT_PRODUCT.pattern, probes.NOT_PRODUCT.pattern)
        self.assertEqual(set(M.LANG_BY_EXT), probes.SOURCE_EXTS)


if __name__ == '__main__':
    unittest.main()
