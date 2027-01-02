"""Regression tests for maintenance helpers. No live audit log is written."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

import record


class MemoryPath:
    def __init__(self, data, key=''):
        self.data = data
        self.key = key

    def __truediv__(self, part):
        return MemoryPath(self.data, self.key + ('/' if self.key else '') + part)

    def read_text(self, encoding='utf8'):
        if self.key not in self.data:
            raise FileNotFoundError(self.key)
        value = self.data[self.key]
        if isinstance(value, Exception):
            raise value
        return value


class RecordTests(unittest.TestCase):
    def test_source_boundaries_and_stable_ids(self):
        text = ("# Archive\n\n## Day 1\n\n### First\n"
                "- Source\n- \u6765\u6e90：[Link](https://example.org/a)\n"
                "#### Detail\nKeep this.\n\n## Day 2\n\n### Second\n"
                "- \u6765\u6e90：[Link](https://example.org/b)\nEnd.\n")
        with patch.object(record, 'read', return_value=text):
            result = record.cards()
        keys = ['S' + record.digest('https://example.org/a\nFirst'),
                'S' + record.digest('https://example.org/b\nSecond')]
        self.assertEqual(list(result), keys)
        self.assertIn('#### Detail', result[keys[0]])
        self.assertNotIn('Day 2', result[keys[0]])
        self.assertNotIn('Second', result[keys[0]])

    def test_reject_duplicate_source_url_even_with_new_heading(self):
        sample = ("### First\n- \u6765\u6e90：[a](https://example.org/a)\n"
                  "### Duplicate\n- \u6765\u6e90：[a](https://example.org/a#part)\n")
        with patch.object(record, 'read', return_value=sample):
            with self.assertRaisesRegex(ValueError, 'duplicate source URL'):
                record.cards()

    def test_distinct_query_urls_not_combined(self):
        sample = ("### First\n- \u6765\u6e90：[a](https://example.org/a?id=1)\n"
                  "### Second\n- \u6765\u6e90：[a](https://example.org/a?id=2)\n")
        with patch.object(record, 'read', return_value=sample):
            self.assertEqual(len(record.cards()), 2)

    def health(self, data):
        out = io.StringIO()
        with patch.object(record, 'ROOT', MemoryPath(data)), contextlib.redirect_stdout(out):
            record.health()
        return json.loads(out.getvalue())

    def test_missing_and_unavailable_log(self):
        data = {'SKILL.md': 'entry', 'core/style-principles.md': 'core'}
        result = self.health(data)
        self.assertEqual(result['log_status'], 'missing')
        self.assertIsNone(result['current_core_reads'])
        data['cases/style-reads.jsonl'] = PermissionError()
        result = self.health(data)
        self.assertEqual(result['log_status'], 'unavailable')
        self.assertIsNone(result['current_core_reads'])

    def test_version_and_timestamp_evidence(self):
        data = {'SKILL.md': 'entry', 'core/style-principles.md': 'core'}
        e, c = record.digest('entry'), record.digest('core')

        def line(event, core=c, stamp='2027-01-01T12:00:00+00:00'):
            return json.dumps(dict(event=event, entry=e, core=core, time=stamp))

        data['cases/style-reads.jsonl'] = '\n'.join([
            line('core_read'), line('core_read', stamp='2027-01-01T20:01:00+08:00'),
            line('core_read', core='old'), line('extra_reference'),
            '{invalid', line('core_read', stamp='not a timestamp')
        ])
        result = self.health(data)
        self.assertEqual(result['log_status'], 'available')
        self.assertEqual(result['current_core_reads'], 2)
        self.assertEqual(result['other_core_reads'], 1)
        self.assertEqual(result['malformed_rows'], 2)
        self.assertEqual(result['last_current_core_read'], '2027-01-01T12:01:00+00:00')


if __name__ == '__main__':
    unittest.main()
