"""Synthetic tests for fail-closed GitHub visibility checks."""
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent / "check_destination.sh"

class VisibilityTests(unittest.TestCase):
    def check(self, public="200", destination="404", dest="example/private", token="dummy"):
        with tempfile.TemporaryDirectory() as tmp:
            fake = pathlib.Path(tmp) / "curl"
            fake.write_text("""#!/usr/bin/env bash
for arg in "$@"; do url="$arg"; done
if [[ "$url" == */actions/checkout ]]; then
  printf '%s' "$CONTROL_STATUS"
else
  printf '%s' "$DEST_STATUS"
fi
""")
            fake.chmod(0o700)
            env = dict(os.environ, PATH=tmp+os.pathsep+os.environ["PATH"],
                       GITHUB_REPOSITORY="example/source", DEST_REPO=dest,
                       VISIBILITY_TOKEN=token, CONTROL_STATUS=public, DEST_STATUS=destination)
            return subprocess.run(["bash",str(SCRIPT)],env=env,capture_output=True,text=True)
    def test_private(self):
        self.assertEqual(self.check().returncode,0)
    def test_public(self):
        self.assertNotEqual(self.check(destination="200").returncode,0)
    def test_rate_limit(self):
        self.assertNotEqual(self.check(destination="403").returncode,0)
        self.assertNotEqual(self.check(destination="429").returncode,0)
    def test_untrusted_control(self):
        self.assertNotEqual(self.check(public="404").returncode,0)
    def test_missing_or_bad_destination(self):
        self.assertNotEqual(self.check(dest="example/source").returncode,0)
        self.assertNotEqual(self.check(dest="").returncode,0)
        self.assertNotEqual(self.check(token="").returncode,0)
if __name__ == "__main__":
    unittest.main()
