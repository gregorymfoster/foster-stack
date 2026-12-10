import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name('arch_scan.py')
spec = importlib.util.spec_from_file_location('arch_scan', SCRIPT)
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)

GIT = shutil.which('git')
ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com', GIT_COMMITTER_NAME='t',
           GIT_COMMITTER_EMAIL='t@example.com', GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)


class Project:
    """A throwaway project folder. write() adds files; commit() records them in git."""

    def __init__(self, case, use_git=False):
        self.root = tempfile.mkdtemp()
        case.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        if use_git:
            self.git('init', '-q')

    def git(self, *args):
        subprocess.run([GIT, '-C', self.root, *args], check=True, capture_output=True, env=ENV)

    def write(self, files):
        for path, text in files.items():
            full = Path(self.root, path)
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(text, encoding='utf-8')
        return self

    def commit(self, files, subject='change'):
        self.write(files)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', subject)
        return self

    def scan(self, **options):
        return scanner.scan(self.root, **options)

    def edges(self, **options):
        return {a: sorted(b) for a, b in self.scan(**options)[1].items() if b}


class ImportTests(unittest.TestCase):
    def test_python_absolute_relative_and_sibling_imports(self):
        project = Project(self).write({
            'src/shop/__init__.py': '',
            'src/shop/orders.py': 'from shop.pricing import total\nfrom . import stock\nimport json\n',
            'src/shop/pricing.py': 'from .tax import (\n    rate,\n    rounding as r,\n)\n',
            'src/shop/tax.py': 'RATE = 1\n',
            'src/shop/stock.py': '',
            'tools/report.py': 'import helpers\nfrom shop import orders\n',
            'tools/helpers.py': '',
        })
        self.assertEqual(project.edges(), {
            'src/shop/orders.py': ['src/shop/pricing.py', 'src/shop/stock.py'],
            'src/shop/pricing.py': ['src/shop/tax.py'],
            'tools/report.py': ['src/shop/orders.py', 'tools/helpers.py'],
        })

    def test_typescript_extensions_index_files_and_aliases(self):
        project = Project(self).write({
            'tsconfig.json': '{\n  // comments are allowed here\n  "compilerOptions": {"baseUrl": ".", "paths": {"@app/*": ["src/app/*"],},},\n}',
            'src/main.ts': "import { start } from './app/start.js'\nimport './styles.css'\nconst late = await import('./lib')\n",
            'src/app/start.ts': "import type { Thing } from '@app/model'\nexport * from '@/lib/format'\nimport react from 'react'\n",
            'src/app/model.tsx': 'export interface Thing {}\n',
            'src/lib/index.ts': "const fs = require('./format')\n",
            'src/lib/format.ts': 'export const format = 1\n',
            'packages/kit/package.json': '{"name": "@acme/kit"}',
            'packages/kit/src/index.ts': 'export const kit = 1\n',
            'src/uses-kit.ts': "import { kit } from '@acme/kit'\nimport gone from './missing'\n",
            'src/styles.css': "@import './theme.css';\n@import url('https://fonts.example/x.css');\n",
            'src/theme.css': ':root {}\n',
        })
        result, edges = project.scan()
        self.assertEqual({a: sorted(b) for a, b in edges.items() if b}, {
            'src/main.ts': ['src/app/start.ts', 'src/lib/index.ts', 'src/styles.css'],
            'src/styles.css': ['src/theme.css'],
            'src/app/start.ts': ['src/app/model.tsx', 'src/lib/format.ts'],
            'src/lib/index.ts': ['src/lib/format.ts'],
            'src/uses-kit.ts': ['packages/kit/src/index.ts'],
        })
        self.assertTrue(any('1 relative imports could not be resolved' in c for c in result['caveats']))

    def test_imports_of_types_alone_do_not_make_a_cycle(self):
        files = {
            'web/screen.ts': "import { load } from '../data/store'\nexport type Row = { id: string }\n",
            'data/store.ts': "import type { Row } from '../web/screen'\nexport const load = (): Row[] => []\n",
        }
        result, edges = Project(self).write(files).scan()
        self.assertEqual(sorted(edges['data/store.ts']), ['web/screen.ts'])      # still a dependency
        self.assertEqual((result['file_cycles'], result['component_cycles']), ([], []))
        files['data/store.ts'] = "import { Row } from '../web/screen'\nexport const load = (): Row[] => []\n"
        result, _ = Project(self).write(files).scan()
        self.assertEqual(result['file_cycles'], [['data/store.ts', 'web/screen.ts']])
        self.assertEqual([c['components'] for c in result['component_cycles']], [['data/', 'web/']])

    def test_outside_packages_are_counted_by_reach(self):
        project = Project(self).write({
            'web/a.ts': "import { z } from 'zod'\nimport fs from 'node:fs'\nimport x from '@scope/pkg/deep'\n",
            'web/b.ts': "import { z } from 'zod'\nimport y from '@scope/pkg'\nimport './a'\n",
            'api/c.py': 'import requests\nimport os\nfrom . import d\n',
            'api/d.py': 'from requests import get\nimport os\nimport json\n',
            'jobs/f.py': 'import json\n',
            'jobs/e.py': 'import requests.adapters\n',
            'web/a.test.ts': "import { z } from 'zod'\n",
        })
        result, _ = project.scan()
        self.assertEqual([(e['package'], e['files'], e['components']) for e in result['externals']],
                         [('requests', 3, 2), ('@scope/pkg', 2, 1), ('zod', 2, 1)])

    def test_rust_go_swift_and_jvm(self):
        project = Project(self).write({
            'Cargo.toml': '[package]\nname = "engine"\n',
            'src/lib.rs': 'pub mod store;\npub mod sync;\n',
            'src/sync.rs': 'use crate::store::disk::Disk;\nuse std::fmt;\n',
            'src/store/mod.rs': 'pub mod disk;\n',
            'src/store/disk.rs': 'use super::super::sync::run;\n',
            'svc/go.mod': 'module example.com/svc\n',
            'svc/cmd/main.go': 'package main\nimport (\n\t"fmt"\n\t"example.com/svc/internal/db"\n)\n',
            'svc/internal/db/db.go': 'package db\n',
            'App/Feed.swift': 'struct FeedView {\n    let store: LibraryStore\n}\n',
            'App/LibraryStore.swift': 'final class LibraryStore {}\n// FeedView is mentioned in a comment only\n',
            'app/src/com/acme/Main.kt': 'import com.acme.data.Repo\nimport com.acme.data.Repo.Companion.open\n',
            'app/src/com/acme/data/Repo.kt': 'class Repo\n',
        })
        self.assertEqual(project.edges(), {
            'src/sync.rs': ['src/store/disk.rs'],
            'src/store/disk.rs': ['src/sync.rs'],
            'svc/cmd/main.go': ['svc/internal/db'],
            'App/Feed.swift': ['App/LibraryStore.swift'],
            'app/src/com/acme/Main.kt': ['app/src/com/acme/data/Repo.kt'],
        })

    def test_csharp_php_dart_and_ruby(self):
        project = Project(self).write({
            # C#: 'using' names a namespace, so edges come from the type names a file mentions.
            'Shop/Orders/OrderService.cs': 'using Shop.Data;\nusing Microsoft.EntityFrameworkCore;\nusing System.Linq;\n'
                                           'namespace Shop.Orders;\npublic class OrderService {\n    OrderStore store;\n}\n',
            'Shop/Data/OrderStore.cs': 'using Microsoft.EntityFrameworkCore;\nnamespace Shop.Data {\n'
                                       '    public sealed class OrderStore { } // OrderService is only in a comment\n}\n',
            'Shop/Data/Part.One.cs': 'namespace Shop.Data;\npublic partial class Split { OrderStore s; }\n',
            'Shop/Data/Part.Two.cs': 'namespace Shop.Data;\npublic partial class Split { }\n',
            'Shop/Orders/UsesSplit.cs': 'namespace Shop.Orders;\nclass UsesSplit { Split x; }\n',   # declared twice: no edge
            # PHP: PSR-4, where the tail of the namespace is the tail of the path.
            'site/app/Http/CartController.php': '<?php\nnamespace App\\Http;\nuse App\\Models\\{Cart, Item as Line};\n'
                                                'use Illuminate\\Http\\Request;\nuse function App\\helpers\\money;\n'
                                                "require_once __DIR__ . '/../helpers.php';\n",
            'site/app/Models/Cart.php': '<?php\nnamespace App\\Models;\nuse Illuminate\\Http\\Request;\nclass Cart {}\n',
            'site/app/Models/Item.php': '<?php\nnamespace App\\Models;\nclass Item {}\n',
            'site/app/helpers.php': '<?php\nfunction money() {}\n',
            # Dart: package imports resolve through pubspec.yaml.
            'mobile/pubspec.yaml': 'name: mobile\n',
            'mobile/lib/main.dart': "import 'package:mobile/src/feed.dart';\nimport 'package:flutter/material.dart';\n"
                                    "import 'dart:async';\npart 'main.g.dart';\n",
            'mobile/lib/src/feed.dart': "import '../store.dart';\nimport 'package:flutter/material.dart';\n",
            'mobile/lib/store.dart': '',
            'mobile/lib/main.g.dart': "part of 'main.dart';\n",
            # Ruby: Rails loads constants by name, so there is nothing to require.
            'rails/app/controllers/carts_controller.rb': 'class CartsController < ApplicationController\n  def show\n'
                                                         '    Basket.find(1)  # Ledger is only in a comment\n  end\nend\n',
            'rails/app/controllers/application_controller.rb': 'module Admin\nend\nclass ApplicationController\nend\n',
            'rails/app/models/basket.rb': "require_relative 'ledger'\nmodule Admin\nend\nclass Basket\nend\n",
            'rails/app/models/ledger.rb': 'class Ledger\nend\n',
        })
        result, edges = project.scan()
        self.assertEqual({a: sorted(b) for a, b in edges.items() if b}, {
            'Shop/Orders/OrderService.cs': ['Shop/Data/OrderStore.cs'],
            'Shop/Data/Part.One.cs': ['Shop/Data/OrderStore.cs'],
            'site/app/Http/CartController.php': ['site/app/Models/Cart.php', 'site/app/Models/Item.php', 'site/app/helpers.php'],
            'mobile/lib/main.dart': ['mobile/lib/src/feed.dart'],
            'mobile/lib/src/feed.dart': ['mobile/lib/store.dart'],
            'rails/app/controllers/carts_controller.rb': ['rails/app/controllers/application_controller.rb',
                                                          'rails/app/models/basket.rb'],
            'rails/app/models/basket.rb': ['rails/app/models/ledger.rb'],
        })
        self.assertEqual({e['package'] for e in result['externals']}, {'Microsoft.EntityFrameworkCore', 'Illuminate', 'flutter'})
        self.assertEqual(sum('inferred from type names' in c for c in result['caveats']), 2)   # C# and Ruby
        self.assertFalse(any('No import parser' in c for c in result['caveats']))

    def test_tests_vendored_and_generated_files_stay_out_of_the_graph(self):
        project = Project(self).write({
            'core/a.py': 'import b\n',
            'core/b.py': '',
            'tests/test_a.py': 'from core import a\n',
            'core/a_test.py': 'import a\n',
            'node_modules/x/index.js': "require('./y')\n",
            'web/api.generated.ts': "import './client'\n",
            'web/client.ts': '',
        })
        result, edges = project.scan()
        self.assertEqual(sorted(edges), ['core/a.py', 'core/b.py', 'web/client.ts'])
        self.assertEqual(result['tests']['files'], 2)
        self.assertEqual(result['scoreboard']['source_files'], 3)


class StructureTests(unittest.TestCase):
    def layered(self):
        return Project(self).write({
            'app/core/rules.py': 'from app.ui import widgets\n',     # the core reaching up into the UI
            'app/core/model.py': '',
            'app/ui/widgets.py': 'from app.core import model\nfrom app.core import rules\n',
            'app/ui/screen.py': 'from app.core import rules\nfrom app.ui import widgets\n',
            'app/db/store.py': 'from app.core import model\n',
            'app/main.py': 'from app.ui import screen\nfrom app.db import store\n',
        })

    def test_components_cycles_and_instability(self):
        result, _ = self.layered().scan(depth=2)
        by_name = {c['name']: c for c in result['components']}
        self.assertEqual(sorted(by_name), ['app/', 'app/core/', 'app/db/', 'app/ui/'])
        core = by_name['app/core/']
        self.assertEqual((core['fan_in'], core['fan_out']), (3, 1))   # widgets, screen, store -> core; core -> widgets
        self.assertEqual(core['instability'], 0.25)
        self.assertEqual(by_name['app/']['instability'], 1.0)
        self.assertEqual([c['components'] for c in result['component_cycles']], [['app/core/', 'app/ui/']])
        lightest = result['component_cycles'][0]['edges'][0]
        self.assertEqual((lightest['from'], lightest['to'], lightest['imports']), ('app/core/', 'app/ui/', 1))
        self.assertEqual(result['file_cycles'], [['app/core/rules.py', 'app/ui/widgets.py']])
        wrong = result['wrong_way'][0]
        self.assertEqual((wrong['from'], wrong['to']), ('app/core/', 'app/ui/'))
        self.assertEqual(result['scoreboard']['component_cycles'], 1)

    def test_big_folders_are_split_into_components_and_small_ones_kept_whole(self):
        files = {f'apps/{app}/{name}.py': 'x = 1\n' * 10 for app in ('admin', 'api', 'jobs', 'web') for name in 'ab'}
        files.update({'lib/dates.py': 'x = 1\n' * 5, 'lib/text/slug.py': 'x = 1\n' * 5, 'setup.py': 'x = 1\n'})
        project = Project(self).write(files)
        names = lambda result: [c['name'] for c in result['components']]
        self.assertEqual(names(project.scan()[0]), ['./', 'apps/admin/', 'apps/api/', 'apps/jobs/', 'apps/web/', 'lib/'])
        self.assertEqual(names(project.scan(depth=1)[0]), ['./', 'apps/', 'lib/'])
        self.assertIn('folders 1 deep', scanner.render(project.scan(depth=1)[0]))

    def test_exposure_is_measured_only_where_files_work_as_one_unit(self):
        project = Project(self).write({
            'engine/front.py': 'from engine import parse\nfrom engine import plan\n',
            'engine/parse.py': 'from engine import tokens\n',
            'engine/plan.py': 'from engine import tokens\n',
            'engine/tokens.py': '',
            'engine/cache.py': '',
            'lib/dates.py': '', 'lib/money.py': '', 'lib/slug.py': '', 'lib/retry.py': '',
            'cli/run.py': 'from engine import front\nfrom lib import dates\nfrom lib import money\n',
        })
        result, _ = project.scan()
        by_name = {c['name']: c for c in result['components']}
        self.assertEqual(by_name['engine/']['exposure'], 0.2)     # one front door out of five files
        self.assertEqual(by_name['engine/']['front_doors'], ['engine/front.py'])
        self.assertIsNone(by_name['lib/']['exposure'])            # independent modules: no door to measure
        self.assertEqual(result['scoreboard']['avg_exposure_pct'], 20)

    def test_thin_and_wide_files(self):
        wide = ''.join(f'export const v{i} = {i}\n' for i in range(11)) + 'export { a, b } from "./real"\n'
        project = Project(self).write({
            'lib/real.ts': 'export const a = 1\nexport const b = 2\n',
            'lib/wrapper.ts': "import { a } from './real'\nexport function get() { return a }\n",
            'lib/user.ts': "import { get } from './wrapper'\n",
            'lib/everything.ts': wide,
        })
        result, _ = project.scan()
        self.assertEqual([(t['file'], t['wraps'], t['used_by']) for t in result['thin']],
                         [('lib/wrapper.ts', 'lib/real.ts', 1)])
        self.assertEqual([(w['file'], w['exports']) for w in result['wide']], [('lib/everything.ts', 13)])

    def test_rules(self):
        result, edges = self.layered().scan(depth=2)
        rules = '# the core knows nothing of the edges\napp/core/ !-> app/ui/**\napp/core/** !-> app/db/\nno-cycles\nnonsense\n'
        broken = scanner.check_rules(rules, result, edges)
        self.assertEqual(broken, [
            'app/core/ !-> app/ui/**: app/core/rules.py imports app/ui/widgets.py',
            'no-cycles: app/core/ <-> app/ui/',
            'line 5: cannot read rule "nonsense"',
        ])


@unittest.skipUnless(GIT, 'git is not installed')
class HistoryTests(unittest.TestCase):
    def project(self):
        project = Project(self, use_git=True)
        project.commit({'api/routes.py': 'FIELDS = 1\n', 'web/form.js': 'const fields = 1\n',
                        'api/db.py': 'import routes\n', 'docs/notes.md': 'hello\n'})
        for n in range(2, 5):   # the same knowledge edited in two places, three more times
            project.commit({'api/routes.py': f'FIELDS = {n}\n', 'web/form.js': f'const fields = {n}\n'}, f'Fix field {n}')
        project.commit({'api/db.py': 'import routes\nX = 1\n', 'api/routes.py': 'FIELDS = 5\n'})
        project.commit({f'bulk/f{i}.py': '' for i in range(40)}, 'Import everything')
        project.commit({'api/routes.py': 'FIELDS = 6\n', 'web/form.js': 'const fields = 6\n',
                        'jobs/sync.py': 'x = 1\n', 'tests/test_routes.py': 'import routes\n'})
        return project

    def test_hotspots_spread_and_hidden_coupling(self):
        result, _ = self.project().scan()
        self.assertEqual(result['history'], {'commits': 6, 'all_commits': 7, 'oversized_skipped': 1, 'shallow': False})
        self.assertIn('7 commits since 12 months ago, 6 of them changing source (1 bulk commits left out)',
                      scanner.render(result))
        top = result['hotspots'][0]
        self.assertEqual((top['file'], top['commits'], top['fixes']), ('api/routes.py', 6, 3))
        self.assertEqual(result['spread'], {'one': 1, 'two': 4, 'three_plus': 1})
        self.assertEqual(result['scoreboard']['changes_touching_3plus_components_pct'], 17)
        pair = result['couplings'][0]
        self.assertEqual((pair['a'], pair['b'], pair['shared'], pair['hidden'], pair['cross']),
                         ('api/routes.py', 'web/form.js', 5, True, True))
        self.assertEqual(result['scoreboard']['hidden_couplings'], 1)
        self.assertNotIn('tests/test_routes.py', json.dumps(result['couplings']))

    def test_command_line_baseline_json_and_check(self):
        project = self.project()
        first, rules = Path(project.root, 'first.json'), Path(project.root, 'rules.txt')

        def run(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = scanner.main([project.root, *args])
            return code, out.getvalue()

        code, text = run('--json', str(first))
        self.assertEqual(code, 0)
        self.assertIn('## Hotspots', text)
        self.assertIn('api/routes.py  +  web/form.js', text)
        self.assertEqual(json.loads(first.read_text())['scoreboard']['hidden_couplings'], 1)

        project.commit({'api/db.py': 'import routes\nimport web_bridge\n', 'api/web_bridge.py': ''})
        rules.write_text('api/** !-> api/web_bridge.py\n', encoding='utf-8')
        broken = 'BROKEN api/** !-> api/web_bridge.py: api/db.py imports api/web_bridge.py\n'
        code, text = run('--baseline', str(first), '--rules', str(rules))
        self.assertEqual(code, 0)
        self.assertIn('## Rules\n\nThe rules this project agreed to hold.\n\n- ' + broken, text)
        self.assertRegex(text, r'\n\s*45\s+44\s+up\s+Source files')
        self.assertRegex(text, r'\n\s*1\s+-\s+Broken rules')
        self.assertEqual(run('--rules', str(rules), '--check'), (1, broken))   # a hook gets the answer alone
        rules.write_text('web/ !-> api/\n', encoding='utf-8')
        self.assertEqual(run('--rules', str(rules), '--check'), (0, 'All architecture rules hold.\n'))
        self.assertIn('## Rules\n\nAll rules hold.\n', run('--rules', str(rules))[1])

    def test_a_moved_file_keeps_its_history(self):
        project = Project(self, use_git=True)
        body = ''.join(f'line {i}\n' for i in range(30))
        project.commit({'old/place/engine.py': body, 'old/other.py': 'x = 1\n'})
        project.commit({'old/place/engine.py': body + 'two = 2\n'}, 'Fix the engine')
        project.git('mv', 'old', 'new')
        project.git('commit', '-q', '-m', 'Move everything')
        project.commit({'new/place/engine.py': body + 'two = 2\nthree = 3\n'})
        result, _ = project.scan()
        self.assertEqual([(h['file'], h['commits'], h['fixes']) for h in result['hotspots']],
                         [('new/place/engine.py', 4, 1), ('new/other.py', 2, 0)])

    def test_settings_files_count_when_looking_at_what_changes_together(self):
        project = Project(self, use_git=True)
        for n in range(3):   # a new site means a line of code and a line of settings, every time
            project.commit({'worker/sites.ts': f'export const sites = {n}\n', 'deploy/sites.json': f'[{n}]\n',
                            'package-lock.json': f'{{"n": {n}}}\n'})
        result, _ = project.scan()
        self.assertEqual([(c['a'], c['b'], c['shared'], c['config']) for c in result['couplings']],
                         [('deploy/sites.json', 'worker/sites.ts', 3, True)])
        self.assertEqual(result['scoreboard']['hidden_couplings'], 0)   # the scoreboard counts code pairs only
        self.assertRegex(scanner.render(result), r'3\s+1\.0\s+config\s+cross\s+deploy/sites\.json  \+  worker/sites\.ts')

    def test_a_folder_outside_git_still_scans(self):
        project = Project(self).write({'a.py': 'import b\n', 'b.py': ''})
        result, _ = project.scan()
        self.assertIsNone(result['history'])
        self.assertIn('no git history', scanner.render(result))

    def test_problems_are_explained_not_thrown(self):
        project = Project(self).write({'notes.txt': 'not code\n', 'old.json': 'not json'})
        self.assertIn('No source files found here', scanner.render(project.scan()[0]))

        def fails(*args):
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
                scanner.main([project.root, *args])
            return stop.exception.code, err.getvalue()

        self.assertEqual(fails('--check')[0], 2)
        code, message = fails('--rules', str(Path(project.root, 'missing.txt')))
        self.assertEqual(code, 2)
        self.assertIn('cannot read the rules file', message)
        self.assertIn('is not JSON', fails('--baseline', str(Path(project.root, 'old.json')))[1])
        saved = Path(project.root, 'docs', 'arch', 'today', 'scan.json')   # the folder is made when it is missing
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scanner.main([project.root, '--json', str(saved)]), 0)
        self.assertEqual(json.loads(saved.read_text())['scoreboard']['source_files'], 0)


if __name__ == '__main__':
    unittest.main()
