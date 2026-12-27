import os
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))


class EntryTest(unittest.TestCase):
    def test_png_gate_and_determinism(self):
        with tempfile.TemporaryDirectory() as out:
            env = dict(os.environ, MAKEFUN_OUTPUT_DIR=out)
            command = [sys.executable, "-I", "-S", os.path.join(ROOT, "main.py")]
            subprocess.run(command, check=True, env=env, capture_output=True, timeout=60)
            path = os.path.join(out, "entry.png")
            with open(path, "rb") as handle:
                first = handle.read()
            self.assertEqual(first[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", first[16:24]), (1024, 1024))
            self.assertEqual(first[-8:-4], b"IEND")
            self.assertLessEqual(len(first), 1_048_576)
            subprocess.run(command, check=True, env=env, capture_output=True, timeout=60)
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), first)


if __name__ == "__main__":
    unittest.main()
