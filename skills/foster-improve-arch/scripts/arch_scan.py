#!/usr/bin/env python3
"""Measure the structure of a codebase so an architecture review starts from evidence.

Reads two things: the source tree (who imports whom) and the git history (what
actually changes, and what changes together). Prints a Markdown summary, and can
save the result as JSON so the next run can show what moved.

    python3 arch_scan.py [path] [--json scan.json] [--baseline last/scan.json]
    python3 arch_scan.py [path] --rules docs/foster/arch/rules.txt --check

Every number here is a place to go and read code, not a verdict. Import parsing
is by regular expression, so it is approximate; the output says where it is weak.

Needs Python 3.8 or later and nothing else: standard library only, no network.
Uses git for the history sections when the folder is in a repository, and still
reports on structure when it is not. Reads the project and writes only the
--json file you name.
"""
import argparse
import collections
import datetime
import json
import os
import re
import subprocess
import sys
from itertools import combinations

if sys.version_info < (3, 8):
    sys.exit('arch_scan.py needs Python 3.8 or later; this is Python %d.%d. '
             'Without a newer Python, gather the same evidence by hand as SKILL.md describes.' % sys.version_info[:2])

LANG_BY_EXT = {
    '.py': 'python',
    '.js': 'js', '.jsx': 'js', '.mjs': 'js', '.cjs': 'js', '.ts': 'js', '.tsx': 'js', '.mts': 'js', '.cts': 'js',
    '.vue': 'js', '.svelte': 'js', '.astro': 'js',
    '.go': 'go', '.rs': 'rust', '.swift': 'swift',
    '.java': 'jvm', '.kt': 'jvm', '.kts': 'jvm', '.scala': 'jvm',
    '.c': 'c', '.h': 'c', '.cc': 'c', '.cpp': 'c', '.cxx': 'c', '.hpp': 'c', '.hh': 'c', '.m': 'c', '.mm': 'c',
    '.rb': 'ruby', '.cs': 'csharp', '.php': 'php', '.dart': 'dart',
    '.css': 'css', '.scss': 'css', '.sass': 'css', '.less': 'css',
    # Counted for size and history, but their imports are not parsed.
    '.ex': 'other', '.exs': 'other', '.lua': 'other', '.sh': 'other', '.zig': 'other', '.hs': 'other',
    '.clj': 'other', '.ml': 'other', '.r': 'other', '.jl': 'other', '.erl': 'other', '.fs': 'other',
    '.pl': 'other', '.vb': 'other', '.groovy': 'other', '.nim': 'other', '.cr': 'other',
}
JS_EXTS = ('.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.mts', '.cts', '.vue', '.svelte', '.astro')
VENDORED = {'node_modules', 'vendor', 'third_party', 'Pods', 'Carthage', 'bower_components', 'site-packages', '.venv', 'venv'}
BUILD_DIRS = {'.git', 'dist', 'build', 'out', 'target', '.next', '.nuxt', '.svelte-kit', '.turbo', '__pycache__',
              'DerivedData', '.build', 'coverage', '.gradle', '.idea', '.terraform', '.tox', '.mypy_cache', 'obj'}
# Not code, but they hold decisions the code shares, so they count when looking at what changes together.
CONFIG = re.compile(r'\.(json|jsonc|toml|ya?ml|sql|graphql|proto)$|(^|/)(Dockerfile|Makefile|justfile)$')
LOCKS = re.compile(r'(^|/)(package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml)$|\.lock$|\.tsbuildinfo$')
GENERATED = re.compile(r'\.min\.js$|\.generated\.|\.gen\.|_pb2(_grpc)?\.py$|\.pb\.go$|\.d\.ts$|(^|/)generated/'
                       r'|\.(g|freezed)\.dart$|\.(g|designer)\.cs$', re.I)
TESTS = re.compile(
    r'(^|/)(tests?|Tests?|__tests__|specs?|e2e|cypress|playwright|fixtures|testdata|__mocks__|mocks|UITests)/'
    r'|(^|/)(test_[^/]+\.py|conftest\.py)$'
    r'|[._-](test|spec|tests|stories)\.[^/.]+$'
    r'|_test\.(go|py|rs|rb|exs|c|cc|cpp|dart)$'
    r'|[a-z0-9]Tests?\.(swift|java|kt|cs|php)$')
ENTRY_NAMES = {'index', '__init__', 'mod', 'lib', 'main'}  # files whose job is to be a front door
FIX_SUBJECT = re.compile(r'\b(fix(es|ed)?|bug|hotfix|regression|revert)\b', re.I)

# Thresholds. Each is a judgment about when a signal deserves a reader's attention, so each says why.
MAX_FILE_BYTES = 1_000_000  # a larger file is data or a bundle, not code someone reads
BULK_COMMIT_FILES = 30      # a commit touching more files than this is a move, a reformat or an import, not one change
MIN_TOGETHER = 3            # two files changing together twice can be chance; three times starts to be a pattern
MIN_DEGREE = 0.3            # ...and only if they share at least 30% of the commits that touched either one
MIN_HOTSPOT_COMMITS = 2     # one commit is a file being created, not a file being worked on
WIDE_EXPORTS = 12           # about a dozen names is where an interface stops fitting in a reader's head
THIN_LINES = 30             # a file this short that leans on one other file may only be passing calls along
UNIT_FILES = 4              # 'share of files imported from outside' means little for fewer files than this
SPLIT_SHARE = 0.3           # a folder holding more than 30% of the code is too coarse to be one component
MAX_COMPONENTS = 24         # more rows than this and nobody reads the component table
MAX_SPLIT_DEPTH = 4         # folders nested deeper than this are implementation detail, not architecture
STABILITY_GAP = 0.1         # smaller differences in instability are noise
THIN_HISTORY = 20           # with fewer commits than this, the history sections are hints only
NODE_BUILTINS = set('assert async_hooks buffer child_process cluster crypto dns events fs http http2 https module net os '
                    'path perf_hooks process querystring readline stream string_decoder timers tls url util vm '
                    'worker_threads zlib'.split())
ASSET = re.compile(r'\.(svg|png|jpe?g|gif|webp|avif|ico|json|md|mdx|txt|woff2?|ya?ml|html|wasm)(\?.*)?$')
# Python's own modules. Listed here because sys.stdlib_module_names only exists from Python 3.10.
STDLIB = set(getattr(sys, 'stdlib_module_names', ())) | {'__future__'} | set((
    'abc aifc antigravity argparse array ast asynchat asyncio asyncore atexit audioop base64 bdb binascii bisect '
    'builtins bz2 cProfile calendar cgi cgitb chunk cmath cmd code codecs codeop collections colorsys compileall '
    'concurrent configparser contextlib contextvars copy copyreg crypt csv ctypes curses dataclasses datetime '
    'dbm decimal difflib dis distutils doctest email encodings ensurepip enum errno faulthandler fcntl filecmp '
    'fileinput fnmatch fractions ftplib functools gc genericpath getopt getpass gettext glob graphlib grp gzip '
    'hashlib heapq hmac html http idlelib imaplib imghdr imp importlib inspect io ipaddress itertools json '
    'keyword lib2to3 linecache locale logging lzma mailbox mailcap marshal math mimetypes mmap modulefinder '
    'msilib msvcrt multiprocessing netrc nis nntplib nt ntpath nturl2path numbers opcode operator optparse os '
    'ossaudiodev pathlib pdb pickle pickletools pipes pkgutil platform plistlib poplib posix posixpath pprint '
    'profile pstats pty pwd py_compile pyclbr pydoc pydoc_data pyexpat queue quopri random re readline reprlib '
    'resource rlcompleter runpy sched secrets select selectors shelve shlex shutil signal site smtpd smtplib '
    'sndhdr socket socketserver spwd sqlite3 sre_compile sre_constants sre_parse ssl stat statistics string '
    'stringprep struct subprocess sunau symtable sys sysconfig syslog tabnanny tarfile telnetlib tempfile '
    'termios textwrap this threading time timeit tkinter token tokenize tomllib trace traceback tracemalloc tty '
    'turtle turtledemo types typing unicodedata unittest urllib uu uuid venv warnings wave weakref webbrowser '
    'winreg winsound wsgiref xdrlib xml xmlrpc zipapp zipfile zipimport zlib zoneinfo').split())


# ---------------------------------------------------------------- the tree

def git(root, *args):
    """Run git in root and return its output, or None when git or the repository is not there."""
    try:
        done = subprocess.run(['git', '-C', root, '-c', 'core.quotePath=false', *args],
                              capture_output=True, encoding='utf-8', errors='replace')
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def list_files(root):
    """Paths under root, relative to it: what git tracks, or a walk when root is not in a repository."""
    listed = git(root, 'ls-files', '-z')
    if listed is not None:
        paths = [p for p in listed.split('\0') if p]
    else:
        paths = []
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in BUILD_DIRS and d not in VENDORED]
            rel = os.path.relpath(folder, root)
            paths += [name if rel == '.' else f'{rel}/{name}'.replace(os.sep, '/') for name in names]
    # Vendored code is someone else's, and dot-folders hold tooling rather than the system.
    return sorted(p for p in paths if not any(d in VENDORED or d.startswith('.') for d in p.split('/')[:-1]))


class Tree:
    """The files of one project, with the lookups the import resolvers need."""

    def __init__(self, root):
        self.root = root
        self.all = set(list_files(root))
        self.dirs = {''}
        for path in self.all:
            parts = path.split('/')
            for i in range(1, len(parts)):
                self.dirs.add('/'.join(parts[:i]))
        self.lang = {}
        for path in self.all:
            lang = LANG_BY_EXT.get(os.path.splitext(path)[1].lower())
            if lang and not GENERATED.search(path):
                self.lang[path] = lang
        self.tests = {p for p in self.lang if TESTS.search(p)}
        self.config = {p for p in self.all if CONFIG.search(p) and not LOCKS.search(p) and not GENERATED.search(p)
                       and not TESTS.search(p)}
        self._text = {}
        self.by_name = collections.defaultdict(list)
        for path in self.all:
            self.by_name[path.rsplit('/', 1)[-1]].append(path)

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

    def closest(self, candidates, importer):
        """Of several files that could satisfy an import, the one nearest the importer."""
        def shared(path):
            n = 0
            for a, b in zip(path.split('/'), importer.split('/')):
                if a != b:
                    break
                n += 1
            return n
        return max(sorted(candidates), key=shared) if candidates else None


def join(base, rel):
    """Normalise base/rel to a project-relative path; None when it climbs out of the project."""
    path = os.path.normpath(os.path.join(base, rel)).replace(os.sep, '/')
    if path == '.':
        return ''
    return None if path.startswith('..') else path


def parent(path):
    return path.rsplit('/', 1)[0] if '/' in path else ''


def loads_jsonc(text):
    """Parse JSON that may carry comments and trailing commas, as tsconfig files do."""
    text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or '', text, flags=re.S)
    text = re.sub(r',(\s*[}\]])', r'\1', text)
    try:
        return json.loads(text)
    except ValueError:
        return {}


# ---------------------------------------------------------------- imports
# Each resolver takes a tree and returns {importer: set(targets)}. A target is a
# source file, or a directory when the language imports whole packages.

def python_imports(tree, notes):
    files = [p for p, lang in tree.lang.items() if lang == 'python']
    tops = collections.defaultdict(set)  # a name -> the folders in which that module or package sits
    for path in files:
        parts = path[:-3].split('/')
        for i, name in enumerate(parts):
            tops[name].add('/'.join(parts[:i]))

    def module(base, parts):
        for n in range(len(parts), 0, -1):
            stem = '/'.join(([base] if base else []) + parts[:n])
            for candidate in (stem + '.py', stem + '/__init__.py'):
                if candidate in tree.lang:
                    return candidate
        return None

    edges = {}
    for path in files:
        text, here, found = tree.text(path), parent(path), set()
        wanted = []  # (leading dots, dotted module, imported names)
        for m in re.finditer(r'^[ \t]*from[ \t]+(\.*)([\w.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\n]*)', text, re.M):
            names = [n.split(' as ')[0].strip() for n in m.group(3).strip('()').replace('\n', ' ').split(',')]
            wanted.append((len(m.group(1)), m.group(2), [n for n in names if re.fullmatch(r'\w+', n)]))
        for m in re.finditer(r'^[ \t]*import[ \t]+([^\n]+)', text, re.M):
            for part in m.group(1).split('#')[0].split(','):
                name = part.split(' as ')[0].strip()
                if re.fullmatch(r'[\w.]+', name):
                    wanted.append((0, name, []))
        for dots, dotted, names in wanted:
            parts = [p for p in dotted.split('.') if p]
            if dots:
                base = here
                for _ in range(dots - 1):
                    base = parent(base)
                bases = [base]
            elif parts:
                near = lambda b: -len(os.path.commonprefix([b + '/', here + '/']))
                bases = sorted(tops.get(parts[0], ()), key=lambda b: (near(b), b))
            else:
                continue
            resolved = False
            for base in bases:
                # 'from pkg import name' means the submodule when there is one, else the package itself.
                hits = {module(base, parts + [name]) for name in names} if names else {module(base, parts)}
                hits.discard(None)
                if hits:
                    found |= hits
                    resolved = True
                    break
            if not resolved and not dots and parts[0] not in STDLIB:
                notes['external'][parts[0]].add(path)
        found.discard(path)
        edges[path] = found
    return edges


def js_imports(tree, notes):
    files = [p for p, lang in tree.lang.items() if lang == 'js']
    aliases = collections.defaultdict(list)  # config folder -> [(prefix, wildcard?, target folder)]
    for cfg in sorted(tree.all):
        name = cfg.rsplit('/', 1)[-1]
        if re.fullmatch(r'(ts|js)config(\.[\w-]+)?\.json', name):
            options = (loads_jsonc(tree.text(cfg)) or {}).get('compilerOptions') or {}
            base = join(parent(cfg), options.get('baseUrl') or '.') or ''
            for pattern, targets in (options.get('paths') or {}).items():
                for target in targets if isinstance(targets, list) else []:
                    resolved = join(base, target.rstrip('*'))
                    if resolved is not None:
                        aliases[parent(cfg)].append((pattern.rstrip('*'), pattern.endswith('*'), resolved))
    packages = {}  # workspace package name -> its folder
    for manifest in tree.by_name.get('package.json', []):
        name = (loads_jsonc(tree.text(manifest)) or {}).get('name')
        if isinstance(name, str) and parent(manifest):
            packages[name] = parent(manifest)

    def as_file(stem):
        """A path as written in an import -> the source file, else the folder, else None."""
        if stem is None:
            return None
        if stem in tree.lang:
            return stem
        bare = re.sub(r'\.(js|jsx|mjs|cjs)$', '', stem)  # TypeScript is often imported as './x.js'
        for candidate in [bare + e for e in JS_EXTS] + [f'{stem}/index{e}' for e in JS_EXTS] + \
                         [f'{stem}/src/index{e}' for e in JS_EXTS]:
            if candidate in tree.lang:
                return candidate
        return stem if stem in tree.dirs and stem else None

    def resolve(spec, importer):
        here = parent(importer)
        if spec.startswith('.'):
            target = as_file(join(here, spec))
            if target is None and not ASSET.search(spec):
                notes['unresolved'] += 1
            return target
        folder = here
        while True:  # tsconfig path aliases, nearest config first
            for prefix, wildcard, target in aliases.get(folder, ()):
                if (wildcard and spec.startswith(prefix)) or spec == prefix:
                    hit = as_file(join(target, spec[len(prefix):]) if wildcard else target.rstrip('/'))
                    if hit:
                        return hit
            if not folder:
                break
            folder = parent(folder)
        for name, where in packages.items():
            if spec == name or spec.startswith(name + '/'):
                return as_file(join(where, spec[len(name):].lstrip('/')) or where)
        if spec[:2] in ('@/', '~/'):  # the usual alias for the source folder, when no config says so
            folder = here
            while True:
                for base in ((folder + '/src') if folder else 'src', folder):
                    hit = as_file(join(base, spec[2:]))
                    if hit and hit in tree.lang:
                        return hit
                if not folder:
                    break
                folder = parent(folder)
        name = '/'.join(spec.split('/')[:2 if spec.startswith('@') else 1])
        name = name[5:] if name.startswith('node:') else name
        if re.match(r'@?[\w.-]', name) and not name.startswith('@/') and name not in NODE_BUILTINS and not ASSET.search(spec):
            notes['external'][name].add(importer)
        return None

    edges = {}
    pattern = re.compile(r'''\bfrom\s*['"]([^'"\n]+)['"]|\b(?:import|require)\s*\(?\s*['"]([^'"\n]+)['"]''')
    types_only = re.compile(r'''\b(?:import|export)\s+type\s+[^;'"]*?\bfrom\s*['"]([^'"\n]+)['"]''')
    for path in files:
        text = tree.text(path)
        seen = collections.Counter(a or b for a, b in pattern.findall(text))
        typed = collections.Counter(types_only.findall(text))
        found, at_runtime = set(), set()
        for spec, times in seen.items():
            target = resolve(spec, path)
            if target and target != path:
                found.add(target)
                if typed[spec] < times:
                    at_runtime.add(target)
        # 'import type' compiles away: still a dependency on the other file's shape, but never a real cycle.
        notes['type_only'] |= {(path, target) for target in found - at_runtime}
        edges[path] = found
    return edges


def go_imports(tree, notes):
    modules = []  # (module path, folder)
    for mod in tree.by_name.get('go.mod', []):
        m = re.search(r'^module\s+(\S+)', tree.text(mod), re.M)
        if m:
            modules.append((m.group(1), parent(mod)))
    modules.sort(key=lambda pair: -len(pair[0]))
    edges = {}
    for path, lang in tree.lang.items():
        if lang != 'go':
            continue
        text, found = tree.text(path), set()
        specs = re.findall(r'^import\s+(?:[\w.]+\s+)?"([^"]+)"', text, re.M)
        for block in re.findall(r'^import\s*\(([^)]*)\)', text, re.M | re.S):
            specs += re.findall(r'"([^"]+)"', block)
        for spec in specs:
            for name, folder in modules:
                if spec == name or spec.startswith(name + '/'):
                    target = join(folder, spec[len(name):].lstrip('/'))
                    if target and target in tree.dirs and target != parent(path):
                        found.add(target)
                    break
            else:
                if '.' in spec.split('/')[0]:
                    notes['external']['/'.join(spec.split('/')[:3])].add(path)
        edges[path] = found
    return edges


def rust_imports(tree):
    crates = {}  # identifier -> crate folder
    for manifest in tree.by_name.get('Cargo.toml', []):
        m = re.search(r'\[package\][^\[]*?^name\s*=\s*"([^"]+)"', tree.text(manifest), re.M | re.S)
        if m:
            crates[m.group(1).replace('-', '_')] = parent(manifest)

    def crate_of(path):
        folder = parent(path)
        while True:
            if (folder + '/Cargo.toml' if folder else 'Cargo.toml') in tree.all:
                return folder
            if not folder:
                return ''
            folder = parent(folder)

    def module(base, segments):
        for n in range(len(segments), 0, -1):
            stem = '/'.join(([base] if base else []) + segments[:n])
            for candidate in (stem + '.rs', stem + '/mod.rs'):
                if candidate in tree.lang:
                    return candidate
        return None

    def src(folder):
        inner = folder + '/src' if folder else 'src'
        return inner if inner in tree.dirs else folder

    edges = {}
    for path, lang in tree.lang.items():
        if lang != 'rust':
            continue
        text, found = tree.text(path), set()
        home, stem = crate_of(path), path.rsplit('/', 1)[-1][:-3]
        is_root = stem in ('mod', 'lib', 'main')
        for head, rest in re.findall(r'\b(crate|self|super(?:::super)*|[a-z_]\w*)::((?:\w+::)*\w+)', text):
            segments = rest.split('::')
            if head == 'crate':
                found.add(module(src(home), segments))
            elif head == 'self':
                found.add(module(parent(path) if is_root else path[:-3], segments))
            elif head.startswith('super'):
                base = parent(parent(path)) if is_root else parent(path)
                for _ in range(head.count('super') - 1):
                    base = parent(base)
                found.add(module(base, segments))
            elif head in crates and crates[head] != home:
                found.add(module(src(crates[head]), segments) or crates[head] or None)
        found -= {None, path}
        edges[path] = found
    return edges


# Languages whose files see each other without naming a file. For these, edges are inferred from the type
# names each file declares: language -> (what a declaration looks like, what starts a comment, its name).
INFERRED = {
    'swift': (re.compile(r'^(?:(?:public|open|internal|final|indirect|nonisolated|@\w+(?:\([^)]*\))?)\s+)*'
                         r'(?:class|struct|enum|protocol|actor|typealias)\s+([A-Z]\w{2,})', re.M), '//', 'Swift'),
    'csharp': (re.compile(r'^\s*(?:(?:public|internal|private|protected|static|sealed|abstract|partial|readonly|unsafe|file)\s+)*'
                          r'(?:class|struct|interface|enum|record(?:\s+(?:class|struct))?)\s+([A-Z]\w{2,})', re.M), '//', 'C#'),
    'ruby': (re.compile(r'^\s*(?:class|module)\s+(?:[A-Z]\w*::)*([A-Z]\w{2,})', re.M), '#', 'Ruby'),
}


def inferred_imports(tree, notes):
    """A file depends on the one file that declares a type name it mentions. Names declared in several
    files (a reopened module, a partial class) point nowhere in particular, so they are left out."""
    edges = {}
    for lang, (declaration, comment, label) in INFERRED.items():
        files = [p for p, found in tree.lang.items() if found == lang]
        texts = {p: re.sub(re.escape(comment) + r'[^\n]*', '', tree.text(p)) for p in files}
        declared = collections.defaultdict(set)
        for path in files:
            if path not in tree.tests:
                for name in declaration.findall(texts[path]):
                    declared[name].add(path)
        home = {name: next(iter(paths)) for name, paths in declared.items() if len(paths) == 1}
        own = {n.split('.')[0] for p in files for n in re.findall(r'\bnamespace\s+([\w.]+)', texts[p])}
        for path in files:
            edges[path] = {home[name] for name in set(re.findall(r'\b[A-Z]\w{2,}\b', texts[path])) & home.keys()} - {path}
            outside = []
            if lang == 'swift':
                outside = [n for n in re.findall(r'^\s*(?:@\w+\s+)?import\s+(?:(?:struct|class|enum|protocol|func|var|let|'
                                                 r'typealias)\s+)?(\w+)', texts[path], re.M) if n not in ('Foundation', 'Swift')]
            elif lang == 'csharp':  # 'using Vendor.Product.Part;' names a namespace: report the vendor, or Microsoft's product
                for dotted in re.findall(r'^\s*(?:global\s+)?using\s+(?:static\s+)?([\w.]+)\s*;', texts[path], re.M):
                    parts = dotted.split('.')
                    if parts[0] != 'System' and parts[0] not in own:
                        outside.append('.'.join(parts[:2]) if parts[0] == 'Microsoft' else parts[0])
            for name in outside:
                notes['external'][name].add(path)
        if files:
            notes['inferred'].append(f'{label} edges are inferred from type names (files there do not import each '
                                     'other by path), so treat them as approximate.')
    return edges


def jvm_imports(tree):
    stems = collections.defaultdict(list)
    for path, lang in tree.lang.items():
        if lang == 'jvm':
            stems[os.path.splitext(path.rsplit('/', 1)[-1])[0]].append(path)
    edges = {}
    for path, lang in tree.lang.items():
        if lang != 'jvm':
            continue
        found = set()
        for dotted in re.findall(r'^\s*import\s+(?:static\s+)?([\w.]+)', tree.text(path), re.M):
            parts = dotted.split('.')
            for n in range(len(parts), 1, -1):  # 'a.b.C.member' may name a class two steps up
                suffix = '/'.join(parts[:n])
                hits = [p for p in stems.get(parts[n - 1], ()) if os.path.splitext(p)[0].endswith(suffix)]
                if hits:
                    found.add(tree.closest(hits, path))
                    break
        found.discard(path)
        edges[path] = found
    return edges


def include_imports(tree):
    edges = {}
    for path, lang in tree.lang.items():
        if lang not in ('c', 'ruby', 'css'):
            continue
        text, here, found = tree.text(path), parent(path), set()
        if lang == 'ruby':
            specs = [s + '.rb' for s in re.findall(r'''require_relative\s+['"]([^'"]+)['"]''', text)]
        elif lang == 'css':
            specs = []
            for spec in re.findall(r'''@(?:import|use|forward)\s+(?:url\(\s*)?['"]([^'"]+)['"]''', text):
                folder, _, name = spec.rpartition('/')
                specs += [spec] + [f"{folder + '/' if folder else ''}{under}{name}{ext}"
                                   for under in ('', '_') for ext in ('.css', '.scss', '.sass', '.less')]
        else:
            specs = re.findall(r'^\s*#\s*(?:include|import)\s+"([^"]+)"', text, re.M)
        for spec in specs:
            direct = join(here, spec)
            if direct in tree.lang:
                found.add(direct)
            elif lang != 'css':
                hits = [p for p in tree.by_name.get(spec.rsplit('/', 1)[-1], ()) if p.endswith(spec) and p in tree.lang]
                found.add(tree.closest(hits, path))
        found -= {None, path}
        edges[path] = found
    return edges


def php_imports(tree, notes):
    """'use App\\Models\\User;' names a class; under PSR-4 its file path ends with the namespace's tail."""
    files = [p for p, lang in tree.lang.items() if lang == 'php']
    stems, own = collections.defaultdict(list), set()  # own: the first word of every namespace the project declares
    for path in files:
        stems[path.rsplit('/', 1)[-1][:-4]].append(path)
        own |= {ns.split('\\')[0] for ns in re.findall(r'^\s*namespace\s+([\w\\]+)', tree.text(path), re.M)}
    edges = {}
    for path in files:
        text, here, found = tree.text(path), parent(path), set()
        for body in re.findall(r'^\s*use\s+([^;(]+);', text, re.M):
            if re.match(r'(function|const)\s', body):
                continue
            head, brace, group = body.partition('{')
            for item in (group.rstrip('} \n').split(',') if brace else body.split(',')):
                parts = [x.strip() for x in (head + item).split(' as ')[0].split('\\') if x.strip()]
                if not parts or not all(re.fullmatch(r'\w+', x) for x in parts):
                    continue
                if parts[0] not in own:
                    if len(parts) > 1:
                        notes['external'][parts[0]].add(path)
                    continue
                for n in range(len(parts), 0, -1):  # the longest tail of the namespace that is also the tail of a path
                    tail = '/'.join(parts[-n:])
                    hits = [p for p in stems.get(parts[-1], ()) if p[:-4] == tail or p[:-4].endswith('/' + tail)]
                    if hits and (n > 1 or len(hits) == 1):
                        found.add(tree.closest(hits, path))
                        break
        for spec in re.findall(r"""\b(?:require|include)(?:_once)?\s*\(?\s*(?:__DIR__\s*\.\s*)?['"]/?([^'"]+\.php)['"]""", text):
            direct = join(here, spec)
            hits = [direct] if direct in tree.lang else [p for p in tree.by_name.get(spec.rsplit('/', 1)[-1], ())
                                                         if p.endswith(spec) and p in tree.lang]
            found.add(tree.closest(hits, path))
        found -= {None, path}
        edges[path] = found
    return edges


def dart_imports(tree, notes):
    packages = {}  # package name -> its lib folder
    for manifest in tree.by_name.get('pubspec.yaml', []):
        m = re.search(r'^name:\s*(\w+)', tree.text(manifest), re.M)
        if m:
            packages[m.group(1)] = join(parent(manifest), 'lib')
    edges = {}
    for path, lang in tree.lang.items():
        if lang != 'dart':
            continue
        found = set()
        for spec in re.findall(r"""^\s*(?:import|export|part)\s+['"]([^'"]+)['"]""", tree.text(path), re.M):
            if spec.startswith('package:'):
                name, _, rest = spec[len('package:'):].partition('/')
                if name in packages:
                    found.add(join(packages[name], rest))
                else:
                    notes['external'][name].add(path)
            elif not spec.startswith('dart:'):
                found.add(join(parent(path), spec))
        edges[path] = {target for target in found if target in tree.lang and target != path}
    return edges


def count_exports(lang, text):
    """How many names a file offers to the rest of the code: the width of its interface."""
    if lang == 'js':
        n = len(re.findall(r'^export\s+(?:declare\s+)?(?:default\s+)?(?:abstract\s+)?(?:async\s+)?'
                           r'(?:function\*?|class|const|let|var|type|interface|enum|namespace)\b', text, re.M))
        n += len(re.findall(r'^export\s+default\b(?!\s+(?:abstract\s+)?(?:async\s+)?(?:function|class)\b)', text, re.M))
        n += sum(len([x for x in body.split(',') if x.strip()])
                 for body in re.findall(r'^export\s+(?:type\s+)?\{([^}]*)\}', text, re.M))
        return n + len(re.findall(r'^export\s+\*', text, re.M))
    if lang == 'python':
        listed = re.search(r'^__all__\s*=\s*[\[(]([^\])]*)[\])]', text, re.M)
        if listed:
            return len(re.findall(r'''['"]\w+['"]''', listed.group(1)))
        return len(re.findall(r'^(?:async\s+)?(?:def|class)\s+(?!_)\w+', text, re.M))
    if lang == 'rust':
        return len(re.findall(r'^\s*pub\s+(?:(?:async|unsafe|const|extern\s+"C")\s+)*'
                              r'(?:fn|struct|enum|trait|type|const|static|mod|union)\b', text, re.M))
    if lang == 'go':
        return len(re.findall(r'^(?:func\s+(?:\([^)]*\)\s*)?|type\s+|var\s+|const\s+)[A-Z]\w*', text, re.M))
    if lang == 'csharp':
        return len(re.findall(r'^\s*public\s', text, re.M))
    if lang == 'php':
        return len(re.findall(r'^\s*(?:(?:abstract|final|static)\s+)*public\s+(?:static\s+)?function\s+\w+|^function\s+\w+',
                              text, re.M))
    if lang == 'dart':
        return len(re.findall(r'^(?:(?:abstract|final|sealed|base|interface)\s+)*(?:class|mixin|enum|extension|typedef)\s+(?!_)\w+'
                              r'|^[\w<>?, ]+\s+(?!_)\w+\(', text, re.M))
    return None


# ---------------------------------------------------------------- history

def read_history(root, since):
    """Commits in the window, newest first: [{'subject', 'files': {path: lines changed}}]. None without git.

    A file's history is filed under the path it has today, so moving a file does not erase its past.
    """
    out = git(root, 'log', f'--since={since}', '--no-merges', '-M', '--relative', '--numstat', '--format=%x01%s')
    if out is None:
        return None
    commits, today = [], {}  # today: a path a file used to have -> the path it has now
    for block in out.split('\x01')[1:]:
        subject, _, body = block.partition('\n')
        files = {}
        for line in body.splitlines():
            parts = line.split('\t')
            if len(parts) != 3:
                continue
            old = new = parts[2]
            braces = re.fullmatch(r'(.*)\{(.*) => (.*)\}(.*)', new)  # git writes a move as 'a/{old => new}/b'
            if braces:
                before, was, now, after = braces.groups()
                old, new = (before + was + after).replace('//', '/'), (before + now + after).replace('//', '/')
            elif ' => ' in new:
                old, new = new.split(' => ', 1)
            current = today.get(new, new)
            if old != new:
                today[old] = current
            files[current] = files.get(current, 0) + sum(int(x) for x in parts[:2] if x.isdigit())
        commits.append({'subject': subject, 'files': files})
    return commits


# ---------------------------------------------------------------- the scan

def component_of(path, depth):
    """The folder a file belongs to when the tree is cut `depth` levels down."""
    folders = path.split('/')[:-1]
    return '/'.join(folders[:depth]) + '/' if folders else './'


def split_into_components(loc_by_file, limit=MAX_COMPONENTS, too_big=SPLIT_SHARE):
    """Choose the folders to treat as components. Returns a function from a path to its component.

    Starts with the top-level folders and keeps splitting whichever one holds too much of the code,
    so a monorepo's apps/ becomes one component per app while a small lib/ stays whole.
    """
    total = sum(loc_by_file.values()) or 1
    cuts = {path.split('/')[0] + '/' for path in loc_by_file if '/' in path}

    def owner(path):
        folder = parent(path)
        while folder:
            if folder + '/' in cuts:
                return folder + '/'
            folder = parent(folder)
        return './'

    while True:
        size, inside = collections.Counter(), collections.defaultdict(set)
        for path, loc in loc_by_file.items():
            name = owner(path)
            size[name] += loc
            rest = path[len(name):] if name != './' else ''
            if '/' in rest:
                inside[name].add(name + rest.split('/')[0] + '/')
        for name, loc in size.most_common():
            if (loc / total > too_big and inside[name] and name.count('/') < MAX_SPLIT_DEPTH
                    and len(cuts) + len(inside[name]) <= limit):
                cuts |= inside[name]
                break
        else:
            return owner


def strongly_connected(graph):
    """Groups of more than one node that can all reach each other (Tarjan, without recursion)."""
    index, low, on_stack, stack, groups, counter = {}, {}, set(), [], [], [0]
    for start in sorted(graph):
        if start in index:
            continue
        work = [(start, iter(sorted(graph.get(start, ()))))]
        index[start] = low[start] = counter[0]
        counter[0] += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            node, successors = work[-1]
            for nxt in successors:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, iter(sorted(graph.get(nxt, ())))))
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    group = []
                    while True:
                        member = stack.pop()
                        on_stack.discard(member)
                        group.append(member)
                        if member == node:
                            break
                    if len(group) > 1:
                        groups.append(sorted(group))
    return sorted(groups, key=lambda g: (-len(g), g))


def scan(root, since='12 months ago', depth=None, max_commit_files=BULK_COMMIT_FILES, min_shared=MIN_TOGETHER):
    """Measure the project at root. Returns (result for JSON, file-level import edges)."""
    tree = Tree(root)
    notes = {'unresolved': 0, 'inferred': [], 'external': collections.defaultdict(set), 'type_only': set()}
    source = sorted(p for p in tree.lang if p not in tree.tests)
    loc = {p: sum(1 for line in tree.text(p).splitlines() if line.strip()) for p in tree.lang}

    edges = {}
    for resolver in (python_imports(tree, notes), js_imports(tree, notes), go_imports(tree, notes), rust_imports(tree),
                     inferred_imports(tree, notes), jvm_imports(tree), include_imports(tree), php_imports(tree, notes),
                     dart_imports(tree, notes)):
        for importer, targets in resolver.items():
            edges.setdefault(importer, set()).update(targets)
    # Structure is about production code: tests may reach anywhere, and nothing should depend on them.
    edges = {a: {b for b in targets if b not in tree.tests} for a, targets in edges.items() if a not in tree.tests}

    place = (lambda path: component_of(path, depth)) if depth else split_into_components({p: loc[p] for p in source})
    comp = lambda path: place(path + '/_' if path in tree.dirs else path)  # a folder target counts as a file in it
    importers = collections.defaultdict(set)
    for a, targets in edges.items():
        for b in targets:
            importers[b].add(a)

    # Components, and the edges between them.
    members = collections.defaultdict(list)
    for path in source:
        members[comp(path)].append(path)
    comp_edges = collections.defaultdict(list)  # (from, to) -> [(file, target)]
    for a, targets in edges.items():
        for b in targets:
            if comp(a) != comp(b):
                comp_edges[(comp(a), comp(b))].append((a, b))
    fan_in, fan_out, package_level = collections.defaultdict(set), collections.defaultdict(set), set()
    for (ca, cb), pairs in comp_edges.items():
        for a, b in pairs:
            fan_in[cb].add(a)
            fan_out[ca].add(b)
            if b in tree.dirs:
                package_level.add(cb)

    # History: how often each file changes, how far a change spreads, and what changes together.
    commits = read_history(root, since)
    churn, lines_changed, fixes = collections.Counter(), collections.Counter(), collections.Counter()
    comp_churn, together, counted = collections.Counter(), collections.Counter(), collections.Counter()
    spread, oversized, considered = collections.Counter(), 0, 0
    for commit in commits or []:
        touched = [p for p in commit['files'] if p in tree.lang and p not in tree.tests]
        settings = [p for p in commit['files'] if p in tree.config]
        if len(touched) > max_commit_files or len(settings) > max_commit_files:
            oversized += 1  # a bulk move, a reformat or an import: says nothing about coupling
            continue
        for path in settings:
            counted[path] += 1
        if not touched:
            continue
        considered += 1
        is_fix = bool(FIX_SUBJECT.search(commit['subject']))
        for path in touched:
            churn[path] += 1
            counted[path] += 1
            lines_changed[path] += commit['files'][path]
            fixes[path] += is_fix
        areas = {comp(p) for p in touched}
        for area in areas:
            comp_churn[area] += 1
        spread[min(len(areas), 3)] += 1
        for a, b in combinations(sorted(touched + settings), 2):
            if a in tree.lang or b in tree.lang:
                together[(a, b)] += 1

    couplings = []
    for (a, b), shared in together.items():
        degree = shared / (counted[a] + counted[b] - shared)
        linked = b in edges.get(a, ()) or a in edges.get(b, ())
        if shared >= min_shared and degree >= MIN_DEGREE and not (linked and comp(a) == comp(b)):
            couplings.append({'a': a, 'b': b, 'shared': shared, 'degree': round(degree, 2),
                              'cross': comp(a) != comp(b), 'hidden': not linked,
                              'config': a in tree.config or b in tree.config})
    couplings.sort(key=lambda c: (not (c['hidden'] and c['cross']), c['config'], not c['cross'],
                                  -c['shared'], -c['degree'], c['a']))

    components = []
    for name in sorted(members):
        files = members[name]
        ca, ce = len(fan_in[name]), len(fan_out[name])
        reached = {b for a in fan_in[name] for b in edges[a] if b in tree.lang and comp(b) == name}
        doors = collections.Counter({b: len([a for a in importers[b] if comp(a) != name]) for b in reached})
        linked = {a for a in files if any(b in tree.lang and comp(b) == name for b in edges.get(a, ()))}
        linked |= {b for a in files for b in edges.get(a, ()) if b in tree.lang and comp(b) == name}
        # Exposure only means something when the files work as one unit, not for a folder of independent modules.
        is_unit = len(files) >= UNIT_FILES and len(linked) * 2 >= len(files) and name not in package_level
        components.append({
            'name': name, 'files': len(files), 'loc': sum(loc[p] for p in files), 'commits': comp_churn[name],
            'fan_in': ca, 'fan_out': ce, 'instability': round(ce / (ca + ce), 2) if ca + ce else None,
            'exposure': round(len(reached) / len(files), 2) if ca and is_unit else None,
            'front_doors': [path for path, _ in doors.most_common(3)],
        })
    by_name = {c['name']: c for c in components}

    # Stable Dependencies: a component others rely on should not rely on a less stable one.
    wrong_way = []
    for (ca, cb), pairs in comp_edges.items():
        ia, ib = by_name.get(ca, {}).get('instability'), by_name.get(cb, {}).get('instability')
        if ia is not None and ib is not None and ib - ia >= STABILITY_GAP and by_name[ca]['fan_in']:
            wrong_way.append({'from': ca, 'to': cb, 'from_instability': ia, 'to_instability': ib,
                              'to_commits': comp_churn[cb], 'imports': len(pairs),
                              'example': list(sorted(pairs)[0])})
    wrong_way.sort(key=lambda w: (-(w['to_instability'] - w['from_instability']) * (1 + w['to_commits']), w['from']))

    # Stable (I of 0.3 or less), relied on by three or more files, and among the busiest third of components.
    busiest = sorted((c['commits'] for c in components), reverse=True)
    busy = busiest[max(0, len(busiest) // 3 - 1)] if busiest else 0
    painful = [c['name'] for c in components
               if c['instability'] is not None and c['instability'] <= 0.3 and c['fan_in'] >= 3
               and c['commits'] >= max(busy, 3)]

    comp_graph, real = collections.defaultdict(set), {}
    for (ca, cb), pairs in comp_edges.items():
        real[(ca, cb)] = [pair for pair in pairs if pair not in notes['type_only']]
        if real[(ca, cb)]:
            comp_graph[ca].add(cb)
    comp_cycles = []
    for group in strongly_connected(comp_graph):
        inside = sorted(((len(pairs), a, b, list(sorted(pairs)[0])) for (a, b), pairs in real.items()
                         if pairs and a in group and b in group))
        comp_cycles.append({'components': group,
                            'edges': [{'from': a, 'to': b, 'imports': n, 'example': ex} for n, a, b, ex in inside]})
    file_cycles = strongly_connected({a: {b for b in t if b in tree.lang and (a, b) not in notes['type_only']}
                                      for a, t in edges.items()})

    exports = {p: count_exports(tree.lang[p], tree.text(p)) for p in source}
    wide = sorted(({'file': p, 'exports': n, 'loc': loc[p]} for p, n in exports.items() if n and n >= WIDE_EXPORTS),
                  key=lambda w: (-w['exports'], w['file']))
    thin = []
    for path in source:
        local = [b for b in edges.get(path, ()) if b in tree.lang and tree.lang[b] != 'css']
        stem = os.path.splitext(path.rsplit('/', 1)[-1])[0]
        if (0 < loc[path] <= THIN_LINES and len(local) == 1 and importers[path] and stem not in ENTRY_NAMES
                and tree.lang[path] != 'css'):
            thin.append({'file': path, 'loc': loc[path], 'wraps': local[0], 'used_by': len(importers[path])})
    thin.sort(key=lambda t: (-t['used_by'], t['file']))

    hotspots = sorted(({'file': p, 'commits': churn[p], 'fixes': fixes[p], 'loc': loc[p],
                        'lines_changed': lines_changed[p], 'used_by': len(importers[p])}
                       for p in source if churn[p] >= MIN_HOTSPOT_COMMITS),
                      key=lambda h: (-h['commits'] * h['loc'], h['file']))
    largest = sorted(({'file': p, 'loc': loc[p], 'commits': churn[p]} for p in source),
                     key=lambda f: (-f['loc'], f['file']))

    externals = []
    for package, users in notes['external'].items():
        users = {p for p in users if p not in tree.tests}
        areas = collections.Counter(comp(p) for p in users)
        if len(users) >= 2:  # a package one file uses has no reach to speak of
            externals.append({'package': package, 'files': len(users), 'components': len(areas),
                              'mostly_in': [name for name, _ in areas.most_common(3)]})
    externals.sort(key=lambda e: (-e['components'], -e['files'], e['package']))

    measured = [c for c in components if c['exposure'] is not None]
    weight = sum(c['loc'] for c in measured)
    shallow = git(root, 'rev-parse', '--is-shallow-repository')
    languages = collections.Counter()
    for path in source:
        languages[os.path.splitext(path)[1].lower()] += loc[path]
    unparsed = sorted({os.path.splitext(p)[1] for p in source if tree.lang[p] == 'other'})
    result = {
        'project': os.path.basename(os.path.abspath(root)),
        'date': datetime.date.today().isoformat(),
        'since': since, 'depth': depth,
        'history': None if commits is None else {'commits': considered, 'all_commits': len(commits),
                                                 'oversized_skipped': oversized,
                                                 'shallow': (shallow or '').strip() == 'true'},
        'languages': dict(languages.most_common(8)),
        'tests': {'files': len(tree.tests), 'loc': sum(loc[p] for p in tree.tests)},
        'scoreboard': {
            'source_files': len(source),
            'source_lines': sum(loc[p] for p in source),
            'component_cycles': len(comp_cycles),
            'file_cycles': len(file_cycles),
            'wrong_way_dependencies': len(wrong_way),
            'hidden_couplings': sum(1 for c in couplings if c['hidden'] and c['cross'] and not c['config']),
            'changes_touching_3plus_components_pct': round(100 * spread[3] / considered) if considered else None,
            'avg_exposure_pct': round(100 * sum(c['exposure'] * c['loc'] for c in measured) / weight) if weight else None,
            'largest_file_lines': largest[0]['loc'] if largest else 0,
        },
        'spread': {'one': spread[1], 'two': spread[2], 'three_plus': spread[3]},
        'components': components,
        'component_cycles': comp_cycles,
        'file_cycles': [group[:12] for group in file_cycles[:20]],
        'wrong_way': wrong_way[:50],
        'painful': painful,
        'couplings': couplings[:60],
        'hotspots': hotspots[:40],
        'largest': largest[:25],
        'wide': wide[:25],
        'thin': thin[:25],
        'externals': externals[:40],
        'caveats': notes['inferred'] + (
            [f"{notes['unresolved']} relative imports could not be resolved; the import graph is missing those edges."]
            if notes['unresolved'] else []) + (
            [f"No import parser for {', '.join(unparsed)}: those files count for size and history only."]
            if unparsed else []),
    }
    return result, edges


# ---------------------------------------------------------------- rules

def glob_to_regex(pattern):
    """'src/core/**' style globs: ** crosses folders, * stays inside one, a trailing / means everything below."""
    if pattern.endswith('/'):
        pattern += '**'
    out = ''
    for token in re.split(r'(\*\*/?|\*|\?)', pattern):
        out += {'**/': '(?:.*/)?', '**': '.*', '*': '[^/]*', '?': '[^/]'}.get(token) or re.escape(token)
    return re.compile(out + r'\Z')


def check_rules(text, result, edges):
    """Rules the project has agreed to hold. Returns the violations as sentences.

        src/core/** !-> src/ui/**     nothing in core may import from ui
        no-cycles                     no dependency cycles between components
        no-file-cycles                no import cycles between files
    """
    broken = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split('#')[0].strip()
        if not line:
            continue
        if line == 'no-cycles':
            broken += [f"no-cycles: {' <-> '.join(c['components'])}" for c in result['component_cycles']]
        elif line == 'no-file-cycles':
            broken += [f"no-file-cycles: {' <-> '.join(group)}" for group in result['file_cycles']]
        elif '!->' in line:
            left, right = (glob_to_regex(side.strip()) for side in line.split('!->', 1))
            for a in sorted(edges):
                if left.match(a):
                    broken += [f'{line}: {a} imports {b}' for b in sorted(edges[a]) if right.match(b) or right.match(b + '/')]
        else:
            broken.append(f'line {number}: cannot read rule "{line}"')
    return broken


# ---------------------------------------------------------------- the report

SCOREBOARD_LABELS = [
    ('source_files', 'Source files'),
    ('source_lines', 'Source lines'),
    ('component_cycles', 'Dependency cycles between components'),
    ('file_cycles', 'Import cycles between files'),
    ('wrong_way_dependencies', 'Dependencies pointing at less stable code'),
    ('hidden_couplings', 'Hidden couplings (change together, no import, different components)'),
    ('changes_touching_3plus_components_pct', 'Changes that touched 3+ components (%)'),
    ('avg_exposure_pct', 'Average exposure of components (%)'),
    ('largest_file_lines', 'Largest file (lines)'),
    ('rule_violations', 'Broken rules'),
]


def table(rows, header):
    widths = [max(len(str(row[i])) for row in [header] + rows) for i in range(len(header))]
    line = lambda row: '  '.join(str(cell).rjust(w) if i < len(row) - 1 else str(cell)
                                 for i, (cell, w) in enumerate(zip(row, widths)))
    return ['```', line(header)] + [line(row) for row in rows] + ['```']


def render(result, baseline=None, top=12, broken=None):
    out, board, hist = [], result['scoreboard'], result['history']
    span = 'no git history'
    if hist:
        span = f"{hist['all_commits']} commits since {result['since']}, {hist['commits']} of them changing source"
        if hist['oversized_skipped']:
            span += f" ({hist['oversized_skipped']} bulk commits left out)"
    cut = f"folders {result['depth']} deep" if result['depth'] else 'big folders split, small ones kept whole'
    out += [f"# Architecture scan: {result['project']}", '',
            f"{result['date']} · {board['source_files']} source files, {board['source_lines']:,} lines · "
            f"{len(result['components'])} components ({cut}) · {span} · "
            f"tests left out ({result['tests']['files']} files)", '']
    if not board['source_files']:
        out += ['**No source files found here.** Check the path. If the project is in a language this scanner does not '
                'know, gather the evidence by hand from the git history instead.', '']
    if hist and hist['shallow']:
        out += ['**The clone is shallow, so the history numbers understate. Run `git fetch --unshallow` and scan again.**', '']
    if hist and hist['commits'] < THIN_HISTORY:
        out += [f'Fewer than {THIN_HISTORY} commits in the window: read the history sections as hints only.', '']

    out += ['## Scoreboard', '']
    before = (baseline or {}).get('scoreboard') or {}
    rows = []
    for key, label in SCOREBOARD_LABELS:
        if key not in board:
            continue
        now, was = board[key], before.get(key)
        row = [label, '-' if now is None else now]
        if baseline:
            move = '' if None in (now, was) or now == was else ('up' if now > was else 'down')
            row += ['-' if was is None else was, move]
        rows.append(row[1:] + row[:1])
    out += table(rows, (['now', 'last', 'moved'] if baseline else ['now']) + ['measure'])
    if baseline:
        out += [f"Compared with the scan of {baseline.get('date', 'last time')}."]
    out += ['']

    def section(title, guide, lines):
        if lines:
            out.extend([f'## {title}', ''] + ([guide, ''] if guide else []) + lines + [''])

    if broken is not None:
        section('Rules', 'The rules this project agreed to hold.' if broken else '',
                [f'- BROKEN {b}' for b in broken] or ['All rules hold.'])

    section('Hotspots', 'Large files that change often, ranked by commits times lines. Complexity costs most where the '
            'work happens, so read these first. "fixes" counts commits whose subject says fix, bug or revert. '
            '"used by" counts the files that import it: 0 is normal for a page, a script or an entry point.',
            table([[h['commits'], h['fixes'], h['loc'], h['used_by'], h['file']] for h in result['hotspots'][:top]],
                  ['commits', 'fixes', 'lines', 'used by', 'file']) if result['hotspots'] else [])

    sp = result['spread']
    total = sum(sp.values())
    if total:
        section('How far a change spreads',
                'When one change needs edits in many components, a single decision is spread across them.',
                [f"Of {total} changes: {sp['one']} stayed in one component, {sp['two']} touched two, "
                 f"{sp['three_plus']} touched three or more ({round(100 * sp['three_plus'] / total)}%)."])

    pairs = result['couplings'][:top]
    section('Files that change together',
            'A "hidden" pair has no import between its files, so nothing in the code shows the link: the same '
            'knowledge probably lives in both. A "config" pair is a source file and a settings or data file '
            '(JSON, YAML, TOML, SQL), which no import could link. "cross" means the two sit in different components. '
            'Together = commits that changed both; degree = that count over commits that changed either.',
            table([[c['shared'], c['degree'], 'config' if c.get('config') else 'hidden' if c['hidden'] else 'import',
                    'cross' if c['cross'] else 'same',
                    f"{c['a']}  +  {c['b']}"] for c in pairs], ['together', 'degree', 'link', 'where', 'pair']) if pairs else [])

    lines = []
    for cycle in result['component_cycles'][:6]:
        lines.append(f"- {'  <->  '.join(cycle['components'])}")
        for e in cycle['edges'][:4]:
            lines.append(f"  - {e['from']} -> {e['to']}: {e['imports']} import(s), e.g. {e['example'][0]} -> {e['example'][1]}")
    section('Dependency cycles between components',
            'Components in a cycle cannot be understood, tested or changed alone. The edges are listed lightest '
            'first: the first one is usually the cheapest to cut, by inverting it or by moving the shared piece.', lines)
    section('Import cycles between files', 'Cycles inside a component are milder, but each is a set of files that must '
            'be read together. Imports of types alone are not counted, here or above: they vanish when the code is built.',
            [f"- {'  <->  '.join(group)}" for group in result['file_cycles'][:top]])

    show = lambda v: '-' if v is None else v
    section('Components',
            'I (instability) = fan-out / (fan-in + fan-out): 0 means much depends on it and it depends on nothing, '
            '1 means the reverse. Exposure = share of its files that outsiders import: low means a narrow front door. '
            'It is shown only where the files work as one unit (four or more, most of them linked by imports); '
            'a folder of independent modules has no front door to measure.',
            table([[c['files'], c['loc'], c['commits'], c['fan_in'], c['fan_out'], show(c['instability']),
                    show(None if c['exposure'] is None else f"{round(100 * c['exposure'])}%"), c['name']]
                   for c in sorted(result['components'], key=lambda c: -c['loc'])[:max(top, 20)]],
                  ['files', 'lines', 'commits', 'fan-in', 'fan-out', 'I', 'exposure', 'component']))

    section('Dependencies pointing at less stable code',
            'Dependencies should run toward code that changes less. Each line is a component others rely on that '
            'imports a less stable one.',
            [f"- {w['from']} (I {w['from_instability']}) -> {w['to']} (I {w['to_instability']}, {w['to_commits']} commits): "
             f"{w['imports']} import(s), e.g. {w['example'][0]} -> {w['example'][1]}" for w in result['wrong_way'][:top]])
    section('Depended on and still changing',
            'Much depends on these components and they change often, so each change ripples. '
            'Either settle their interface or stop so much from depending on them.',
            [f'- {name}' for name in result['painful']])

    section('Outside packages by reach',
            'How far each outside package reaches into the code. A framework, database client or vendor SDK that '
            'shows up in many components is a detail the whole system now knows about.',
            table([[e['files'], e['components'], e['package'], ', '.join(e['mostly_in'])] for e in result['externals'][:top]],
                  ['files', 'components', 'package', 'mostly in']) if result['externals'] else [])

    section('Widest interfaces', 'Files that offer the most names. A wide file is often a grab bag, and callers '
            'depend on all of it to use a little.',
            table([[w['exports'], w['loc'], w['file']] for w in result['wide'][:top]], ['exports', 'lines', 'file'])
            if result['wide'] else [])
    section('Thin files', 'Small files that lean on exactly one other file. Check whether each adds anything '
            'or only passes calls along.',
            table([[t['loc'], t['used_by'], f"{t['file']}  ->  {t['wraps']}"] for t in result['thin'][:top]],
                  ['lines', 'used by', 'file -> wraps']) if result['thin'] else [])
    section('Largest files', 'Size alone is not a fault: a large file behind a small interface can be a deep module.',
            table([[f['loc'], f['commits'], f['file']] for f in result['largest'][:top]], ['lines', 'commits', 'file']))
    section('Caveats', 'Where these numbers are weak.', [f'- {c}' for c in result['caveats']])
    return '\n'.join(out).rstrip() + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('path', nargs='?', default='.', help='Project folder, or a subfolder to review on its own.')
    parser.add_argument('--since', default='12 months ago', help='How far back to read history (default: 12 months ago).')
    parser.add_argument('--depth', type=int,
                        help='Cut components at this folder depth (default: split big folders, keep small ones whole).')
    parser.add_argument('--top', type=int, default=12, help='Rows per list (default: 12).')
    parser.add_argument('--json', dest='json_out', help='Also save the result here, for the next run to compare with.')
    parser.add_argument('--baseline', help="A previous run's JSON: adds last-time numbers to the scoreboard.")
    parser.add_argument('--rules', help='A rules file to check (see check_rules).')
    parser.add_argument('--check', action='store_true',
                        help='With --rules: print only the broken rules and exit 1 if there are any. For a test command or a hook.')
    args = parser.parse_args(argv)
    if not os.path.isdir(args.path):
        parser.error(f'{args.path} is not a folder')
    if args.check and not args.rules:
        parser.error('--check needs --rules')

    if hasattr(sys.stdout, 'reconfigure'):  # paths are UTF-8 whatever the console's code page is (Windows)
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    def read(path, what):
        try:
            with open(path, encoding='utf-8') as handle:
                return handle.read()
        except OSError as problem:
            parser.error(f'cannot read the {what} file {path}: {problem.strerror}')

    rules = read(args.rules, 'rules') if args.rules else None
    baseline = None
    if args.baseline:
        try:
            baseline = json.loads(read(args.baseline, 'baseline'))
        except ValueError:
            parser.error(f'the baseline file {args.baseline} is not JSON; pass the scan.json a previous run saved')

    result, edges = scan(args.path, since=args.since, depth=args.depth)
    broken = None
    if rules is not None:
        broken = check_rules(rules, result, edges)
        result['scoreboard']['rule_violations'] = len(broken)
        result['rule_violations'] = broken
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, 'w', encoding='utf-8') as handle:
            json.dump(result, handle, indent=1)
            handle.write('\n')
    if args.check:  # a test command or a hook wants the answer, not the report
        sys.stdout.write(''.join(f'BROKEN {b}\n' for b in broken) or 'All architecture rules hold.\n')
        return 1 if broken else 0
    sys.stdout.write(render(result, baseline, args.top, broken))
    return 0


if __name__ == '__main__':
    sys.exit(main())
