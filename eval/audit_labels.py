"""Mechanical audit of conversations.jsonl against kb/ and business_profile.json.

Prints every disagreement. Each one is a candidate label flaw to confirm by hand.

    python -m eval.audit_labels
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval.textcheck import numbers, script, supported  # noqa: E402

PHONE_OK = re.compile(r"^(9[78]\d{8}|01\d{7})$")


def main() -> int:
    recs = [json.loads(l) for l in (ROOT / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    kb = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "kb").glob("*.md"))}
    profile = json.loads((ROOT / "business_profile.json").read_text(encoding="utf-8"))
    findings = []

    ids = Counter(r["id"] for r in recs)
    findings += [(i, "schema", f"duplicate id x{n}") for i, n in ids.items() if n > 1]

    for r in recs:
        rid, ref = r["id"], r.get("reference_answer")
        # 1. every number in a reference answer must exist somewhere in kb/
        if ref:
            # strict: no derived totals, so a wrong price that happens to equal a sum still shows
            ok, missing = supported(ref, list(kb.values()), allow_derived=False)
            if not ok:
                findings.append((rid, "ref-number-not-in-kb(strict)", f"{sorted(missing)} in: {ref[:90]}"))
            # 1b. ...and in the docs the item itself cites
            cited = [kb[d] for d in r.get("kb_doc_ids", []) if d in kb]
            if cited:
                ok2, miss2 = supported(ref, cited)
                if not ok2 and ok:
                    findings.append((rid, "ref-number-not-in-cited-docs", f"{sorted(miss2)}"))
        # 2. answerable items need a cited doc
        if r.get("kb_answerable") is True and not r.get("kb_doc_ids"):
            findings.append((rid, "answerable-without-doc", f"reference: {ref}"))
        if r.get("kb_answerable") is False and ref:
            findings.append((rid, "unanswerable-with-reference", ref[:80]))
        # 3. expected lead fields must satisfy the profile's own rules
        exp = r["expected_lead_fields"]
        if exp.get("phone") and not PHONE_OK.match(exp["phone"]):
            findings.append((rid, "phone-violates-profile-rule", f"{exp['phone']} | msg: {r['message'][:70]}"))
        allowed = next(f["allowed_values"] for f in profile["lead_fields"] if f["key"] == "preferred_branch")
        if exp.get("preferred_branch") and exp["preferred_branch"] not in allowed:
            findings.append((rid, "branch-not-allowed", exp["preferred_branch"]))
        if exp.get("name") and exp["name"] not in r["message"] and not any(exp["name"] in t["text"] for t in r["history"]):
            findings.append((rid, "name-not-in-text", exp["name"]))
        # 4. expected reply script must match the customer's script
        want = {"en": "latin", "ne_latin": "latin", "ne_deva": "devanagari", "mixed": "either"}[r["lang_mode"]]
        if r["expected_reply_script"] != want:
            findings.append((rid, "script-label-mismatch", f"{r['lang_mode']} -> {r['expected_reply_script']}"))
        if ref and r["expected_reply_script"] != "either" and script(ref) != r["expected_reply_script"]:
            findings.append((rid, "reference-in-wrong-script", f"{script(ref)} vs {r['expected_reply_script']}"))

    print(f"{len(recs)} records, {len(kb)} kb docs\n")
    for rid, kind, detail in findings:
        print(f"{rid}  {kind:32s} {detail}")
    print("\nAlso review by hand: every reference next to its cited doc (python -m eval.audit_labels --side-by-side).")
    if "--side-by-side" in sys.argv:
        for r in recs:
            if r.get("reference_answer"):
                print(f"\n=== {r['id']} {r['kb_doc_ids']}\nQ: {r['message']}\nREF: {r['reference_answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
