"""Task 7: evaluate the assistant on >= 20 hand-labelled requests. Owner: D.

1. Fill tests/eval_requests.json BY HAND before running anything (expected fields + expected behaviour).
2. python -m tasks.t7_eval  -> outputs/t7_evaluation.csv
"""
import json
import time

import pandas as pd

from common import llm
from common.config import ROOT, OUT_DIR
from tasks.t5_assistant import new_state, handle_message, extract_request, FIELDS


def main():
    cases = json.loads((ROOT / "tests" / "eval_requests.json").read_text())
    rows = []
    for c in cases:
        llm.CALL_LOG.clear()
        t0 = time.time()
        fields, intent, _ = extract_request([{"role": "user", "content": c["request"]}])
        reply, state, sources = handle_message(c["request"], new_state())
        elapsed = time.time() - t0
        exp = c["expected_fields"]
        matches = sum(str(fields.get(k)) == str(exp.get(k)) for k in FIELDS)
        rows.append({
            "id": c["id"], "request": c["request"],
            "fields_correct": matches, "fields_total": len(FIELDS),
            "expected_behaviour": c["expected_behaviour"],      # answer / follow_up / decline
            "actual_behaviour": "TODO(D): classify reply",
            "number_check_passed": "TODO(D)",
            "seconds": round(elapsed, 2),
            "api_calls": sum(1 for _, cached in llm.CALL_LOG if not cached),
            "llm_calls_total": len(llm.CALL_LOG),
        })
    pd.DataFrame(rows).to_csv(OUT_DIR / "t7_evaluation.csv", index=False)


if __name__ == "__main__":
    main()
