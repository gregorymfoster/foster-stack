"""Hold the stack to its shape: every skill follows the Agent Skills format, the router names exactly
the base skills that exist, each state file's format lives in one skill, every link resolves, and
nothing is written for one person or one agent."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / 'skills'
ROUTER = SKILLS / 'foster-stack'
ALLOWED_KEYS = {'name', 'description', 'license', 'compatibility', 'metadata', 'allowed-tools', 'disable-model-invocation'}
AGENT_TOOLS = r'\b(TodoWrite|AskUserQuestion|ExitPlanMode|apply_patch|Task tool|mcp__\w+)\b'


def skill_dirs():
    return sorted(p for p in SKILLS.iterdir() if p.is_dir())


def split(path):
    text = path.read_text(encoding='utf-8')
    front, body = text.split('---\n', 2)[1:]
    return front, body


def field(front, name):
    found = re.search(r'^%s:[ \t]*(.+)$' % name, front, re.M)
    return found.group(1).strip() if found else ''


def markdown_files():
    return sorted(SKILLS.rglob('*.md')) + [ROOT / 'README.md', ROOT / 'AGENTS.md'] + sorted((ROOT / 'docs').rglob('*.md'))


class SkillFormatTests(unittest.TestCase):
    def test_every_skill_follows_the_specification(self):
        for skill in skill_dirs():
            with self.subTest(skill=skill.name):
                front, body = split(skill / 'SKILL.md')
                name, description = field(front, 'name'), field(front, 'description')
                self.assertEqual(name, skill.name)
                self.assertRegex(name, r'^foster-[a-z0-9]+(-[a-z0-9]+)*$')
                self.assertTrue(0 < len(description) <= 1024)
                self.assertNotRegex(description, r'[<>]')
                self.assertNotRegex(description, r'\b(I|we|you|your)\b')
                self.assertIn('Use when', description)
                self.assertTrue(0 < len(field(front, 'compatibility')) <= 500)
                self.assertLessEqual(set(re.findall(r'^([\w-]+):', front, re.M)), ALLOWED_KEYS)
                self.assertLess(len(body.splitlines()), 500)

    def test_nothing_is_written_for_one_person_or_one_agent(self):
        author = json.loads((ROOT / 'plugin.json').read_text(encoding='utf-8'))['author']['name'].split(' ')[0]
        for doc in sorted(SKILLS.rglob('*.md')):
            with self.subTest(doc=str(doc.relative_to(ROOT))):
                text = doc.read_text(encoding='utf-8')
                self.assertNotRegex(text, r'\b%s\b' % re.escape(author))
                self.assertNotRegex(text, AGENT_TOOLS)


class LinkTests(unittest.TestCase):
    def test_every_relative_link_resolves(self):
        for doc in markdown_files():
            for target in re.findall(r'\]\((?!https?:|#)([^)#\s]+)', doc.read_text(encoding='utf-8')):
                with self.subTest(doc=str(doc.relative_to(ROOT)), target=target):
                    self.assertTrue((doc.parent / target).exists())


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.body = split(ROUTER / 'SKILL.md')[1]

    def test_router_lists_every_base_skill_and_only_real_ones(self):
        on_disk = {p.name for p in skill_dirs()} - {ROUTER.name}
        section = self.body.split('## Base skills', 1)[1].split('\n## ', 1)[0]
        listed = set(re.findall(r'\*\*(foster-[a-z0-9-]+)\*\*', section))
        self.assertEqual(listed, on_disk)

    def test_skills_call_only_skills_that_exist(self):
        skills = {p.name for p in skill_dirs()}
        for doc in sorted(SKILLS.rglob('*.md')):
            for name in re.findall(r'\*\*(foster-[a-z0-9-]+)\*\*', doc.read_text(encoding='utf-8')):
                with self.subTest(doc=str(doc.relative_to(ROOT)), skill=name):
                    self.assertIn(name, skills)

    def test_every_state_file_has_one_skill_that_keeps_its_format(self):
        state = (ROUTER / 'references' / 'state.md').read_text(encoding='utf-8')
        rows = re.findall(r'^\| `([a-z]+\.md)` \|.*\[(foster-[a-z0-9-]+)\]', state, re.M)
        self.assertEqual(len(rows), 3)
        for filename, owner in rows:
            with self.subTest(file=filename):
                owners = [s.name for s in skill_dirs()
                          if 'Format of `docs/foster/%s`' % filename in (s / 'SKILL.md').read_text(encoding='utf-8')]
                self.assertEqual(owners, [owner])

    def test_every_spawned_agent_gets_the_worker_rules(self):
        self.assertTrue((ROUTER / 'worker.md').is_file())
        self.assertIn('Read <path>/worker.md before anything else.', self.body)
        self.assertIn('Read <path>/worker.md before anything else.', (ROUTER / 'worker.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
