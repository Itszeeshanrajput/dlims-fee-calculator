#!/usr/bin/env python3
"""Runs js_parity_test.js with node if available (skips gracefully)."""
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class TestJSParity(unittest.TestCase):
    def test_js_golden_parity(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        proc = subprocess.run([node, os.path.join(HERE, "js_parity_test.js")],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
