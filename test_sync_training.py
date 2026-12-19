import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from sync_training import collect, normalize, write_snapshot, output_path, SOURCE_ROOT

def activity(id, date, **kwargs):
    return {"activityId": id, "startTimeLocal": date + " 09:00:00",
            "activityType": {"typeKey": "running"}, **kwargs}

class ExportTests(unittest.TestCase):
    def test_window(self):
        a = activity(1, "2020-12-19", averageHR=135, latitude=35, activityName="private")
        b = activity(2, "2020-12-18", activityType={"typeKey": "tennis"})
        rows = collect(lambda s,l: [a,b,a,activity(3,"2020-08-01")],
                       dt.date(2020,12,19))
        self.assertEqual([r["activityId"] for r in rows], ["2","1"])
        self.assertEqual(rows[-1]["averageHR"],135)
        self.assertEqual(rows[0]["activity_type"],"tennis")
        self.assertNotIn("latitude",rows[-1])
        self.assertNotIn("activityName",rows[-1])
        self.assertIsNone(rows[0]["maxHR"])
    def test_pagination(self):
        batches = [[activity(i,"2020-12-19") for i in range(100)],
                   [activity(100,"2020-12-18")]]
        self.assertEqual(len(collect(lambda s,l: batches[s//100],dt.date(2020,12,19))),101)
    def test_bad_response(self):
        with self.assertRaises(ValueError):
            collect(lambda s,l: {},dt.date(2020,12,19))
    def test_repeated_page(self):
        with self.assertRaises(ValueError):
            collect(lambda s,l: [activity(i,"2020-12-19") for i in range(100)],dt.date(2020,12,19))
    def test_reject_public_checkout(self):
        with self.assertRaises(ValueError):
            output_path(SOURCE_ROOT / 'data' / 'activities.json')
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(output_path(Path(tmp)/'activities.json'), Path(tmp).resolve()/'activities.json')
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"data"/"activities.json"
            write_snapshot(path, {"activities":[]})
            self.assertEqual(json.loads(path.read_text()),{"activities":[]})
            with self.assertRaises(ValueError):
                write_snapshot(path, {"invalid":float("nan")})
            self.assertEqual(json.loads(path.read_text()),{"activities":[]})
if __name__ == "__main__":
    unittest.main()
