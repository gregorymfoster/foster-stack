#!/usr/bin/env python3
"""Navigation probes: measure how easily a newcomer finds their way around a codebase.

Real history is the answer key. For a past commit, a probe agent gets the code as it was just before
the commit and the commit's message as a work item, and says which files it would edit. Its answer is
scored against the files the commit really changed. This script picks the commits, prepares a clean
copy of the code for each, writes the prompts, and scores the answers. It starts no agent itself.

    python3 probes.py select <project> --out <work-folder> --key <key.json> [--n 10] [--since "6 months ago"]
    python3 probes.py lexical <work-folder> --out answers.json
    python3 probes.py score  <key.json> <answers.json> [--mode subagent|simulated|lexical] [--json out.json] [--baseline last.json]

The copies are exported with `git archive`, so they hold no git history and nothing of the commit
that came after. `lexical` answers the same tasks with a plain keyword ranker and no agent: free, repeatable, and a floor
that any probe agent should beat. Folders where earlier measurements are kept (docs/foster/measure, arch, fuzz) are
left out, since they may name files. Keep the key file outside the work folder.

Needs Python 3.8 or later and git. Standard library only, no network. Reads the project; writes only
the work folder, the key and the JSON file you name.
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tarfile

if sys.version_info < (3, 8):
    sys.exit('probes.py needs Python 3.8 or later; this is Python %d.%d.' % sys.version_info[:2])

MAX_PROBES = 20          # a cost cap: 20 probes at 15 calls each is 300 tool calls of a cheaper model
DEFAULT_PROBES = 10
DEFAULT_BUDGET = 15      # tool calls a probe may spend before it must answer
MAX_TREE_MB = 300        # a copy per probe; refuse bigger trees unless told to go on
MAX_ANSWER_FILES = 5
CONFIDENT = 0.8          # a probe this sure and wrong is the costly kind of wrong

# The same file kinds as measure.py (a test in scripts/ keeps the two in step).
SOURCE_EXTS = {'.py', '.js', '.jsx', '.mjs', '.cjs', '.ts', '.tsx', '.mts', '.cts', '.go', '.rs', '.java', '.kt', '.kts',
               '.cs', '.c', '.h', '.cc', '.cpp', '.cxx', '.hpp', '.hh', '.swift', '.php', '.dart', '.rb', '.ex', '.exs',
               '.lua', '.scala', '.vue', '.svelte', '.m', '.mm', '.sh', '.zig', '.hs', '.clj', '.ml', '.erl', '.fs', '.pl',
               '.groovy'}
TESTS = re.compile(
    r'(^|/)(tests?|__tests__|specs?|e2e|cypress|playwright|fixtures|testdata|__mocks__|mocks|UITests)/'
    r'|(^|/)(test_[^/]+\.py|conftest\.py)$|[._-](test|spec|tests)\.[^/.]+$|_test\.(go|py|rs|rb|c|cc|cpp|dart)$'
    r'|[a-z0-9]Tests?\.(swift|java|kt|cs|php)$')
GENERATED = re.compile(r'\.min\.js$|\.generated\.|\.gen\.|_pb2(_grpc)?\.py$|\.pb\.go$|\.d\.ts$|(^|/)generated/'
                       r'|\.(g|freezed)\.dart$|\.(g|designer)\.cs$|(^|/)(locale|locales|i18n)/', re.I)
NOT_PRODUCT = re.compile(r'(^|/)(docs?|examples?|samples?|demos?|bench(es|marks?)?|website|\.?storybook)/', re.I)
VENDORED = {'node_modules', 'vendor', 'third_party', 'Pods', 'Carthage', 'bower_components', 'site-packages', 'dist', 'build',
            'out', 'target', '__pycache__'}
LEFT_OUT = ('docs/foster/measure/', 'docs/foster/arch/', 'docs/foster/fuzz/')   # records that may name the answer
BORING = re.compile(r'^(merge|revert|bump|release|version|update (dep|lock)|chore|typo|fix typo|lint|format|style|wip|docs?[:(]|'
                    r'ci[:(]|build[:(]|test[:(]|deps)', re.I)
# "fix(context): ..." names the module the change is in, which would give the answer away: keep only the words after it.
SCOPE = re.compile(r'^(feat|fix|refactor|perf|chore|docs?|test|build|ci|style|revert)(\([^)]*\))?!?:\s*', re.I)
TRAILER = re.compile(r'^(co-authored-by|signed-off-by|reviewed-by|claude-session|change-id|cc|fixes|closes|resolves)\b.*$|https?://\S+',
                     re.I | re.M)

PROMPT = """You are new to this codebase and have never seen it. It is the folder {repo} (there is no git history and no network).

Work item: {task}

Find the files someone would have to edit to do this work item. Search and read as much as you need, but stop after at most {budget} tool calls and answer with what you have. Do not run the project or its tests, and do not edit anything. Stay inside the folder.

Answer with only this JSON and no other text:
{{"files": ["path/relative/to/the/folder", ...], "confidence": 0.0, "calls": 0, "reason": "one sentence on why these files"}}
List at most {limit} files that exist, most likely first. "confidence" is how sure you are, from 0 to 1. "calls" is how many tool calls you used.
"""


def git(root, *args, text=True):
    try:
        done = subprocess.run(['git', '-C', root, '-c', 'core.quotePath=false', *args], capture_output=True,
                              encoding='utf-8' if text else None, errors='replace' if text else None)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def is_source(path):
    parts = path.split('/')
    return (os.path.splitext(path)[1].lower() in SOURCE_EXTS and not TESTS.search(path) and not GENERATED.search(path)
            and not NOT_PRODUCT.search(path) and not any(d in VENDORED or d.startswith('.') for d in parts[:-1]))


# ---------------------------------------------------------------- choosing the tasks

def work_item(subject, body):
    text = TRAILER.sub('', SCOPE.sub('', subject) + '\n\n' + body)
    text = re.sub(r'\s*\(#\d+\)', '', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()[:700]


def candidates(root, since, max_files):
    """Commits that make fair tasks: a real change to one to max_files existing source files, described in words."""
    log = git(root, 'log', '--since=' + since, '--no-merges', '-M', '--name-status', '--format=%x01%H%x02%P%x02%s%x02%b%x03')
    if log is None:
        return None
    found = []
    for chunk in log.split('\x01')[1:]:
        header, _, changes = chunk.partition('\x03')
        sha, parents, subject, body = (header.split('\x02') + ['', '', '', ''])[:4]
        if not parents.split() or len(parents.split()) > 1:
            continue
        truth, touched = [], []
        for line in changes.strip().splitlines():
            cols = line.split('\t')
            status, paths = cols[0][:1], cols[1:]
            touched += paths
            if status in ('M', 'R') and is_source(paths[0]):
                truth.append(paths[0])     # the path as it was before the commit
        text = work_item(subject, body)
        if not 1 <= len(truth) <= max_files or BORING.match(subject.strip()) or len(text) < 25:
            continue
        # a message that names a file gives the answer away
        if any(os.path.basename(p) in text or p in text for p in touched):
            continue
        found.append({'commit': sha, 'parent': parents.split()[0], 'subject': subject.strip(), 'task': text, 'truth': sorted(set(truth))})
    return found


def export_tree(root, commit, dest):
    """Write the files of one commit into dest, with no history, leaving out the measurement records."""
    os.makedirs(dest, exist_ok=True)
    proc = subprocess.Popen(['git', '-C', root, 'archive', '--format=tar', commit], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    with tarfile.open(fileobj=proc.stdout, mode='r|') as archive:
        for member in archive:
            name = member.name
            if name.startswith(('/', '..')) or '/../' in name or member.issym() or member.islnk() or any((name.rstrip('/') + '/').startswith(x) for x in LEFT_OUT):
                continue
            archive.extract(member, dest)
    proc.wait()
    return proc.returncode == 0


def count_sources(repo):
    """How many source files a probe could name: the field a guess has to cover."""
    total = 0
    for folder, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in VENDORED and not d.startswith('.')]
        rel = os.path.relpath(folder, repo)
        total += sum(1 for n in names if is_source(n if rel == '.' else '%s/%s' % (rel.replace(os.sep, '/'), n)))
    return total


def tree_megabytes(root, commit):
    listing = git(root, 'ls-tree', '-r', '-l', commit)
    return sum(int(l.split()[3]) for l in (listing or '').splitlines() if l.split()[3].isdigit()) / 1e6 if listing else 0


def select(args):
    if git(args.project, 'rev-parse', '--git-dir') is None:
        sys.exit('%s has no git history. Probes need it: the answer key comes from past commits.' % args.project)
    wanted = min(args.n, MAX_PROBES)
    if args.n > MAX_PROBES and not args.allow_more:
        print('Capped at %d probes. Pass --allow-more to go beyond, with the user\'s agreement.' % MAX_PROBES)
    pool = candidates(args.project, args.since, args.max_files) or []
    pool.sort(key=lambda c: hashlib.sha1((str(args.seed) + c['commit']).encode()).hexdigest())
    chosen = pool[:wanted]
    if args.n > MAX_PROBES and args.allow_more:
        chosen = pool[:args.n]
    questions = []
    if args.questions:
        with open(args.questions, encoding='utf-8') as handle:
            questions = json.load(handle)
    if not chosen and not questions:
        sys.exit('No fair tasks in the window: need commits that change 1 to %d source files and say what they did. '
                 'Try a longer --since or a larger --max-files.' % args.max_files)
    megabytes = tree_megabytes(args.project, 'HEAD')
    if megabytes * len(chosen) > MAX_TREE_MB * 3 and not args.force:
        sys.exit('The tree is %.0f MB and %d copies would be written. Pass --force to go on, or measure a subfolder.' % (megabytes, len(chosen)))
    os.makedirs(args.out, exist_ok=True)
    key, tasks = [], []
    for number, c in enumerate(chosen, 1):
        name = 'p%02d' % number
        repo = os.path.abspath(os.path.join(args.out, name, 'repo'))
        if not export_tree(args.project, c['parent'], repo):
            print('Could not export %s; skipped.' % c['parent'][:8])
            continue
        tasks.append({'id': name, 'kind': 'history', 'task': c['task'], 'repo': repo})
        key.append({'id': name, 'kind': 'history', 'commit': c['commit'], 'subject': c['subject'], 'truth': c['truth'],
                    'source_files': count_sources(repo)})
    if questions:
        head = os.path.abspath(os.path.join(args.out, 'questions', 'repo'))
        export_tree(args.project, 'HEAD', head)
        for number, q in enumerate(questions, 1):
            name = 'q%02d' % number
            tasks.append({'id': name, 'kind': 'question', 'task': q['prompt'], 'repo': head})
            key.append({'id': name, 'kind': 'question', 'subject': q['prompt'], 'truth': sorted(q['files']),
                        'source_files': count_sources(head)})
    for t in tasks:
        path = os.path.join(args.out, t['id'], 'prompt.md')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(PROMPT.format(repo=t['repo'], task=t['task'], budget=args.budget, limit=MAX_ANSWER_FILES))
        t['prompt_file'] = path
    with open(os.path.join(args.out, 'tasks.json'), 'w', encoding='utf-8') as handle:
        json.dump(tasks, handle, indent=1)
    os.makedirs(os.path.dirname(os.path.abspath(args.key)), exist_ok=True)
    with open(args.key, 'w', encoding='utf-8') as handle:
        json.dump({'project': os.path.basename(os.path.abspath(args.project)), 'budget': args.budget, 'seed': args.seed,
                   'since': args.since, 'key': key}, handle, indent=1)
    print('%d probes ready in %s (key: %s).' % (len(tasks), args.out, args.key))
    print('Give each probe agent only its prompt.md. Never show the key. Cap: %d probes x %d tool calls = up to %d calls.'
          % (len(tasks), args.budget, len(tasks) * args.budget))
    print('Of %d fair commits in the window, %d were chosen%s.' % (len(pool), len(chosen), ' (fewer than asked)' if len(chosen) < wanted else ''))
    return 0


# ---------------------------------------------------------------- the keyword baseline

STOP = set('the and for with from that this when then into not are was were has have had but can should would could also its '
           'add adds added fix fixes fixed update updates make makes use uses used new set get'.split())


def words(text):
    found = re.findall(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+', text)
    return [w.lower() for w in found if len(w) > 2 and w.lower() not in STOP]


def rank_files(repo, task, limit=MAX_ANSWER_FILES):
    """BM25 over the words in each source file's path and text. No agent: the same ranker for every codebase."""
    docs = {}
    for folder, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in VENDORED and not d.startswith('.')]
        for name in names:
            rel = os.path.relpath(os.path.join(folder, name), repo).replace(os.sep, '/')
            if not is_source(rel) or os.path.getsize(os.path.join(folder, name)) > 1_000_000:
                continue
            with open(os.path.join(folder, name), encoding='utf-8', errors='ignore') as handle:
                docs[rel] = words(rel) * 3 + words(handle.read())
    query = set(words(task))
    if not docs or not query:
        return []
    avg = sum(len(d) for d in docs.values()) / len(docs)
    frequency = {w: sum(1 for d in docs.values() if w in set(d)) for w in query}
    scores = {}
    for rel, doc in docs.items():
        counts = {}
        for w in doc:
            if w in query:
                counts[w] = counts.get(w, 0) + 1
        scores[rel] = sum(math.log(1 + (len(docs) - frequency[w] + 0.5) / (frequency[w] + 0.5)) * c * 2.2 / (c + 1.2 * (0.25 + 0.75 * len(doc) / avg))
                          for w, c in counts.items())
    ranked = sorted((r for r in scores if scores[r] > 0), key=lambda r: (-scores[r], r))
    return ranked[:limit]


def lexical(args):
    with open(os.path.join(args.work, 'tasks.json'), encoding='utf-8') as handle:
        tasks = json.load(handle)
    answers = [{'id': t['id'], 'files': rank_files(t['repo'], t['task']), 'confidence': None, 'calls': 0, 'reason': 'keyword ranking'}
               for t in tasks]
    with open(args.out, 'w', encoding='utf-8') as handle:
        json.dump(answers, handle, indent=1)
    print('%d tasks answered by keyword ranking into %s. Score with --mode lexical.' % (len(answers), args.out))
    return 0


# ---------------------------------------------------------------- scoring

def wilson(k, n, z=1.96):
    """A 95% interval for k successes in n tries. With ten probes it is wide, and that is the honest answer."""
    if not n:
        return (0.0, 1.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def norm(path):
    path = str(path).strip().replace('\\', '/')
    return re.sub(r'^(\./)+', '', path)


def chance(source_files, truth_size, limit=MAX_ANSWER_FILES):
    """The odds that naming `limit` source files at random includes every changed file. Near 1 for a tiny project."""
    if not source_files or not 0 < truth_size <= source_files:
        return None
    named = min(limit, source_files)
    if truth_size > named:
        return 0.0
    return math.comb(source_files - truth_size, named - truth_size) / math.comb(source_files, named)


def score_one(entry, answer, repo_exists=None):
    truth = set(entry['truth'])
    given = []
    for f in (answer or {}).get('files') or []:
        f = norm(f)
        if f and f not in given:
            given.append(f)
    given = given[:MAX_ANSWER_FILES]
    hits = [f for f in given if f in truth]
    confidence = (answer or {}).get('confidence')
    calls = (answer or {}).get('calls')
    gave_up = not given
    invented = [f for f in given if repo_exists and not repo_exists(f)]
    return {'id': entry['id'], 'truth': sorted(truth), 'files': given, 'hit': bool(given and given[0] in truth),
            'found': bool(given) and truth <= set(given), 'recall': len(hits) / len(truth) if truth else 0.0, 'gave_up': gave_up,
            'confident_wrong': isinstance(confidence, (int, float)) and confidence >= CONFIDENT and not hits,
            'invented': invented, 'chance': chance(entry.get('source_files'), len(truth)),
            'calls': calls if isinstance(calls, (int, float)) else None,
            'confidence': confidence if isinstance(confidence, (int, float)) else None, 'reason': (answer or {}).get('reason', '')}


def summarise(results):
    n = len(results)
    count = lambda key: sum(1 for r in results if r[key])
    calls = sorted(r['calls'] for r in results if r['calls'] is not None)
    c = [r['chance'] for r in results if r.get('chance') is not None]
    return {'n': n, 'found': count('found'), 'found_ci': [round(x, 2) for x in wilson(count('found'), n)],
            'hit': count('hit'), 'hit_ci': [round(x, 2) for x in wilson(count('hit'), n)],
            'mean_recall': round(sum(r['recall'] for r in results) / n, 2) if n else None,
            'confident_wrong': count('confident_wrong'), 'gave_up': count('gave_up'),
            'invented_paths': sum(len(r['invented']) for r in results),
            'chance': round(sum(c) / len(c), 2) if c else None,
            'median_calls': calls[len(calls) // 2] if calls else None}


def percent(x):
    return '%d%%' % round(100 * x)


def render(summary, results, mode, base=None):
    s = summary
    out = ['# Navigation probes (%s)' % mode, '',
           '%d probes. Found every changed file in the answer: %d of %d (%s to %s). Put the right file first: %d of %d (%s to %s). '
           'Mean share of changed files found: %s.' % (s['n'], s['found'], s['n'], percent(s['found_ci'][0]), percent(s['found_ci'][1]),
                                                       s['hit'], s['n'], percent(s['hit_ci'][0]), percent(s['hit_ci'][1]), s['mean_recall']),
           ]
    if s.get('chance') is not None:
        out.append('Naming %d files at random would have found every changed file in about %s of these.%s'
                   % (MAX_ANSWER_FILES, percent(s['chance']), ' The project is small enough that guessing does well, so probes say little here.'
                      if s['chance'] >= 0.4 else ''))
    if mode != 'lexical':
        out.append('Confidently wrong (sure of 0.8 or more, found nothing): %d. Gave up or ran out of calls: %d. Invented paths: %d. Median tool calls: %s.'
                   % (s['confident_wrong'], s['gave_up'], s['invented_paths'], s['median_calls']))
    if mode == 'lexical':
        out += ['', '**Keyword ranker, no agent.** It shows how well the words of a work item match the words in the code. '
                'An agent should do better; when it does not, look at the wrong turns below.']
    if mode == 'simulated':
        out += ['', '**Simulated:** a strong agent played the newcomer, so this is weaker evidence than a separate cheaper agent '
                'and must not be compared with subagent runs.']
    if base:
        b = base['summary']
        if base.get('mode') != mode:
            out += ['', '**Not comparable** with the last run: it was %s, this one is %s.' % (base.get('mode'), mode)]
        else:
            lo, hi, blo, bhi = s['found_ci'][0], s['found_ci'][1], b['found_ci'][0], b['found_ci'][1]
            verdict = 'the intervals overlap, so this is not evidence of change' if lo <= bhi and blo <= hi \
                else ('better' if s['found'] / s['n'] > b['found'] / b['n'] else 'worse')
            out += ['', 'Last run: found %d of %d (%s to %s): %s.' % (b['found'], b['n'], percent(blo), percent(bhi), verdict)]
    if mode == 'lexical':
        out += ['', '| Probe | Work item | Right file first | Found all | Changed files | Answered |', '| --- | --- | --- | --- | --- | --- |']
        for r in results:
            out.append('| %s | %s | %s | %s | %s | %s |' % (
                r['id'], r.get('subject', '')[:50].replace('|', '/'), 'yes' if r['hit'] else 'no', 'yes' if r['found'] else 'no',
                ', '.join(r['truth']), ', '.join(r['files']) or 'nothing'))
    else:
        out += ['', '| Probe | Work item | Right file first | Found all | Calls | Sure | Changed files | Answered |', '| --- | --- | --- | --- | --- | --- | --- | --- |']
        for r in results:
            out.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
                r['id'], r.get('subject', '')[:50].replace('|', '/'), 'yes' if r['hit'] else 'no', 'yes' if r['found'] else 'no',
                '-' if r['calls'] is None else int(r['calls']), '-' if r['confidence'] is None else r['confidence'],
                ', '.join(r['truth']), ', '.join(r['files']) or 'nothing'))
    misses = [r for r in results if not r['found']]
    if misses:
        out += ['', 'Wrong turns, with the probe\'s own reason. Read these for the pattern: they say what misled a newcomer.', '']
        out += ['- %s: said %s; changed %s. "%s"' % (r['id'], ', '.join(r['files'][:3]) or 'nothing', ', '.join(r['truth']), r['reason'][:140]) for r in misses]
    return '\n'.join(out) + '\n'


def score(args):
    with open(args.key, encoding='utf-8') as handle:
        data = json.load(handle)
    with open(args.answers, encoding='utf-8') as handle:
        answers = json.load(handle)
    by_id = {a.get('id'): a for a in answers if isinstance(a, dict)}
    roots = {}
    if args.work:
        try:
            with open(os.path.join(args.work, 'tasks.json'), encoding='utf-8') as handle:
                roots = {t['id']: t['repo'] for t in json.load(handle)}
        except OSError:
            pass
    results = []
    for entry in [e for e in data['key'] if e['id'] not in args.skip]:
        exists = (lambda root: lambda f: os.path.isfile(os.path.join(root, f)))(roots[entry['id']]) if entry['id'] in roots else None
        result = score_one(entry, by_id.get(entry['id']), exists)
        result['subject'] = entry.get('subject', '')
        results.append(result)
    summary = summarise(results)
    base = None
    if args.baseline:
        with open(args.baseline, encoding='utf-8') as handle:
            base = json.load(handle)
    record = {'schema': 1, 'project': data.get('project'), 'mode': args.mode, 'budget': data.get('budget'), 'summary': summary, 'results': results}
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, 'w', encoding='utf-8') as handle:
            json.dump(record, handle, indent=1)
    sys.stdout.write(render(summary, results, args.mode, base))
    print('\nHistory cell: found %d/%d, first %d/%d%s' % (summary['found'], summary['n'], summary['hit'], summary['n'],
                                                         ' (simulated)' if args.mode == 'simulated' else ''))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('select', help='Pick tasks from history and prepare a clean copy of the code for each.')
    p.add_argument('project')
    p.add_argument('--out', required=True, help='Work folder for the copies and prompts. Probe agents may see this.')
    p.add_argument('--key', required=True, help='Where to write the answer key. Keep it outside --out, and out of probe agents\' sight.')
    p.add_argument('--n', type=int, default=DEFAULT_PROBES, help='Probes (default %d, at most %d).' % (DEFAULT_PROBES, MAX_PROBES))
    p.add_argument('--since', default='6 months ago', help='Take commits from this far back (default: 6 months ago).')
    p.add_argument('--max-files', type=int, default=3, help='Skip commits that change more existing source files than this (default 3).')
    p.add_argument('--budget', type=int, default=DEFAULT_BUDGET, help='Tool calls a probe may use (default %d).' % DEFAULT_BUDGET)
    p.add_argument('--seed', default='1', help='Changes which fair commits are picked. Keep it the same between runs.')
    p.add_argument('--questions', help='A JSON list of {"prompt": ..., "files": [...]} the strong agent verified against the current code.')
    p.add_argument('--allow-more', action='store_true', help='Go past the cap, with the user\'s agreement.')
    p.add_argument('--force', action='store_true', help='Go on even when the copies would be large.')
    p.set_defaults(run=select)
    q = sub.add_parser('score', help='Score the answers against the key.')
    q.add_argument('key')
    q.add_argument('answers', help='A JSON list of the probes\' replies, each with the probe "id" added.')
    q.add_argument('--mode', choices=('subagent', 'simulated', 'lexical'), default='subagent',
                   help='subagent: a separate cheaper agent per probe. simulated: the strong agent played the newcomer (weaker evidence). '
                        'lexical: the keyword ranker.')
    q.add_argument('--skip', nargs='*', default=[], metavar='ID', help='Probes to leave out because the task was not fair (say why in the report).')
    q.add_argument('--work', help='The select --out folder, to check that answered paths exist.')
    q.add_argument('--baseline', help='probes.json from the last run.')
    q.add_argument('--json', dest='json_out', help='Save the scored result here.')
    q.set_defaults(run=score)
    k = sub.add_parser('lexical', help='Answer the prepared tasks with a keyword ranker instead of an agent.')
    k.add_argument('work', help='The select --out folder.')
    k.add_argument('--out', required=True, help='Write the answers here, to give to score.')
    k.set_defaults(run=lexical)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    return args.run(args)


if __name__ == '__main__':
    sys.exit(main())
