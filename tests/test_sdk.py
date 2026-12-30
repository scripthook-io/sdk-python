# SPDX-License-Identifier: MIT
"""Run with: python -m unittest discover -s tests"""
import json
import os
import re
import subprocess
import sys
import unittest

PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(code, stdin=b"", env=None):
    """Run a snippet that has `import scripthook as sh`, with this stdin and env."""
    full_env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": PKG_DIR, **(env or {})}
    r = subprocess.run(
        [sys.executable, "-c", "import scripthook as sh\n" + code],
        input=stdin,
        capture_output=True,
        env=full_env,
    )
    return r.stdout.decode(), r.stderr.decode()


class OutputTest(unittest.TestCase):
    def test_strings_json_and_bytes(self):
        self.assertEqual(run("sh.output('hi')")[0], "hi\n")
        self.assertEqual(run("sh.output('hi\\n')")[0], "hi\n")
        self.assertEqual(run("sh.output({'doubled': 42})")[0], '{"doubled": 42}\n')
        self.assertEqual(run("sh.output(b'raw')")[0], "raw")

    def test_only_once(self):
        out, err = run("sh.output('first')\ntry:\n    sh.output('second')\nexcept RuntimeError as e:\n    sh.log(e)")
        self.assertEqual(out, "first\n")
        self.assertIn("only be called once", err)

    def test_a_call_that_raises_leaves_output_usable(self):
        code = (
            "for bad in (lambda: sh.output(b'x', status=200), lambda: sh.output({'s': {1, 2}})):\n"
            "    try:\n        bad()\n    except TypeError as e:\n        sh.log(e)\n"
            "sh.output('ok')"
        )
        out, err = run(code)
        self.assertEqual(out, "ok\n")
        self.assertIn("not bytes", err)
        self.assertIn("not JSON serializable", err)

    def test_envelope(self):
        out, _ = run("sh.output({'error': 'bad signature'}, status=400, headers={'x-reason': 'sig'})")
        self.assertEqual(
            json.loads(out),
            {"$scripthook": {"body": {"error": "bad signature"}, "status": 400, "headers": {"x-reason": "sig"}}},
        )
        out, err = run("try:\n    sh.output(b'x', status=200)\nexcept TypeError as e:\n    sh.log(e)")
        self.assertEqual(out, "")
        self.assertIn("not bytes", err)

    def test_large_output_is_written_in_full(self):
        out, _ = run("sh.output('x' * 300000)")
        self.assertEqual(len(out), 300001)

    def test_output_uses_the_fd_in_sh_stdout_fd(self):
        # On the platform, fd 1 points at stderr (so print() can't corrupt the output) and the
        # real stdout arrives in SH_STDOUT_FD. Here, hand it fd 2 and check output lands there.
        out, err = run("sh.output('ok')", env={"SH_STDOUT_FD": "2"})
        self.assertEqual((out, err), ("", "ok\n"))


class InputTest(unittest.TestCase):
    def test_input(self):
        self.assertEqual(run("sh.output(sh.input())", stdin=b'{"n":21}')[0], '{"n": 21}\n')
        self.assertEqual(run("sh.output(sh.input())")[0], "null\n")
        self.assertEqual(run("sh.output(sh.raw_input_bytes().hex())", stdin=b"ab")[0], "6162\n")


class LogTest(unittest.TestCase):
    def test_every_line_is_prefixed(self):
        out, err = run("sh.log('one\\ntwo')\nsh.warn('careful', 3)\nsh.error('boom')")
        self.assertEqual(out, "")
        lines = err.rstrip("\n").split("\n")
        self.assertEqual(len(lines), 4)
        for line, pattern in zip(lines, [r"LOG\] one", r"LOG\] two", r"WARN\] careful 3", r"ERROR\] boom"]):
            self.assertRegex(line, r"^\[\+\d+ms " + pattern + "$")


class TriggerTest(unittest.TestCase):
    def test_request_and_email(self):
        env = {
            "SH_REQUEST": json.dumps({"method": "POST", "headers": {"stripe-signature": "t=1,v1=x"}, "remote_ip": "203.0.113.7"}),
            "SH_EMAIL": json.dumps({"from": "jane@example.com", "spf": "pass", "dkim": [{"domain": "example.com", "result": "pass"}]}),
        }
        out, _ = run(
            "r, e = sh.request(), sh.email()\nsh.output([r['remote_ip'], r['headers']['stripe-signature'], e['spf']])",
            env=env,
        )
        self.assertEqual(json.loads(out), ["203.0.113.7", "t=1,v1=x", "pass"])
        self.assertEqual(run("sh.output([sh.request(), sh.email()])")[0], "[null, null]\n")
        self.assertEqual(run("sh.output(sh.request())", env={"SH_REQUEST": "{broken"})[0], "null\n")

    def test_version(self):
        self.assertRegex(run("sh.output(sh.__version__)")[0], r"^\d+\.\d+\.\d+\n$")


if __name__ == "__main__":
    unittest.main()
