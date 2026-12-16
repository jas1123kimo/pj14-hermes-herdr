import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import main


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pj14 test ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def test_demo(self):
        self.assertEqual(main.run('demo', base=self.base)['status'], 'READY_FOR_REVIEW')

    def test_conflict(self):
        self.assertIn('DISAGREE', main.run('conflict', base=self.base)['error'])
        self.assertFalse(list(self.base.glob('*/candidate.h')))

    def fake(self, name, code):
        path = self.base/name
        path.write_text('#!/usr/bin/env python3\nimport sys, json, subprocess, shlex\n'+code)
        path.chmod(0o700)
        env = patch.dict(os.environ, PATH=str(self.base)+os.pathsep+os.environ['PATH'])
        env.start()
        self.addCleanup(env.stop)

    def test_cli_contract(self):
        self.fake('herdr', """
assert sys.argv[1]=='pane'
if sys.argv[2]=='split':
    print(json.dumps({'result':{'pane':{'pane_id':sys.argv[5]}}}))
else:
    assert sys.argv[2]=='run'
    subprocess.run(shlex.split(sys.argv[4]),check=True)
""")
        self.fake('hermes', """
assert sys.argv[1]=='-z'
a,b=(63,201) if sys.argv[2].startswith('Calculate') else (1250,4010)
print(json.dumps(dict(program=a,erase=b)))
""")
        self.assertEqual(main.run('live', True, self.base)['status'], 'READY_FOR_REVIEW')

    def test_invalid(self):
        self.fake('hermes', "print('invalid')")
        self.assertEqual(main.run('live', base=self.base)['status'], 'HOLD')

    def test_both_wrong(self):
        self.fake('hermes', "print(json.dumps(dict(program=1,erase=1)))")
        self.assertIn('FAIL', main.run('live', base=self.base)['diagnostic'])
        self.assertFalse(list(self.base.glob('*/candidate.h')))
