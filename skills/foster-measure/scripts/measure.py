#!/usr/bin/env python3
"""Score a codebase's quality on five pillars, against written thresholds, so two runs can be compared.

Reads the source tree and the git history and prints a Markdown scorecard: a 1 to 5 score for each
pillar, where the code is worst (weighted by how often it changes), and how every number moved since
the last run. What a script cannot judge (naming, whether the design says what the system is, whether
tests would catch a break) is read by the agent and passed in with --judged.

    python3 measure.py [path] [--json out.json] [--baseline last/measure.json] [--judged judged.json]
    python3 measure.py --rubric        print every threshold, the targets and what each pillar covers

Every number is a place to go and read code, not a verdict. Function boundaries are exact for Python
and approximate for other languages; the output's caveats say where the numbers are weak.

Needs Python 3.8 or later and nothing else: standard library only, no network. Reads the project and
writes only the --json file you name.
"""
import argparse
import ast
import bisect
import collections
import csv
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

if sys.version_info < (3, 8):
    sys.exit('measure.py needs Python 3.8 or later; this is Python %d.%d.' % sys.version_info[:2])

RUBRIC_VERSION = 1

# ---------------------------------------------------------------- the rubric
# Every threshold lives here, so the user can read and change the whole rubric in one place. A metric's
# score is found by laying its value on the anchors: at or beyond the first anchor it gets that score,
# between two anchors it is interpolated, and beyond the last it gets the last score. Change an anchor
# and RUBRIC_VERSION, and the next run says the old scores are not comparable.
#   duplication: the bands are the SIG maintainability model's (Heitlager, Kuipers, Visser 2007).
#   complexity:  the 10 and 20 limits are that model's moderate and high risk bands for McCabe complexity.
#   the rest:    judgment, checked against a handful of open-source projects. See references/rubric.md.
PILLARS = [
    ('simplicity', 'Simplicity', 'Is each piece easy to follow?'),
    ('redundancy', 'Redundancy', 'Is anything here twice, or not used at all?'),
    ('legibility', 'Legibility', 'Can a newcomer find things and trust the names?'),
    ('modularity', 'Modularity', 'Can one place change without surprising another?'),
    ('safety_net', 'Safety net', 'Would a mistake be caught before it ships?'),
]
# key: (pillar, label, unit, anchors as (value, score))
METRICS = {
    'complex_share': ('simplicity', 'Code in functions with cyclomatic complexity over 10', '%',
                      [(10, 5), (20, 4), (30, 3), (45, 2), (60, 1)]),
    'very_complex_share': ('simplicity', 'Code in functions with cyclomatic complexity over 20', '%',
                           [(0, 5), (5, 4), (10, 3), (15, 2), (25, 1)]),
    'long_share': ('simplicity', 'Code in functions longer than 60 lines', '%',
                   [(15, 5), (30, 4), (45, 3), (60, 2), (75, 1)]),
    'deep_share': ('simplicity', 'Code in functions nested more than 4 levels deep', '%',
                   [(2, 5), (6, 4), (12, 3), (20, 2), (30, 1)]),
    'duplication': ('redundancy', 'Code in repeated blocks of 6 or more lines', '%',
                    [(3, 5), (5, 4), (10, 3), (20, 2), (30, 1)]),
    'dead_share': ('redundancy', 'Function code that nothing else mentions', '%',
                   [(1, 5), (3, 4), (6, 3), (12, 2), (25, 1)]),
    'generic_share': ('legibility', 'Code in files named utils, helpers, common, misc and the like', '%',
                      [(2, 5), (5, 4), (10, 3), (20, 2), (35, 1)]),
    'big_file_share': ('legibility', 'Code in files longer than 600 lines', '%',
                       [(10, 5), (25, 4), (40, 3), (60, 2), (80, 1)]),
    'crowded_share': ('legibility', 'Files in folders that hold more than 25 source files', '%',
                      [(10, 5), (25, 4), (40, 3), (60, 2), (80, 1)]),
    'globals_per_kloc': ('modularity', 'Shared mutable state, per 1,000 lines', 'per kloc',
                         [(0.5, 5), (1.5, 4), (3, 3), (6, 2), (12, 1)]),
    'arch_cycles': ('modularity', 'Dependency cycles between components (from the architecture scan)', 'count',
                    [(0, 5), (1, 4), (3, 3), (6, 2), (12, 1)]),
    'arch_hidden': ('modularity', 'Files that change together with no import between them (architecture scan)', 'count',
                    [(0, 5), (3, 4), (8, 3), (15, 2), (30, 1)]),
    'arch_spread': ('modularity', 'Changes that touched 3 or more components (architecture scan)', '%',
                    [(10, 5), (20, 4), (30, 3), (45, 2), (60, 1)]),
    'net_gap': ('safety_net', 'Changes landing in files no test mentions', '%',
                [(10, 5), (20, 4), (35, 3), (55, 2), (75, 1)]),
    'checks': ('safety_net', 'Automatic checks present: tests, CI, a linter, static types (of 4)', 'of 4',
               [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)]),
}
# Metric -> the number's name in the scoreboard of the architecture review's scan.json. A test in scripts/test_stack.py
# checks that the other skill still writes these names.
ARCH_SCAN_KEYS = {'arch_cycles': 'component_cycles', 'arch_hidden': 'hidden_couplings',
                  'arch_spread': 'changes_touching_3plus_components_pct'}
BARS = ('prototype', 'product', 'critical')
# The lowest score a pillar should reach at each quality bar. A prototype is not scolded for what only
# a critical system needs. The user's own words in docs/foster/decisions.md can change these.
TARGETS = {
    'prototype': {'simplicity': 2, 'redundancy': 2, 'legibility': 2, 'modularity': 2, 'safety_net': 1},
    'product': {'simplicity': 3, 'redundancy': 3, 'legibility': 3, 'modularity': 3, 'safety_net': 3},
    'critical': {'simplicity': 4, 'redundancy': 4, 'legibility': 4, 'modularity': 4, 'safety_net': 4},
}
# Pillars whose measured part is only a slice of the question. They get a score only once the agent has read
# the code and graded the judged part, so a score in the history is never a measured slice standing in for the whole.
NEEDS_JUDGED = {'legibility', 'modularity', 'safety_net'}
MOVE = 0.3  # a pillar that moves less than this is reported as flat: one large file can shift a share this much

# Limits behind the function-level metrics, and how much code a size or share needs before it counts.
HARD_CC = 10         # above this a function has more paths than a reader holds in mind (SIG: moderate risk)
HARD_LINES = 60      # a function longer than this no longer fits on one screen
HARD_DEPTH = 4       # more than four nested levels is a bumpy road
BIG_FILE = 600       # lines; a file this long can't be held in one read
CROWDED_DIR = 25     # source files directly in one folder; past this a reader scans rather than picks
CLONE_LINES = 6      # SIG's minimum for a repeated block
MIN_NAME = 4         # shorter names are too common to say whether anything else mentions them
MAX_FILE_BYTES = 1_000_000
BULK_COMMIT_FILES = 30   # a commit touching more files than this is a move or a reformat, not one change
MIN_FUNCTIONS = 20       # with fewer functions than this the function-level shares mean little
THIN_HISTORY = 20

LANG_BY_EXT = {
    '.py': 'python', '.js': 'js', '.jsx': 'js', '.mjs': 'js', '.cjs': 'js', '.ts': 'js', '.tsx': 'js',
    '.mts': 'js', '.cts': 'js', '.go': 'go', '.rs': 'rust', '.java': 'jvm', '.kt': 'jvm', '.kts': 'jvm',
    '.cs': 'csharp', '.c': 'c', '.h': 'c', '.cc': 'c', '.cpp': 'c', '.cxx': 'c', '.hpp': 'c', '.hh': 'c',
    '.swift': 'swift', '.php': 'php', '.dart': 'dart',
    # Counted for size and duplication, but their functions are not measured.
    '.rb': 'other', '.ex': 'other', '.exs': 'other', '.lua': 'other', '.scala': 'other', '.vue': 'other',
    '.svelte': 'other', '.m': 'other', '.mm': 'other', '.sh': 'other', '.zig': 'other', '.hs': 'other',
    '.clj': 'other', '.ml': 'other', '.erl': 'other', '.fs': 'other', '.pl': 'other', '.groovy': 'other',
}
BRACE = {'js', 'go', 'rust', 'jvm', 'csharp', 'c', 'swift', 'php', 'dart'}
VENDORED = {'node_modules', 'vendor', 'third_party', 'Pods', 'Carthage', 'bower_components', 'site-packages',
            '.venv', 'venv', 'dist', 'build', 'out', 'target', '__pycache__', 'DerivedData', 'coverage'}
GENERATED = re.compile(r'\.min\.js$|\.generated\.|\.gen\.|_pb2(_grpc)?\.py$|\.pb\.go$|\.d\.ts$|(^|/)generated/'
                       r'|\.(g|freezed)\.dart$|\.(g|designer)\.cs$|(^|/)(locale|locales|i18n)/', re.I)
GENERATED_HEAD = re.compile(r'code generated|do not edit|@generated|autogenerated|auto-generated', re.I)
TESTS = re.compile(
    r'(^|/)(tests?|__tests__|specs?|e2e|cypress|playwright|fixtures|testdata|__mocks__|mocks|UITests)/'
    r'|(^|/)(test_[^/]+\.py|conftest\.py)$|[._-](test|spec|tests)\.[^/.]+$|_test\.(go|py|rs|rb|c|cc|cpp|dart)$'
    r'|[a-z0-9]Tests?\.(swift|java|kt|cs|php)$')
NOT_PRODUCT = re.compile(r'(^|/)(docs?|examples?|samples?|demos?|bench(es|marks?)?|website|\.?storybook)/', re.I)  # read, but not scored
DOCS_OR_EXAMPLES = re.compile(r'(^|/)(docs?|examples?|samples?|benchmarks?|scripts?|tools?|bin|cmd)/')
GENERIC_STEMS = {'util', 'utils', 'helper', 'helpers', 'common', 'misc', 'miscellaneous', 'shared', 'stuff',
                 'tools', 'toolbox', 'manager', 'managers', 'general', 'various', 'base'}
ENTRY_STEMS = {'main', '__main__', 'index', '__init__', 'setup', 'conftest', 'manage', 'wsgi', 'asgi', 'app',
               'cli', 'mod', 'lib', 'build', 'config', 'settings', 'server'}
SKIP_NAMES = {'main', 'init', 'new', 'run', 'setup', 'teardown', 'default', 'constructor', 'render', 'handler',
              'describe', 'it', 'test'}
CI_FILES = re.compile(r'(^|/)(\.github/workflows/[^/]+\.ya?ml|\.gitlab-ci\.yml|\.circleci/config\.yml|Jenkinsfile'
                      r'|azure-pipelines\.ya?ml|\.travis\.yml|bitbucket-pipelines\.yml|\.buildkite/[^/]+)$')
LINT_FILES = re.compile(r'(^|/)(\.?eslintrc[^/]*|eslint\.config\.[cm]?js|\.prettierrc[^/]*|biome\.jsonc?|ruff\.toml|\.ruff\.toml'
                        r'|\.flake8|\.pylintrc|pylintrc|tox\.ini|\.golangci\.ya?ml|rustfmt\.toml|\.rustfmt\.toml|clippy\.toml'
                        r'|checkstyle\.xml|\.editorconfig|\.clang-format|\.clang-tidy|\.swiftlint\.yml|phpcs\.xml[^/]*'
                        r'|\.rubocop\.yml|analysis_options\.yaml|detekt\.ya?ml|\.scalafmt\.conf|\.pre-commit-config\.yaml)$')
TYPE_FILES = re.compile(r'(^|/)(tsconfig[^/]*\.json|mypy\.ini|\.mypy\.ini|pyrightconfig\.json|pytype\.cfg|\.flowconfig'
                        r'|phpstan\.neon[^/]*|psalm\.xml)$')
TYPED_LANGS = {'go', 'rust', 'jvm', 'csharp', 'swift', 'c', 'dart'}  # their compilers check types already
TRIPLE = re.compile(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'')
ENV_READ = re.compile(r'os\.environ|os\.getenv|process\.env|os\.Getenv|os\.LookupEnv|env::var|System\.getenv'
                      r'|Environment\.GetEnvironmentVariable|\bgetenv\(|\$_ENV|\bENV\[')


def git(root, *args):
    """Run git in root and return its output, or None when git or the repository is not there."""
    try:
        done = subprocess.run(['git', '-C', root, '-c', 'core.quotePath=false', *args],
                              capture_output=True, encoding='utf-8', errors='replace')
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


# ---------------------------------------------------------------- the files

class Project:
    """The files of one project and what kind each is."""

    def __init__(self, root, exclude=()):
        self.root = root
        listed = git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard')   # new files count too: they are in the working tree
        if listed is not None:
            self.all = sorted(p for p in set(listed.split('\0')) if p and os.path.isfile(os.path.join(root, p)))
        else:
            self.all = []
            for folder, dirs, names in os.walk(root):
                dirs[:] = [d for d in dirs if d not in VENDORED and d != '.git']
                rel = os.path.relpath(folder, root)
                self.all += [n if rel == '.' else '%s/%s' % (rel, n) for n in names]
            self.all = sorted(p.replace(os.sep, '/') for p in self.all)
        self._text, self._clean, self.inline_tests = {}, {}, set()
        self.excluded = 0
        self.lang, self.tests = {}, set()
        for path in self.all:
            lang = LANG_BY_EXT.get(os.path.splitext(path)[1].lower())
            parts = path.split('/')[:-1]
            if not lang or any(d in VENDORED or d.startswith('.') for d in parts) or GENERATED.search(path):
                continue
            if NOT_PRODUCT.search(path) or any(fnmatch.fnmatch(path, pattern) for pattern in exclude):
                self.excluded += 1
                continue
            if GENERATED_HEAD.search(''.join(self.text(path).splitlines(True)[:6])):
                continue
            self.lang[path] = lang
            if TESTS.search(path):
                self.tests.add(path)
        self.source = sorted(p for p in self.lang if p not in self.tests)

    def text(self, path):
        if path not in self._text:
            full = os.path.join(self.root, path)
            try:
                if os.path.getsize(full) > MAX_FILE_BYTES:
                    self._text[path] = ''
                else:
                    with open(full, encoding='utf-8', errors='ignore') as handle:
                        self._text[path] = handle.read()
            except OSError:
                self._text[path] = ''
        return self._text[path]

    def drop(self, path):
        self._text.pop(path, None)

    def without_inline_tests(self, path, text):
        """Rust keeps unit tests in the file they test. Blank them out so they count as tests, not as code."""
        out, pos = [], 0
        for m in re.finditer(r'#\[cfg\(test\)\]\s*(?:pub\s+)?mod\s+\w+\s*\{', text):
            if m.start() < pos:
                continue
            depth, i = 1, m.end()
            while i < len(text) and depth:
                depth += (text[i] == '{') - (text[i] == '}')
                i += 1
            out += [text[pos:m.start()], re.sub(r'[^\n]', ' ', text[m.start():i])]
            pos = i
            self.inline_tests.add(path)
        return ''.join(out + [text[pos:]])

    def clean(self, path):
        """The file with comments and string literals blanked out (newlines kept); for Python also docstrings."""
        if path not in self._clean:
            lang, text = self.lang.get(path), self.text(path)
            if lang == 'python':
                text = TRIPLE.sub(lambda m: re.sub(r'[^\n]', ' ', m.group()), text)
                text = re.sub(r'(?m)^[ \t]*#.*$', '', text)
            elif lang in BRACE:
                text = clean_brace(text, lang)
                if lang == 'rust':
                    text = self.without_inline_tests(path, text)
            self._clean[path] = text
        return self._clean[path]


# ---------------------------------------------------------------- functions

def code_lines(text, lang):
    """Per line: does it hold code? Blank lines and comment-only lines do not."""
    if lang == 'python':
        return [bool(l.strip()) and not l.strip().startswith('#') for l in text.splitlines()]
    return [bool(l.strip()) for l in text.splitlines()]   # brace languages: text is already cleaned


def fn_record(path, name, line, end, cc, params, depth, private, method, hook, nloc=0):
    """One function. `hook` marks one a framework may call, so that nothing in the repository mentions it by name."""
    return {'file': path, 'name': name, 'line': line, 'end': end, 'cc': cc, 'params': params, 'depth': depth,
            'private': private, 'method': method, 'hook': hook, 'nloc': nloc}


# Statements that open a new level of nesting, and (with the branches below) add a path through the function.
NESTING = tuple(t for t in (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith,
                            getattr(ast, 'Match', None), getattr(ast, 'TryStar', None)) if t)
BRANCHES = (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)


def python_functions(path, text):
    """Every function in a Python file, measured exactly with the standard library's parser."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None
    mark = code_lines(text, 'python')
    match_case = getattr(ast, 'match_case', None)
    out = []

    def measure(fn):
        cc, deep = 1, 0

        def walk(node, depth):
            nonlocal cc, deep
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                    continue  # a nested function is its own unit
                if isinstance(child, BRANCHES):
                    cc += 1
                elif isinstance(child, ast.BoolOp):
                    cc += len(child.values) - 1
                elif isinstance(child, ast.comprehension):
                    cc += 1 + len(child.ifs)
                elif match_case and isinstance(child, match_case):
                    cc += 1
                # an `elif` is an If inside the previous If's orelse: it adds a branch, not a level
                elif_chain = isinstance(node, ast.If) and isinstance(child, ast.If) and child in node.orelse
                level = depth + (1 if isinstance(child, NESTING) and not elif_chain else 0)
                deep = max(deep, level)
                walk(child, level)
        walk(fn, 0)
        return cc, deep

    def visit(node, cls_has_bases, in_class):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                bases = [b for b in child.bases if not (isinstance(b, ast.Name) and b.id == 'object')]
                visit(child, bool(bases), True)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end = getattr(child, 'end_lineno', child.lineno)
                cc, deep = measure(child)
                args = child.args
                names = [a.arg for a in getattr(args, 'posonlyargs', []) + args.args + args.kwonlyargs]
                params = len([n for n in names if n not in ('self', 'cls')]) + bool(args.vararg) + bool(args.kwarg)
                decorators = [d for d in child.decorator_list
                              if not (isinstance(d, ast.Name) and d.id in ('staticmethod', 'classmethod', 'property'))]
                name = child.name
                dunder = name.startswith('__') and name.endswith('__')
                # a code line inside the function, minus its docstring
                doc = child.body[0] if child.body and isinstance(child.body[0], ast.Expr) \
                    and isinstance(getattr(child.body[0], 'value', None), ast.Constant) \
                    and isinstance(child.body[0].value.value, str) else None
                skip = set(range(doc.lineno, getattr(doc, 'end_lineno', doc.lineno) + 1)) if doc else set()
                nloc = sum(1 for i in range(child.lineno, end + 1) if i <= len(mark) and mark[i - 1] and i not in skip)
                out.append(fn_record(path, name, child.lineno, end, cc, params, deep, name.startswith('_') and not dunder,
                                     in_class, dunder or bool(decorators) or (in_class and cls_has_bases), nloc))
                visit(child, False, False)
            else:
                visit(child, cls_has_bases, in_class)

    visit(tree, False, False)
    return out


def brace_pattern(lang):
    """One pattern that blanks out comments and string literals, keeping every newline."""
    char_only = lang in ('go', 'rust', 'jvm', 'csharp', 'c', 'swift')  # a quote there marks one character or a lifetime
    single = r"'(?:\\.[^'\n]{0,8}|[^'\\\n])'" if char_only else r"'(?:\\.|[^'\\\n])*'"
    parts = [r'//[^\n]*', r'/\*.*?\*/', r'"""[\s\S]*?"""', r'"(?:\\.|[^"\\\n])*"', single]
    if lang in ('js', 'go', 'dart'):
        parts.append(r'`(?:\\.|[^`\\])*`')
    if lang == 'php':
        parts.append(r'#(?!\[)[^\n]*')
    return re.compile('|'.join(parts), re.S)


_PATTERNS = {}


def clean_brace(text, lang):
    if lang not in _PATTERNS:
        _PATTERNS[lang] = brace_pattern(lang)
    return _PATTERNS[lang].sub(lambda m: re.sub(r'[^\n]', ' ', m.group()), text)


CONTROL = re.compile(r'^(?:\}\s*)?(?:else|if|elseif|for|foreach|while|do|switch|try|catch|finally|synchronized|lock|'
                     r'using|fixed|unsafe|loop|match|unless|until|when|guard|defer|select|repeat)\b')
TYPE = re.compile(r'\b(?:class|struct|interface|enum|namespace|impl|trait|object|extension|protocol|union|module|record|mod|type'
                  r'|package)\b')
NOT_NAMES = {'if', 'for', 'while', 'switch', 'catch', 'synchronized', 'using', 'lock', 'foreach', 'return', 'new', 'sizeof',
             'typeof', 'else', 'do', 'try', 'finally', 'when', 'guard', 'select', 'defer', 'await', 'async', 'function'}
DECISION = re.compile(r'\b(?:if|elseif|elif|for|foreach|while|case|catch|when|unless|until|guard)\b|&&|\|\||\?\?'
                      r'|(?<=\s)\?(?=\s)')
NAMED_KEYWORD = re.compile(r'\b(?:function|func|fn|fun)\b\s*\*?\s*(?:\([^)]*\)\s*)?([A-Za-z_$][\w$]*)?')
NAMED_ASSIGN = re.compile(r'([A-Za-z_$#][\w$]*)\s*[:=]\s*(?:async\s*)?(?:function\b|\(|[A-Za-z_$][\w$]*\s*=>)')
METHOD = re.compile(r'^(?P<pre>[^()]*?)(?P<name>~?[A-Za-z_$#][\w$]*)\s*(?:<[^()]*>)?\s*\((?P<params>.*)\)'
                    r'\s*(?P<post>[^(){};=]*)$', re.S)


def count_params(head):
    start = head.find('(')
    if start < 0:
        return 0
    depth, commas, seen = 0, 0, False
    for ch in head[start:]:
        if ch in '([{<':
            depth += 1
        elif ch in ')]}>':
            depth -= 1
            if depth == 0:
                break
        elif ch == ',' and depth == 1:
            commas += 1
        elif not ch.isspace() and depth == 1:
            seen = True
    return commas + 1 if seen else 0


CONTINUES = re.compile(r'[,=(&|+\-*/:?.]$|->$|=>$')


def last_statement(head):
    """The text of the last statement in a head. Go, Swift and much JavaScript end statements at a newline, so what
    came before the function (a package line, imports, a variable) arrives in the same head."""
    depth, start = 0, 0
    for m in re.finditer(r'[()\[\]]|\n', head):
        if m.group() in '([':
            depth += 1
        elif m.group() in ')]':
            depth = max(0, depth - 1)
        elif depth == 0:
            before, after = head[start:m.start()].rstrip(), head[m.end():].lstrip()
            if before and not before.lstrip().startswith('@') and not CONTINUES.search(before) \
                    and not re.match(r'[.?:&|+,=*/-]|->|=>', after):
                start = m.end()
    return head[start:]


def classify(head, lang, inside_type):
    """What opens at a '{': ('fn', name, params, private, hook), or ('ctrl'|'type'|'other', ...)."""
    annotated = bool(re.search(r'@\w+', head)) and lang in ('jvm', 'csharp', 'swift', 'dart', 'php')
    head = last_statement(head)
    head = re.sub(r'@\w+(?:\([^)]*\))?', ' ', head).strip()
    head = re.sub(r'^(?:(?:case\b[^:]*|default|[A-Za-z_]\w*)\s*:(?!:)\s*)+', '', head)   # labels: `walk:` and `case 1:`
    if not head:
        return ('other',)
    if lang == 'rust' and head.endswith('=>'):
        return ('ctrl',)
    if CONTROL.match(head):
        return ('ctrl',)
    if re.search(r'\bnew\s+[\w.<>]+\s*\([^)]*\)\s*$', head) or re.match(r'^(?:\w+\s*)?[=:]\s*$', head):
        return ('other',)
    has_arrow = head.endswith('=>') and lang != 'rust'
    kw = NAMED_KEYWORD.search(head)
    if kw and re.search(r'\b(?:function|func|fn|fun)\b', head) and not TYPE.match(head.split('(')[0].strip()):
        name = kw.group(1) or (NAMED_ASSIGN.search(head).group(1) if NAMED_ASSIGN.search(head) else '<anonymous>')
        private = not re.search(r'\bexport\b|\bpub\b|\bpublic\b', head) if lang in ('js', 'rust', 'jvm', 'csharp', 'swift', 'php') \
            else name[:1].islower() if lang == 'go' else False
        after_name = head[kw.end(1):] if kw.group(1) else head   # Go puts a receiver in parentheses before the name
        return ('fn', name, count_params(after_name), private or ('private' in head.split()), annotated or 'override' in head.split())
    if has_arrow:
        found = NAMED_ASSIGN.search(head)
        return ('fn', found.group(1) if found else '<anonymous>', count_params(head), 'export' not in head, False)
    if TYPE.search(head.split('(')[0]) or head.startswith('static') and '(' not in head:
        return ('type',)
    found = METHOD.match(head)
    if found and found.group('name') not in NOT_NAMES and '=' not in found.group('pre'):
        words = head.split()
        private = bool({'private', 'fileprivate'} & set(words)) or found.group('name')[:1] in '_#' \
            or (lang == 'go' and found.group('name')[:1].islower())
        return ('fn', found.group('name'), count_params(head), private, annotated or 'override' in words)
    return ('other',)


def brace_functions(path, clean, lang):
    """Functions in a file written with braces. Approximate: it reads the shape of the text, not the grammar.
    Takes the text with comments and strings already blanked."""
    starts = [0]
    for m in re.finditer('\n', clean):
        starts.append(m.end())
    line_of = lambda offset: bisect.bisect_right(starts, offset)
    mark = [bool(l.strip()) for l in clean.splitlines()]
    out, stack, pos = [], [], 0   # stack entries: [kind, function record or None, depth in function]
    cur = lambda: stack[-1][1] if stack else None

    def count(segment):
        fn = cur()
        if fn is not None:
            fn['cc'] += len(DECISION.findall(segment)) + (segment.count('=>') if lang == 'rust' else 0)

    for m in re.finditer(r'[{};]', clean):
        segment, ch = clean[pos:m.start()], m.group()
        if ch == ';' and segment.count('(') > segment.count(')'):
            continue
        pos = m.end()
        if ch == '{':
            inside_type = bool(stack) and stack[-1][0] == 'type'
            kind = classify(segment, lang, inside_type)
            if kind[0] == 'fn':
                lead = len(segment) - len(segment.lstrip())
                at = m.start() - len(segment) + lead
                fn = fn_record(path, kind[1], line_of(at), 0, 1, kind[2], 0, kind[3], inside_type, kind[4])
                fn['parent_fn'] = cur() is not None
                out.append(fn)
                stack.append(['fn', fn, 0])
            else:
                count(segment)
                outer = stack[-1] if stack else [None, None, 0]
                depth = outer[2] + (1 if kind[0] == 'ctrl' else 0)
                if cur() is not None and kind[0] == 'ctrl':
                    cur()['depth'] = max(cur()['depth'], depth)
                stack.append([kind[0], cur(), depth])
        else:
            count(segment)
            if ch == '}' and stack:
                kind, fn, _ = stack.pop()
                if kind == 'fn':
                    fn['end'] = line_of(m.start())
    for fn in out:
        if not fn['end']:
            fn['end'] = fn['line']
        fn['nloc'] = sum(1 for i in range(fn['line'], fn['end'] + 1) if i <= len(mark) and mark[i - 1])
    return [fn for fn in out if fn['name'] != '<anonymous>' or fn['nloc'] > 3]


def read_lizard(path, project):
    """Functions from `lizard --csv`: NLOC, CCN, token, PARAM, length, location, file, function, long_name, start, end."""
    out, known = [], set(project.source)
    root = os.path.abspath(project.root)
    with open(path, encoding='utf-8', errors='ignore', newline='') as handle:
        for row in csv.reader(handle):
            if len(row) < 11:
                continue
            try:
                nloc, ccn, params, start, end = int(row[0]), int(row[1]), int(row[3]), int(row[9]), int(row[10])
            except ValueError:
                continue
            rel = os.path.relpath(row[6], root).replace(os.sep, '/') if os.path.isabs(row[6]) else row[6].lstrip('./')
            if rel in known:
                out.append(fn_record(rel, row[7].split('::')[-1], start, end, ccn, params, None, False, False, False, nloc))
    return out


def exclusive_lines(funcs):
    """Count each line of code once: a function's size leaves out the functions nested inside it. A long callback
    in a short setup function makes the callback long, not the setup."""
    stack = []
    for f in sorted(funcs, key=lambda f: (f['line'], -f['end'])):
        while stack and stack[-1]['end'] < f['line']:
            stack.pop()
        if stack and f['end'] <= stack[-1]['end']:
            stack[-1]['nloc'] -= f['nloc']
            f['nested'] = True
        stack.append(f)
    return funcs


def all_functions(project, lizard=None):
    """Functions of the production code, and how many files could not be read for them."""
    if lizard:
        return read_lizard(lizard, project), 0, {}
    funcs, unread, unsupported = [], 0, collections.Counter()
    for path in project.source:
        lang, text = project.lang[path], project.text(path)
        if lang == 'python':
            found = python_functions(path, text)
            if found is None:
                unread += 1
            else:
                funcs += exclusive_lines(found)
        elif lang in BRACE:
            funcs += exclusive_lines(brace_functions(path, project.clean(path), lang))
        else:
            unsupported[os.path.splitext(path)[1]] += 1
    return funcs, unread, unsupported


# ---------------------------------------------------------------- redundancy

IMPORT_LINE = re.compile(r'^(?:import\b|from\s+\S+\s+import\b|#\s*include\b|using\b|use\s+[\w:{]|package\b|require\(|'
                         r'(?:const|let|var)\s+[\w{},\s]+=\s*require\()')


def clone_rows(text):
    """The lines that count toward repetition, as (line number, text with its spacing evened out)."""
    rows = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = ' '.join(raw.split())
        if re.search(r'\w', line) and not IMPORT_LINE.match(line):
            rows.append((n, line))
    return rows


def first_copies(places):
    """The places a repeated window counts as a copy: not one that overlaps the last copy in the same file,
    which is a repeating pattern rather than a second copy."""
    taken, last = [], {}
    for fi, i in places:
        if fi in last and i - last[fi] < CLONE_LINES:
            continue
        last[fi] = i
        taken.append((fi, i))
    return taken


def mark_copies(kept, windows):
    """Flag every row inside a repeated window, and remember one partner copy for each place."""
    covered = {fi: bytearray(len(rows)) for fi, rows in kept.items()}
    partner = {}
    for places in windows.values():
        taken = first_copies(places) if len(places) > 1 else []
        if len(taken) < 2:
            continue
        for fi, i in taken:
            covered[fi][i:i + CLONE_LINES] = b'\x01' * CLONE_LINES
            partner.setdefault((fi, i), next(t for t in taken if t != (fi, i)))
    return covered, partner


def runs(flags):
    """(first, last) of each run of flagged rows."""
    i = 0
    while i < len(flags):
        if not flags[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(flags) and flags[j + 1]:
            j += 1
        yield i, j
        i = j + 1


def describe_block(files, kept, partner, fi, i, j):
    """One repeated block and where its copy is, reported once from the side that sorts first."""
    first = next((k for k in range(i, j + 1) if (fi, k) in partner), None)
    if first is None:
        return None
    pf, pi = partner[(fi, first)]
    there = max(pi - (first - i), 0)  # where this run's first line sits in the partner
    a = (files[fi], kept[fi][i][0], kept[fi][j][0])
    b = (files[pf], kept[pf][there][0], kept[pf][min(there + (j - i), len(kept[pf]) - 1)][0])
    if (a[0], a[1]) > (b[0], b[1]) or (a[0] == b[0] and b[1] <= a[2]):
        return None
    return {'lines': j - i + 1, 'a': '%s:%d-%d' % a, 'b': '%s:%d-%d' % b}


def duplication(project):
    """The share of production lines inside a block of CLONE_LINES or more lines that appears at least twice.
    Whitespace, blank lines, comments, imports and lines of pure punctuation do not count. Exact matches only,
    the way the SIG model defines it, so renamed copies are missed and the number errs low."""
    files = list(project.source)
    kept = {fi: clone_rows(project.clean(path)) for fi, path in enumerate(files)}
    windows = collections.defaultdict(list)
    for fi, rows in kept.items():
        for i in range(len(rows) - CLONE_LINES + 1):
            windows[hash('\n'.join(r[1] for r in rows[i:i + CLONE_LINES]))].append((fi, i))
    covered, partner = mark_copies(kept, windows)
    total = sum(len(rows) for rows in kept.values())
    dup = sum(sum(flags) for flags in covered.values())
    blocks = [b for fi, flags in covered.items() for i, j in runs(flags) for b in [describe_block(files, kept, partner, fi, i, j)] if b]
    blocks.sort(key=lambda b: -b['lines'])
    return (100.0 * dup / total if total else None), total, blocks


def read_tokens(project):
    """How many times each name appears in the whole repository, and in how many files."""
    count, files = collections.Counter(), collections.Counter()
    skip = re.compile(r'\.(png|jpe?g|gif|ico|pdf|zip|gz|woff2?|ttf|eot|mp[34]|mov|webp|svg|lock|map|wasm|bin|so|dll|exe)$', re.I)
    for path in project.all:
        if skip.search(path) or path.endswith(('package-lock.json', 'pnpm-lock.yaml')):
            continue
        names = re.findall(r'[A-Za-z_$#][\w$]*', project.text(path))
        count.update(names)
        files.update(set(names))
        if path not in project.lang:
            project.drop(path)
    return count, files


def dead_code(project, funcs, tokens, files, library):
    """Functions whose name appears nowhere else in the repository, not in a test, a doc or a string.
    Conservative: a name that is merely mentioned counts as used, so this finds less than is really dead."""
    count = tokens
    orphans, seen = [], 0
    for f in funcs:
        seen += f['nloc']
        name = f['name']
        if (f['hook'] or f.get('parent_fn') or len(name) < MIN_NAME or name.lower() in SKIP_NAMES or '<' in name or '.' in name
                or name.startswith(('test', 'Test', 'Benchmark', 'Example', 'Fuzz')) or (f['method'] and not f['private'])):
            continue
        if library and not f['private']:
            continue
        if count[name] <= 1:
            orphans.append(f)
    orphans.sort(key=lambda f: -f['nloc'])
    lines = sum(f['nloc'] for f in orphans)
    unreferenced = []
    for path in project.source:
        stem = os.path.splitext(path.rsplit('/', 1)[-1])[0]
        text = project.text(path)
        if (project.lang[path] not in ('python', 'js', 'rust', 'jvm') or stem in ENTRY_STEMS or len(stem) < MIN_NAME
                or DOCS_OR_EXAMPLES.search(path) or text.startswith('#!') or '__main__' in text or '[workspace]' in text):
            continue
        own = 1 if re.search(r'\b%s\b' % re.escape(stem), text) else 0
        if files[stem] - own <= 0:
            unreferenced.append(path)
    return (100.0 * lines / seen if seen else None), orphans, unreferenced


# ---------------------------------------------------------------- legibility, modularity, safety net

def source_lines(project):
    return {p: sum(1 for l in project.clean(p).splitlines() if l.strip()) for p in project.source}


def layout(project, loc):
    """Share of code in generically named files, in very long files, and in crowded folders."""
    total = sum(loc.values())
    if not total:
        return {}
    generic = [p for p in project.source if os.path.splitext(p.rsplit('/', 1)[-1])[0].lower() in GENERIC_STEMS
               or any(d.lower() in GENERIC_STEMS for d in p.split('/')[:-1])]
    big = [p for p in project.source if loc[p] > BIG_FILE]
    folder = collections.Counter(p.rsplit('/', 1)[0] if '/' in p else '' for p in project.source)
    crowded = [p for p in project.source if folder[p.rsplit('/', 1)[0] if '/' in p else ''] > CROWDED_DIR]
    return {'generic_share': 100.0 * sum(loc[p] for p in generic) / total,
            'big_file_share': 100.0 * sum(loc[p] for p in big) / total,
            'crowded_share': 100.0 * len(crowded) / len(project.source),
            'generic': sorted(generic, key=lambda p: -loc[p]), 'big': sorted(big, key=lambda p: -loc[p]),
            'crowded_folders': [(d or '.', n) for d, n in folder.most_common() if n > CROWDED_DIR]}


STATIC_MUTABLE = {   # syntax that is shared mutable state by itself
    'rust': re.compile(r'\bstatic\s+mut\b|\blazy_static!|\bthread_local!|\bstatic\s+\w+\s*:\s*[^=]*(?:Mutex|RwLock|Atomic\w*|RefCell|Cell|OnceCell|OnceLock)'),
    'jvm': re.compile(r'^\s*(?:(?:public|private|protected|internal)\s+)*static\s+(?!final\b|class\b|void\b|abstract\b)[\w<>\[\],.?\s]+?\s+\w+\s*(?:=|;)'),
    'csharp': re.compile(r'^\s*(?:(?:public|private|protected|internal)\s+)*static\s+(?!readonly\b|const\b|class\b|void\b|abstract\b)[\w<>\[\],.?\s]+?\s+\w+\s*(?:=|;)'),
    'php': re.compile(r'\bglobal\s+\$\w+'),
}
MUTATORS = r'(?:append|extend|add|update|pop|popitem|clear|setdefault|insert|remove|discard|sort|reverse)'
PYTHON_CONTAINERS = {'list', 'dict', 'set', 'defaultdict', 'Counter', 'deque', 'OrderedDict', 'WeakValueDictionary', 'WeakKeyDictionary'}


def reassigned(name, text):
    """Is this name assigned to again in the text? The declaration's own line must already be blanked."""
    text = re.sub(r'\b(?:var|let|const)\s+%s\b' % re.escape(name), '', text)   # a local of the same name is not this variable
    return bool(re.search(r'(?<![\w$.:])%s\s*(?:[-+*/%%&|^]|\*\*|<<|>>>?|\?\?|&&|\|\|)?=(?!=)|(?<![\w$.])%s\s*(?:\+\+|--)|(?:\+\+|--)%s\b'
                          % ((re.escape(name),) * 3), text))


def blank_line(text, number):
    lines = text.split('\n')
    lines[number - 1] = ''
    return '\n'.join(lines)


MUTABLE_LITERALS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)


def folder_of(path):
    return path.rsplit('/', 1)[0] if '/' in path else ''


def mutable_module_value(node):
    """The name a module-level statement binds to a list, dict, set or other container, or None."""
    if isinstance(node, ast.Assign) and node.targets:
        target = node.targets[0]
    elif isinstance(node, ast.AnnAssign):
        target = node.target
    else:
        return None
    if not isinstance(target, ast.Name) or target.id == '__all__':
        return None
    value = node.value
    if isinstance(value, MUTABLE_LITERALS):
        return target.id
    if isinstance(value, ast.Call) and getattr(value.func, 'id', getattr(value.func, 'attr', '')) in PYTHON_CONTAINERS:
        return target.id
    return None


def python_shared_state(path, text):
    """Module-level containers that code changes, and `global` statements. None when the file does not parse."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return None
    found = []
    for node in tree.body:
        name = mutable_module_value(node)
        if name and re.search(r'\b%s\s*(?:\.%s\(|\[[^\]\n]*\]\s*(?:[-+*/|&^]|//)?=(?!=)|\s*[|+]=)' % (re.escape(name), MUTATORS), text):
            found.append((path, node.lineno, 'module-level value that code changes'))
    return found + [(path, n.lineno, 'global statement') for n in ast.walk(tree) if isinstance(n, ast.Global)]


def js_state(line, n, clean, depth):
    top = re.match(r'\s*(?:export\s+)?(?:let|var)\s+([\w$]+)', line) if depth == 0 else None
    if top and reassigned(top.group(1), blank_line(clean, n)):
        return 'module-level variable that is reassigned'
    if re.search(r'\b(?:window|globalThis|global)\.\w+\s*=(?!=)', line):
        return 'assignment to a global object'
    return None


def go_state(line, package, depth):
    top = re.match(r'var\s+(\w+)\b', line) if depth == 0 else None
    if top and top.group(1) != '_' and reassigned(top.group(1), package.replace(line, '', 1)):
        return 'package-level variable that is reassigned'
    return None


def static_state(lang, line):
    if STATIC_MUTABLE[lang].search(line) and not re.search(r'\bfinal\b|\bconst\b|\breadonly\b|\bfunction\b|=>', line):
        return 'mutable static'
    return None


def brace_shared_state(path, lang, clean, package):
    """Reassigned top-level variables (JavaScript, Go), writes to global objects and mutable statics, line by line."""
    found, depth = [], 0
    for n, line in enumerate(clean.splitlines(), 1):
        if lang == 'js':
            what = js_state(line, n, clean, depth)
        elif lang == 'go':
            what = go_state(line, package, depth)
        else:
            what = static_state(lang, line)
        if what:
            found.append((path, n, what))
        depth += line.count('{') - line.count('}')
    return found


def shared_state(project):
    """Module-level state that code elsewhere really changes, `global` statements, mutable statics.
    Returns the places found and the thousands of lines measured over."""
    package_text = collections.defaultdict(str)
    for path in project.source:
        if project.lang[path] == 'go':
            package_text[folder_of(path)] += project.clean(path) + '\n'
    found, lines = [], 0
    for path in project.source:
        lang = project.lang[path]
        if lang == 'python':
            hits = python_shared_state(path, project.text(path))
        elif lang in ('js', 'go') or lang in STATIC_MUTABLE:
            hits = brace_shared_state(path, lang, project.clean(path), package_text.get(folder_of(path), ''))
        else:
            continue
        if hits is None:
            continue
        lines += sum(1 for l in project.clean(path).splitlines() if l.strip())
        found += hits
    return found, lines / 1000.0


def env_readers(project):
    return [p for p in project.source if ENV_READ.search(project.text(p))]


def checks_present(project, loc):
    """Which of four automatic checks the project has: tests, CI, a linter, static types."""
    names = set(project.all)
    config = ''.join(project.text(p) for p in ('pyproject.toml', 'setup.cfg', 'package.json', 'tox.ini') if p in names)
    typed = sum(loc[p] for p in project.source if project.lang[p] in TYPED_LANGS) > sum(loc.values()) / 2
    has = {
        'tests': bool(project.tests),
        'CI': any(CI_FILES.search(p) for p in names),
        'linter': any(LINT_FILES.search(p) for p in names) or bool(re.search(r'\[tool\.(ruff|flake8|pylint|black)\]|^\[(flake8|pylint)|"eslint|"biome|"prettier', config, re.M)),
        'static types': typed or any(TYPE_FILES.search(p) for p in names) or bool(re.search(r'\[tool\.(mypy|pyright)\]|"typescript"', config)),
    }
    return has


def test_gap(project, loc, commits):
    """Share of changes (or, with no history, of code) landing in files that no test mentions."""
    test_names, test_paths = set(), ' '.join(project.tests).lower()
    for path in project.tests:
        test_names.update(re.findall(r'[A-Za-z_$#][\w$]*', project.text(path)))
        project.drop(path)
    untested = []
    for path in project.source:
        stem = os.path.splitext(path.rsplit('/', 1)[-1])[0]
        if stem in ENTRY_STEMS or stem == 'mod':
            stem = path.rsplit('/', 2)[-2] if path.count('/') else stem
        if stem not in test_names and stem.lower() not in test_paths and path not in project.inline_tests:
            untested.append(path)
    weight = {p: commits.get(p, 0) for p in project.source}
    if not sum(weight.values()):
        weight = loc
    total = sum(weight.values())
    return (100.0 * sum(weight[p] for p in untested) / total if total else None), untested, weight


# ---------------------------------------------------------------- history

def read_history(root, since, rev='HEAD'):
    """Commits in the window as lists of changed paths, newest first; None when there is no git history."""
    out = git(root, 'log', rev, '--since=' + since, '--no-merges', '--relative', '--name-only', '--format=%x01')
    if out is None:
        return None
    return [[p for p in chunk.split('\n') if p] for chunk in out.split('\x01')[1:]]


def churn_of(commits, source):
    """Changes per source file, leaving out bulk commits (moves, reformats) that say nothing about where work goes."""
    known, churn, used = set(source), collections.Counter(), 0
    for files in commits or []:
        if len(files) > BULK_COMMIT_FILES:
            continue
        touched = [p for p in files if p in known]
        used += bool(touched)
        churn.update(touched)
    return churn, used


# ---------------------------------------------------------------- scoring

def interpolate(value, anchors):
    anchors = sorted(anchors)
    if value <= anchors[0][0]:
        return float(anchors[0][1])
    if value >= anchors[-1][0]:
        return float(anchors[-1][1])
    for (v0, s0), (v1, s1) in zip(anchors, anchors[1:]):
        if v0 <= value <= v1:
            return s0 + (s1 - s0) * (value - v0) / (v1 - v0)


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def r1(value):
    return None if value is None else round(value + 1e-9, 1)


def pillar_scores(metrics, judged):
    out = {}
    for key, _, _ in PILLARS:
        measured = mean([m['score'] for m in metrics.values() if m['pillar'] == key])
        j = judged.get(key, {}).get('score')
        whole = None if key in NEEDS_JUDGED and j is None else mean([measured, j])
        out[key] = {'measured': r1(measured), 'judged': j, 'score': r1(whole)}
    return out


def load_judged(path):
    """The agent's grades: {"legibility": {"checks": {"names": 4, "map": 3, "why": 3}, "evidence": "..."}}.
    A pillar may give "score" instead of "checks". Every grade needs its evidence."""
    with open(path, encoding='utf-8') as handle:
        raw = json.load(handle)
    out = {}
    for key, value in raw.items():
        if key not in {p[0] for p in PILLARS}:
            raise SystemExit('%s: "%s" is not a pillar; use one of %s' % (path, key, ', '.join(p[0] for p in PILLARS)))
        entry = value if isinstance(value, dict) else {'score': value}
        checks = entry.get('checks') or {}
        grades = list(checks.values()) if checks else [entry.get('score')]
        if any(not isinstance(g, (int, float)) or isinstance(g, bool) or not 1 <= g <= 5 for g in grades if g is not None):
            raise SystemExit('%s: every grade for %s must be a number from 1 to 5' % (path, key))
        grades = [g for g in grades if g is not None]
        if grades and not str(entry.get('evidence') or '').strip():
            raise SystemExit('%s: the grades for %s need evidence someone could re-check (paths, commits, counts)' % (path, key))
        out[key] = {'score': round(sum(grades) / len(grades), 2) if grades else None, 'checks': checks,
                    'evidence': entry.get('evidence', '')}
    return out


# ---------------------------------------------------------------- the whole measurement

class Sheet:
    """What one run finds: the scored metrics, the worst places and the caveats, in the order they are reported."""

    def __init__(self):
        self.metrics, self.worst, self.caveats = {}, {}, []

    def add(self, key, value, detail=''):
        if value is None:
            return
        pillar, label, unit, anchors = METRICS[key]
        self.metrics[key] = {'pillar': pillar, 'label': label, 'unit': unit, 'value': round(value, 2),
                             'score': round(interpolate(value, anchors), 2), 'detail': detail}


def is_hard(f):
    return f['cc'] > HARD_CC or f['nloc'] > HARD_LINES or (f['depth'] or 0) > HARD_DEPTH


def hotspots(funcs, churn):
    """Files ranked by how often they changed times how many of their lines sit in hard functions."""
    by_file = collections.defaultdict(list)
    for f in funcs:
        if is_hard(f):
            by_file[f['file']].append(f)
    spots = []
    for path, fs in by_file.items():
        top = max(fs, key=lambda f: (f['cc'], f['nloc']))
        hard_lines = sum(f['nloc'] for f in fs)
        depth = '' if top['depth'] is None else ', depth %d' % top['depth']
        spots.append({'file': path, 'commits': churn[path], 'hard_lines': hard_lines, 'score': (churn[path] or 0.5) * hard_lines,
                      'worst': '%s:%d cc %d, %d lines%s' % (top['name'], top['line'], top['cc'], top['nloc'], depth)})
    return sorted(spots, key=lambda s: -s['score'])


def measure_simplicity(sheet, funcs, churn):
    total = sum(f['nloc'] for f in funcs)
    if len(funcs) < MIN_FUNCTIONS or not total:
        sheet.caveats.append('Fewer than %d functions were found, so the simplicity numbers are left out. If the project uses a '
                             'language this script does not read, pass the output of `lizard --csv` with --functions.' % MIN_FUNCTIONS)
        return

    def share(key, test):
        hits = [f for f in funcs if test(f)]
        sheet.add(key, 100.0 * sum(f['nloc'] for f in hits) / total, '%d functions' % len(hits))
    share('complex_share', lambda f: f['cc'] > HARD_CC)
    share('very_complex_share', lambda f: f['cc'] > 2 * HARD_CC)
    share('long_share', lambda f: f['nloc'] > HARD_LINES)
    if all(f['depth'] is not None for f in funcs):
        share('deep_share', lambda f: f['depth'] > HARD_DEPTH)
    sheet.worst['hotspots'] = hotspots(funcs, churn)
    sheet.worst['hardest'] = [{'where': '%s:%d' % (f['file'], f['line']), 'name': f['name'], 'cc': f['cc'], 'lines': f['nloc']}
                              for f in sorted(funcs, key=lambda f: -f['cc'])[:10]]


def note_unread(sheet, unread, unsupported):
    if unsupported:
        sheet.caveats.append('Functions were not measured in %d files (%s); they count toward size and repetition only.'
                             % (sum(unsupported.values()), ', '.join('%s %d' % kv for kv in unsupported.most_common(4))))
    if unread:
        sheet.caveats.append('%d Python files could not be parsed (old syntax?) and are left out of the function numbers.' % unread)


def measure_redundancy(sheet, project, funcs, library):
    dup, _, blocks = duplication(project)
    sheet.add('duplication', dup)
    sheet.worst['clones'] = blocks
    tokens, files = read_tokens(project)
    dead, orphans, unreferenced = dead_code(project, funcs, tokens, files, library)
    if len(funcs) >= MIN_FUNCTIONS:
        sheet.add('dead_share', dead, '%d functions' % len(orphans))
    sheet.worst['orphans'] = [{'where': '%s:%d' % (f['file'], f['line']), 'name': f['name'], 'lines': f['nloc'],
                               'private': f['private']} for f in orphans]
    sheet.worst['unreferenced_files'] = unreferenced


def measure_legibility(sheet, project, loc):
    shape = layout(project, loc)
    for key in ('generic_share', 'big_file_share', 'crowded_share'):
        sheet.add(key, shape.get(key))
    sheet.worst['layout'] = {k: shape.get(k, []) for k in ('generic', 'big', 'crowded_folders')}


def measure_modularity(sheet, project, arch_scan):
    """Returns the architecture scan when one was given, so the settings can record it."""
    found, kloc = shared_state(project)
    if kloc:
        sheet.add('globals_per_kloc', len(found) / kloc, '%d places' % len(found))
    sheet.worst['shared_state'] = collections.Counter(p for p, _, _ in found).most_common()
    sheet.worst['shared_state_examples'] = ['%s:%d %s' % item for item in found[:6]]
    sheet.worst['env_readers'] = env_readers(project)
    if not arch_scan:
        return None
    with open(arch_scan, encoding='utf-8') as handle:
        arch = json.load(handle)
    board = arch.get('scoreboard', {})
    for key, name in ARCH_SCAN_KEYS.items():
        if board.get(name) is not None:
            sheet.add(key, float(board[name]))
    return arch


def measure_safety_net(sheet, project, loc, churn):
    gap, untested, weight = test_gap(project, loc, churn)
    sheet.add('net_gap', gap)
    has = checks_present(project, loc)
    sheet.add('checks', float(sum(has.values())), ', '.join(k for k, v in has.items() if v) or 'none')
    sheet.worst['untested'] = [{'file': p, 'commits': churn[p], 'lines': loc[p]} for p in sorted(untested, key=lambda p: -weight[p])]
    sheet.worst['missing_checks'] = [k for k, v in has.items() if not v]


def note_history(sheet, home, commits, used, since):
    """The history block of the result, and caveats about how far the history can be trusted."""
    if commits is None:
        sheet.caveats.append('No git history here: worst places are ranked by size alone, and the test gap counts code, not changes.')
        return None
    shallow = (git(home, 'rev-parse', '--is-shallow-repository') or '').strip() == 'true'
    if shallow:
        sheet.caveats.append('The clone is shallow, so churn is understated. Run `git fetch --unshallow` and measure again.')
    elif len(commits) < THIN_HISTORY:
        sheet.caveats.append('Fewer than %d commits in the window: the churn weighting is a hint only.' % THIN_HISTORY)
    return {'commits': len(commits), 'source_commits': used, 'window': since, 'shallow': shallow}


def note_scope(sheet, lines, library):
    if not lines:
        sheet.caveats.append('No source files found. Check the path, or the languages: this script reads %s.'
                             % ', '.join(sorted({k.strip('.') for k, v in LANG_BY_EXT.items() if v != 'other'})))
    if library:
        sheet.caveats.append('--library is on: public functions nothing mentions are treated as the project\'s API, not as dead.')
    sheet.caveats.append('Duplication is exact-match only, so renamed copies are missed. Dead code is "nothing else mentions the '
                         'name", so framework hooks and dynamic calls can still show up: read the candidates before acting.')


def analyse(root, since='12 months ago', exclude=(), library=False, lizard=None, arch_scan=None, judged=None, bar='product',
            past=None):
    """`past` = (project folder, revision) when root is an export of that revision: history and git facts come from there."""
    project = Project(root, exclude)
    home, rev = past or (root, 'HEAD')
    funcs, unread, unsupported = all_functions(project, lizard)
    loc = source_lines(project)
    commits = read_history(home, since, rev)
    churn, used = churn_of(commits, project.source)

    sheet = Sheet()
    measure_simplicity(sheet, funcs, churn)
    note_unread(sheet, unread, unsupported)
    measure_redundancy(sheet, project, funcs, library)
    measure_legibility(sheet, project, loc)
    arch = measure_modularity(sheet, project, arch_scan)
    measure_safety_net(sheet, project, loc, churn)
    hist = note_history(sheet, home, commits, used, since)
    note_scope(sheet, sum(loc.values()), library)

    settings = {'rubric': RUBRIC_VERSION, 'analyzer': 'lizard' if lizard else 'built-in', 'exclude': sorted(exclude),
                'library': bool(library), 'since': since, 'scope': (git(home, 'rev-parse', '--show-prefix') or '').strip(),
                'arch_scan': bool(arch)}
    judged = judged or {}
    return {
        'schema': 1, 'project': os.path.basename(os.path.abspath(root)), 'date': datetime.date.today().isoformat(),
        'commit': (git(home, 'rev-parse', '--short', rev) or '').strip(),
        'dirty': not past and bool((git(home, 'status', '--porcelain') or '').strip()),
        'bar': bar, 'settings': settings, 'arch_scan_date': (arch or {}).get('date'),
        'size': {'source_files': len(project.source), 'source_lines': sum(loc.values()), 'functions': len(funcs),
                 'test_files': len(project.tests)},
        'history': hist, 'metrics': sheet.metrics, 'judged': judged, 'pillars': pillar_scores(sheet.metrics, judged),
        'worst': sheet.worst, 'caveats': sheet.caveats,
    }


def export_revision(root, rev, dest):
    """Write the files of one revision into dest. Works in a partial clone, where a local clone would not."""
    proc = subprocess.Popen(['git', '-C', root, 'archive', '--format=tar', rev], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    with tarfile.open(fileobj=proc.stdout, mode='r|') as archive:
        for member in archive:
            if member.name.startswith(('/', '..')) or '/../' in member.name or member.issym() or member.islnk():
                continue
            archive.extract(member, dest)
    return proc.wait() == 0


def window_start(since, anchor):
    """'12 months ago' counted back from a commit's date instead of from today."""
    found = re.match(r'^\s*(\d+)\s+(day|week|month|year)s?\s+ago\s*$', since)
    if not found:
        return since
    days = int(found.group(1)) * {'day': 1, 'week': 7, 'month': 30, 'year': 365}[found.group(2)]
    return (datetime.date.fromisoformat(anchor) - datetime.timedelta(days=days)).isoformat()


def analyse_at(args, judged):
    """Measure an earlier commit from a throwaway export, so the project itself is never touched."""
    root = os.path.abspath(args.path)
    rev = git(root, 'rev-parse', '--verify', '--quiet', args.at + '^{commit}')
    rev = (rev or git(root, 'rev-list', '-1', '--before=' + args.at + ' 23:59:59', 'HEAD') or '').strip()
    if not rev:
        raise SystemExit('No commit found for "%s". Give a commit, a tag or a date as YYYY-MM-DD.' % args.at)
    prefix = (git(root, 'rev-parse', '--show-prefix') or '').strip()
    day = (git(root, 'log', '-1', '--format=%cs', rev) or '').strip()
    scratch = tempfile.mkdtemp(prefix='measure-')
    try:
        if not export_revision(root, rev, scratch):
            raise SystemExit('Could not export %s from git.' % rev[:8])
        result = analyse(os.path.join(scratch, prefix), window_start(args.since, day), args.exclude, args.library, args.functions,
                         None, judged, args.bar, past=(root, rev))
        result['settings']['since'] = args.since
        result['date'], result['project'], result['measured_at'] = day or result['date'], os.path.basename(os.path.abspath(
            git(root, 'rev-parse', '--show-toplevel').strip())), args.at
        return result
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def overall(result):
    """The plain mean of the pillars, or None until every pillar has a score."""
    scores = [p['score'] for p in result['pillars'].values() if p['score'] is not None]
    return (r1(mean(scores)) if len(scores) == len(PILLARS) else None), len(scores)


# ---------------------------------------------------------------- the report

def move_of(now, was):
    if now is None or was is None:
        return ''
    return 'up' if now - was >= MOVE else 'down' if was - now >= MOVE else 'flat'


def comparable(result, base):
    """Reasons the baseline's numbers cannot be laid beside these, in plain words."""
    a, b = result['settings'], base.get('settings', {})
    notes = []
    if a['rubric'] != b.get('rubric'):
        notes.append('The rubric changed (version %s, now %s): the scores are not comparable, and judged scores should be re-graded.'
                     % (b.get('rubric', '?'), a['rubric']))
    for key, what in (('analyzer', 'The function analyzer changed from %s to %s'), ('library', '--library changed from %s to %s'),
                      ('since', 'The history window changed from %s to %s'), ('scope', 'The folder measured changed from "%s" to "%s"'),
                      ('arch_scan', 'Use of an architecture scan changed from %s to %s')):
        if key in b and a[key] != b[key]:
            notes.append(what % (b[key], a[key]) + ': movement in the affected numbers is not real change.')
    if a['exclude'] != b.get('exclude', a['exclude']):
        notes.append('The exclude list changed: movement in the numbers may come from that, not from the code.')
    was, now = base.get('size', {}).get('source_lines'), result['size']['source_lines']
    if was and now and abs(now - was) / was > 0.5:
        notes.append('The code is %d%% %s than at the last run (%s to %s lines). The scores are shares of the code, so they '
                     'still compare, but the largest files and the judged samples may have changed.'
                     % (round(100 * abs(now - was) / was), 'bigger' if now > was else 'smaller', format(was, ','), format(now, ',')))
    return notes


def show(metric):
    value, unit = metric['value'], metric['unit']
    return '%d of 4' % value if unit == 'of 4' else '%g%%' % round(value, 1) if unit == '%' else '%g' % round(value, 2)


def table(header, rows):
    return ['| ' + ' | '.join(header) + ' |', '|' + '|'.join(' --- ' for _ in header) + '|'] + \
           ['| ' + ' | '.join(str(c) for c in row) + ' |' for row in rows]


def dash(value):
    return '-' if value is None else value


def section(title, guide, lines):
    if not lines:
        return []
    return ['## ' + title, ''] + ([guide, ''] if guide else []) + lines + ['']


def render_header(result):
    size, hist, st = result['size'], result['history'], result['settings']
    span = 'no git history'
    if hist:
        span = '%d commits since %s, %d of them changing source' % (hist['commits'], hist['window'], hist['source_commits'])
    dirty = ' + uncommitted changes' if result['dirty'] else ''
    facts = '%s%s · %s source files, %s lines, %s functions · %s · tests left out (%d files) · bar: %s' % (
        result['commit'] or 'no commit', dirty, format(size['source_files'], ','), format(size['source_lines'], ','),
        format(size['functions'], ','), span, size['test_files'], result['bar'])
    settings = 'Settings (use the same next time): rubric %s, %s analyzer, since %s, exclude %s, %s, %s%s.' % (
        st['rubric'], st['analyzer'], st.get('since', '?'), ', '.join(st['exclude']) or 'nothing',
        'library' if st['library'] else 'not a library', 'folder ' + st['scope'] if st.get('scope') else 'whole project',
        ', with an architecture scan' if st.get('arch_scan') else '')
    return ['# Quality measurement: %s, %s' % (result['project'], result['date']), '', facts, '', settings, '']


def scorecard_rows(result, last):
    rows = []
    for key, name, _ in PILLARS:
        p, target = result['pillars'][key], TARGETS[result['bar']][key]
        was = last.get(key, {}).get('score')
        status = '-' if p['score'] is None else ('ok' if p['score'] >= target else 'below')
        rows.append([name, dash(p['score']), dash(was), move_of(p['score'], was), target, status, dash(p['measured']),
                     dash(p['judged'])])
    return rows


def overall_line(result, base):
    avg, counted = overall(result)
    was_avg = (base or {}).get('overall')
    ok = sum(1 for k, _, _ in PILLARS
             if result['pillars'][k]['score'] is not None and result['pillars'][k]['score'] >= TARGETS[result['bar']][k])
    if avg is None:
        head = 'No overall yet: it needs a score for all five pillars (%d so far). ' % counted
    else:
        head = 'Overall %s (the plain mean of the five pillars)%s. ' % (avg, '' if was_avg is None else ', last %s' % was_avg)
    return head + 'At target on %d of %d scored.' % (ok, counted)


def grade_lines(graded, missing):
    def checks(j):
        return ' (%s)' % ', '.join('%s %s' % kv for kv in j['checks'].items()) if j.get('checks') else ''
    return ['- %s %s%s: %s' % (n, j['score'], checks(j), j.get('evidence') or missing) for n, j in graded]


def render_scorecard(result, base):
    out = ['## Scorecard', '', 'Scores run from 1 to 5. The target is the lowest score that is fine at the %s bar.' % result['bar'], '']
    out += table(['Pillar', 'Now', 'Last', 'Moved', 'Target', 'Status', 'Measured', 'Judged'],
                 scorecard_rows(result, (base or {}).get('pillars', {})))
    out += ['', overall_line(result, base)]
    pending = [n for k, n, _ in PILLARS if result['pillars'][k]['judged'] is None and k in NEEDS_JUDGED]
    if pending:
        out += ['No score yet for %s: a script measures only part of each, so read the code, grade them '
                '(references/rubric.md) and run again with --judged.' % ', '.join(pending)]
    if base:
        out += ['Compared with the run of %s (commit %s).' % (base.get('date', 'last time'), base.get('commit') or '?')]
        for note in comparable(result, base):
            out += ['', '**Not comparable.** ' + note]
    now = result['judged']
    graded = [(n, now[k]) for k, n, _ in PILLARS if now.get(k, {}).get('score') is not None]
    if graded:
        out += ['', 'Graded:'] + grade_lines(graded, 'no evidence given')
    prev = (base or {}).get('judged') or {}
    prior = [(n, prev[k]) for k, n, _ in PILLARS if prev.get(k, {}).get('score') is not None and k not in now]
    if prior:
        out += ['', 'Last run judged (start from this evidence and re-check it; grade again only what changed):']
        out += grade_lines(prior, 'no evidence recorded')
    return out + ['']


def render_measured(result, base):
    before = (base or {}).get('metrics', {})
    rows = [[m['label'], show(m), round(m['score'], 1), show(before[key]) if before.get(key) else '', m['detail'],
             m['pillar'].replace('_', ' ')] for key, m in result['metrics'].items()]
    return ['## Measured', ''] + table(['Metric', 'Value', 'Score', 'Last', 'Detail', 'Pillar'], rows) + ['']


def render_hard_code(w, top):
    return (
        section('Where it is worst', 'Ranked by how often the file changed in the window times how much of it sits in '
                'hard-to-follow functions.',
                ['- %s: %d changes, %d hard lines; worst %s' % (s['file'], s['commits'], s['hard_lines'], s['worst'])
                 for s in w.get('hotspots', [])[:top]])
        + section('Hardest functions', 'By cyclomatic complexity (paths through the function).',
                  ['- %s %s: complexity %d, %d lines' % (h['where'], h['name'], h['cc'], h['lines']) for h in w.get('hardest', [])[:5]])
        + section('Repeated blocks', 'Longest first. Read both sides: copies that must always change together are one piece of '
                  'knowledge.', ['- %d lines: %s  ~  %s' % (b['lines'], b['a'], b['b']) for b in w.get('clones', [])[:top]])
        + section('Dead-code candidates', 'Functions whose name appears nowhere else in the repository. Read ten before believing '
                  'the count: framework hooks and calls by string are the usual false alarms.',
                  ['- %s %s (%d lines)%s' % (o['where'], o['name'], o['lines'], '' if o['private'] else ', public')
                   for o in w.get('orphans', [])[:top]]
                  + ['- file nothing else mentions: %s' % p for p in w.get('unreferenced_files', [])[:5]]))


def render_shape(w, top):
    lay, env = w.get('layout', {}), w.get('env_readers', [])
    env_line = ['- %d files read environment variables directly, e.g. %s' % (len(env), ', '.join(env[:3]))] if len(env) > 3 else []
    missing = ['- not present: ' + ', '.join(w['missing_checks'])] if w.get('missing_checks') else []
    return (
        section('Layout', 'Files and folders that make finding things harder.',
                ['- generic name: %s' % p for p in lay.get('generic', [])[:4]] + ['- very long: %s' % p for p in lay.get('big', [])[:4]]
                + ['- crowded folder: %s (%d source files)' % kv for kv in lay.get('crowded_folders', [])[:3]])
        + section('Shared mutable state', 'Anything can change these, from anywhere: the usual home of action at a distance.',
                  ['- %s: %d' % kv for kv in w.get('shared_state', [])[:5]]
                  + ['- e.g. ' + e for e in w.get('shared_state_examples', [])[:3]] + env_line)
        + section('Changing often with no test that mentions the file', '',
                  ['- %s: %d changes, %d lines' % (u['file'], u['commits'], u['lines'])
                   for u in w.get('untested', [])[:top] if u['commits']] + missing))


def render_history_row(result):
    row = [dash(result['pillars'][k]['score']) for k, _, _ in PILLARS]
    header = ['Date', 'Commit', 'Rubric'] + [n for _, n, _ in PILLARS] + ['Overall', 'Lines', 'Probes']
    cells = [result['date'], result['commit'] or '-', result['settings']['rubric']] + row + [
        dash(overall(result)[0]), result['size']['source_lines'], '-']
    return ['## History row', '', 'Append to `docs/foster/measure/history.md` (fill the probes column when probes ran):', ''] + \
        table(header, [cells])


def render(result, base=None, top=8):
    out = render_header(result) + render_scorecard(result, base) + render_measured(result, base)
    out += render_hard_code(result['worst'], top) + render_shape(result['worst'], top)
    out += section('Caveats', 'Where these numbers are weak.', ['- ' + c for c in result['caveats']])
    out += render_history_row(result)
    return '\n'.join(out).rstrip() + '\n'


def print_rubric():
    out = ['# The rubric, version %d' % RUBRIC_VERSION, '', 'A metric\'s score is read off its anchors: the value at or beyond the first '
           'anchor gets that score, in between it is interpolated, beyond the last it gets the last score. A pillar\'s measured '
           'score is the mean of its metrics; with a judged score too, the pillar is the mean of the two.', '']
    for key, name, question in PILLARS:
        out += ['## %s: %s' % (name, question), '']
        out += table(['Metric', 'Unit', 'Value to score'], [[m[1], m[2], ', '.join('%s = %s' % a for a in m[3])]
                                                           for k, m in METRICS.items() if m[0] == key]) + ['']
    out += ['## Targets by quality bar', ''] + table(['Pillar'] + list(BARS), [[n] + [TARGETS[b][k] for b in BARS] for k, n, _ in PILLARS])
    out += ['', 'Limits: complexity over %d, functions over %d lines, nesting over %d, files over %d lines, folders over %d files, '
            'repeated blocks of %d lines. A change under %.1f is reported as flat.' % (
                HARD_CC, HARD_LINES, HARD_DEPTH, BIG_FILE, CROWDED_DIR, CLONE_LINES, MOVE)]
    return '\n'.join(out) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('path', nargs='?', default='.', help='Project folder, or a subfolder to measure on its own.')
    parser.add_argument('--since', default='12 months ago', help='How far back to read history (default: 12 months ago).')
    parser.add_argument('--bar', choices=BARS, default='product', help='The quality bar from docs/foster/plan.md (default: product).')
    parser.add_argument('--exclude', action='append', default=[], metavar='GLOB',
                        help='Leave out files matching this pattern (generated or data files). Repeatable; record it, it changes the numbers.')
    parser.add_argument('--library', action='store_true', help='The project is a library: public functions nothing mentions are API, not dead.')
    parser.add_argument('--functions', metavar='CSV', help='Use the output of `lizard --csv` for function size and complexity.')
    parser.add_argument('--arch-scan', metavar='JSON', help='A scan.json saved by the architecture review: adds its coupling numbers to modularity.')
    parser.add_argument('--judged', metavar='JSON', help='The grades for the judged parts: {"legibility": {"checks": {"names": 4, "map": 3, "why": 3}, "evidence": "..."}}.')
    parser.add_argument('--baseline', metavar='JSON', help="A previous run's JSON: adds last-time numbers and checks that the runs compare.")
    parser.add_argument('--json', dest='json_out', help='Also save the result here, for the next run to compare with.')
    parser.add_argument('--at', metavar='REV_OR_DATE', help='Measure the code as it was at this commit, tag or date (YYYY-MM-DD), '
                        'from a temporary export. Gives a trend on the first run. Judged grades do not apply to the past.')
    parser.add_argument('--top', type=int, default=8, help='Rows per list (default: 8).')
    parser.add_argument('--rubric', action='store_true', help='Print every threshold and target, then stop.')
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if args.rubric:
        sys.stdout.write(print_rubric())
        return 0
    if not os.path.isdir(args.path):
        parser.error('%s is not a folder' % args.path)

    def read_json(path, what):
        try:
            with open(path, encoding='utf-8') as handle:
                return json.load(handle)
        except (OSError, ValueError) as problem:
            parser.error('cannot read the %s file %s: %s' % (what, path, problem))

    base = read_json(args.baseline, 'baseline') if args.baseline else None
    if args.arch_scan:
        read_json(args.arch_scan, 'architecture scan')
    judged = load_judged(args.judged) if args.judged else {}
    if args.at:
        result = analyse_at(args, judged)
    else:
        result = analyse(args.path, args.since, args.exclude, args.library, args.functions, args.arch_scan, judged, args.bar)
    result['overall'] = overall(result)[0]
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, 'w', encoding='utf-8') as handle:
            json.dump(result, handle, indent=1, default=list)
            handle.write('\n')
    sys.stdout.write(render(result, base, args.top))
    return 0


if __name__ == '__main__':
    sys.exit(main())
