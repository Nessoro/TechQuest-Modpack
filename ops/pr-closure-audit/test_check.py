import unittest
from check import evaluate

def pr(n,state="open",merged=False):
    return {"number":n,"state":state,"merged":merged,"head":{"sha":str(n)},"base":{"ref":"base"}}

class AuditTest(unittest.TestCase):
    def test_ancestor_not_auto_certified(self):
        result=evaluate(pr(75),pr(77),{"status":"ahead","behind_by":0},[73],True)
        self.assertFalse(result["safe_to_close_automatically"])
        self.assertIn("RETAIN_BRANCH_ACTIVE_CHILDREN",result["warnings"])
    def test_diverged_closed_missing_branch(self):
        result=evaluate(pr(76,"closed"),pr(77),{"status":"diverged","behind_by":1},[],False)
        self.assertIn("FILE_LEVEL_REVIEW_REQUIRED",result["warnings"])
        self.assertIn("SOURCE_BRANCH_MISSING",result["warnings"])
        self.assertIn("CLOSED_REVIEW_LEDGER_NOT_AUTOMATICALLY_CERTIFIED",result["warnings"])
    def test_merge_not_safe_closure(self):
        result=evaluate(pr(75,"closed",True),pr(77),{"status":"ahead","behind_by":0},[],True)
        self.assertIn("MERGED_NOT_CLOSED_WITHOUT_MERGE",result["warnings"])

if __name__=="__main__":
    unittest.main()
