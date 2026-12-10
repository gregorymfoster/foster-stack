"""Hold the skill itself to a bar: the Agent Skills format (agentskills.io/specification), small
instructions with references one level deep, and nothing written for one person or one agent."""
import json
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TEXT = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
FRONT, BODY = TEXT.split('---\n', 2)[1:]
REFERENCES = sorted((SKILL / 'references').glob('*.md'))
DOCS = [SKILL / 'SKILL.md'] + REFERENCES


def field(name):
    found = re.search(r'^%s:[ \t]*(.+)$' % name, FRONT, re.M)
    return found.group(1).strip() if found else ''


class SkillFormatTests(unittest.TestCase):
    def test_frontmatter_follows_the_specification(self):
        name, description = field('name'), field('description')
        self.assertEqual(name, SKILL.name)                       # agents skip a skill whose name is not its folder's
        self.assertRegex(name, r'^[a-z0-9]+(-[a-z0-9]+)*$')
        self.assertLessEqual(len(name), 64)
        self.assertTrue(0 < len(description) <= 1024)
        self.assertNotRegex(description, r'[<>]')
        self.assertNotRegex(description, r'\b(I|we|you|your)\b')   # third person: it is read as part of a system prompt
        self.assertIn('Use when', description)                   # what it does and when to reach for it
        self.assertTrue(0 < len(field('compatibility')) <= 500)
        keys = set(re.findall(r'^([\w-]+):', FRONT, re.M))
        self.assertLessEqual(keys, {'name', 'description', 'license', 'compatibility', 'metadata', 'allowed-tools'})

    def test_instructions_are_small_and_every_link_resolves(self):
        self.assertLess(len(BODY.splitlines()), 500)
        for doc in DOCS:
            text = doc.read_text(encoding='utf-8')
            for target in re.findall(r'\]\((?!https?:)([^)#]+)', text):
                self.assertNotIn('\\', target)                   # forward slashes work everywhere
                self.assertTrue((doc.parent / target).is_file(), '%s links to %s' % (doc.name, target))
        for reference in REFERENCES:                             # one level deep: SKILL.md names every reference itself
            self.assertIn('references/' + reference.name, BODY)
            lines = reference.read_text(encoding='utf-8').splitlines()
            if len(lines) > 100:                                 # a long reference opens with its contents
                self.assertIn('Contents:', lines[:12], reference.name)
        self.assertIn('scripts/arch_scan.py', BODY)

    def test_nothing_is_written_for_one_person_or_one_agent(self):
        plugin = SKILL.parent.parent / 'plugin.json'
        author = json.loads(plugin.read_text(encoding='utf-8')).get('author', {}) if plugin.is_file() else {}
        first_name = (author.get('name') if isinstance(author, dict) else str(author) or '').split(' ')[0]
        for doc in DOCS + [SKILL / 'scripts' / 'arch_scan.py', SKILL / 'agents' / 'openai.yaml']:
            text = doc.read_text(encoding='utf-8')
            if first_name:
                self.assertNotRegex(text, r'\b%s\b' % re.escape(first_name), doc.name)
        # The steps name no agent's own tools, so any agent can follow them.
        self.assertNotRegex(BODY, r'\b(TodoWrite|AskUserQuestion|ExitPlanMode|apply_patch|mcp__\w+)\b')


if __name__ == '__main__':
    unittest.main()
