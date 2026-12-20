import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from sync_needed import needs_sync

class FallbackTests(unittest.TestCase):
    def test_current_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            today=dt.date(2020,1,1)
            self.assertTrue(needs_sync(root,today))
            data=root/"data"
            data.mkdir()
            (data/"activities.json").write_text(json.dumps({"date":"2020-01-01"}))
            self.assertTrue(needs_sync(root,today))
            (data/"health.json").write_text(json.dumps({"date":"2020-01-01"}))
            self.assertFalse(needs_sync(root,today))
            (data/"health.json").write_text(json.dumps({"date":"2019-12-31"}))
            self.assertTrue(needs_sync(root,today))
            (data/"health.json").write_text("broken")
            self.assertTrue(needs_sync(root,today))
if __name__=="__main__":
    unittest.main()
