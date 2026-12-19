import datetime as dt
import unittest
from sync_health import collect_health, hrv, sleep, resting_heart_rate, recovery, error_status

TODAY = dt.date(2020, 1, 20)
def fake(path, params):
    if "hrv-service" in path:
        return {"hrvSummary": {"lastNightAvg": 42, "weeklyAvg": 43, "status":"BALANCED", "userProfilePK": 123}}
    if "dailySleepData" in path:
        return {"dailySleepDTO":{"sleepTimeSeconds": 25000, "sleepScores":{"overall":{"value":83}}, "userNote":"private"}}
    if "dailyHeartRate" in path:
        return {"restingHeartRate":50, "displayName":"private"}
    return [{"recoveryTime":120, "timestamp":"2020-01-20T09:00:00Z", "score":70, "deviceId":123}]

class HealthTests(unittest.TestCase):
    def test_initial_and_privacy(self):
        data = collect_health(fake,"private",TODAY)
        self.assertEqual(len(data["days"]),7)
        row = data["days"][-1]
        self.assertEqual(row["hrv"]["overnight_avg_ms"],42)
        self.assertEqual(row["sleep"]["score"],83)
        self.assertEqual(row["resting_heart_rate"]["bpm"],50)
        self.assertEqual(row["recovery"]["recovery_minutes"],120)
        self.assertNotIn("userProfilePK",str(data))
        self.assertNotIn("deviceId",str(data))
        self.assertNotIn("userNote",str(data))
        self.assertNotIn("private",str(data))
    def test_missing_keeps_previous(self):
        old = collect_health(fake,"private",TODAY)
        new = collect_health(lambda p,q: {}, "private", TODAY, old)
        self.assertEqual(new["days"][-1]["sleep"]["score"],83)
        self.assertEqual(new["days"][-1]["status"]["sleep"],"no_data")
    def test_recovery_latest_and_zero(self):
        values = [{"recoveryTime":300,"timestamp":"2020-01-20T01:00:00Z"},
                  {"recoveryTime":120,"recoveryTimeChangePhrase":"REACHED_ZERO","timestamp":"2020-01-20T02:00:00Z"}]
        result = recovery(values,"2020-01-20")
        self.assertEqual(result["recovery_minutes"],0)
        self.assertEqual(result["reported_minutes"],120)
    def test_rate_limit(self):
        class Response:
            status_code=429
        class Error(Exception):
            response=Response()
        calls=[]
        def fail(p,q):
            calls.append(p)
            raise Error("private")
        result=collect_health(fail,"private",TODAY)
        self.assertEqual(len(calls),1)
        self.assertEqual(result["days"][-1]["status"]["sleep"],"rate_limited")
        self.assertIsNone(result["days"][-1]["sleep"])
    def test_date_window(self):
        old={"schema_version":2,"days":[{"date":"2019-01-01"},{"date":"2020-01-15"}]}
        result=collect_health(fake,"private",TODAY,old)
        self.assertEqual([r["date"] for r in result["days"]],["2020-01-15","2020-01-18","2020-01-19","2020-01-20"])
    def test_sleep_rhr_fallback(self):
        def fallback(p,q):
            if "dailyHeartRate" in p:
                return {}
            if "dailySleepData" in p:
                return {"restingHeartRate":51,"dailySleepDTO":{"sleepTimeSeconds":24000}}
            return fake(p,q)
        r=collect_health(fallback,"private",TODAY)["days"][-1]
        self.assertEqual(r["resting_heart_rate"]["bpm"],51)
        self.assertEqual(r["resting_heart_rate"]["source"],"daily_sleep")
    def test_no_false_zero(self):
        self.assertIsNone(hrv({})["overnight_avg_ms"])
        self.assertIsNone(sleep({})["score"])
        self.assertIsNone(resting_heart_rate({})["bpm"])
        self.assertEqual(recovery([],"2020-01-20"),{})
if __name__ == "__main__":
    unittest.main()
