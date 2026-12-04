"""Read-only GitHub PR closure snapshot; does not certify preservation or close PRs."""
import json
import os
from pathlib import Path
import sys
import urllib.request
import urllib.parse
import urllib.error

ROOT = Path(__file__).resolve().parent
POLICY = json.loads((ROOT / "policy.json").read_text(encoding="utf-8"))

def get(path):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Set a read-only GitHub token in GH_TOKEN or GITHUB_TOKEN")
    url = "https://api.github.com/repos/" + POLICY["repository"] + "/" + path
    req = urllib.request.Request(url, headers={"Authorization":"Bearer " + token,
        "Accept":"application/vnd.github+json", "X-GitHub-Api-Version":"2022-11-28",
        "User-Agent":"techquest-pr-closure-audit"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def evaluate(candidate, successor, comparison, children, branch_present):
    warnings = []
    if not branch_present:
        warnings.append("SOURCE_BRANCH_MISSING")
    if comparison.get("behind_by") != 0:
        warnings.append("FILE_LEVEL_REVIEW_REQUIRED")
    if candidate.get("merged"):
        warnings.append("MERGED_NOT_CLOSED_WITHOUT_MERGE")
    if candidate["state"] == "closed" and not candidate.get("merged"):
        warnings.append("CLOSED_REVIEW_LEDGER_NOT_AUTOMATICALLY_CERTIFIED")
    if children:
        warnings.append("RETAIN_BRANCH_ACTIVE_CHILDREN")
    return {"pr":candidate["number"],"state":candidate["state"],
        "merged":candidate.get("merged",False),
        "head":candidate["head"]["sha"],"base":candidate["base"]["ref"],
        "successor":successor["number"],"successor_head":successor["head"]["sha"],
        "comparison":comparison.get("status"),"behind":comparison.get("behind_by"),
        "active_children":children,"source_branch_present":branch_present,
        "warnings":warnings,"safe_to_close_automatically":False}

def main():
    all_open = []
    for page in range(1, 21):
        batch = get("pulls?state=open&per_page=100&page=" + str(page))
        all_open.extend(batch)
        if len(batch) < 100:
            break
    else:
        raise RuntimeError("PR pagination limit reached; audit incomplete")
    # Only read the excluded PR numbers from policy, never request their details.
    excluded = set(POLICY["scope_exclusions"])
    all_open = [p for p in all_open if p["number"] not in excluded]
    cache = {}
    def pr(n):
        if n in excluded:
            raise RuntimeError("Excluded PR")
        if n not in cache:
            cache[n] = get("pulls/" + str(n))
        return cache[n]
    records = []
    for row in POLICY["candidates"]:
        c, s = pr(row["pr"]), pr(row["successor"])
        comparison = get("compare/" + c["head"]["sha"] + "..." + s["head"]["sha"])
        children = [p["number"] for p in all_open if p["base"]["ref"] == c["head"]["ref"]]
        try:
            get("branches/" + urllib.parse.quote(c["head"]["ref"],safe=""))
            present = True
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            present = False
        rec = evaluate(c,s,comparison,children,present)
        rec["reason"] = row["reason"]
        records.append(rec)
    active = [{"pr":n,"state":pr(n)["state"],"merged":pr(n).get("merged",False)} for n in POLICY["keep_open"]]
    print(json.dumps({"mode":"READ_ONLY_NOT_CLOSURE_CERTIFICATION","candidates":records,
        "protected_active":active,"excluded":sorted(excluded)},indent=2))
    return 1 if any(not x["source_branch_present"] or x["merged"] for x in records) or any(x["state"]!="open" for x in active) else 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, urllib.error.URLError, ValueError, KeyError) as e:
        print("AUDIT INCOMPLETE:",type(e).__name__,file=sys.stderr)
        sys.exit(2)
