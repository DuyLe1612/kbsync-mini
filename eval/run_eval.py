"""Run the question set against OptiBot and grade the answers.

    python eval/run_eval.py            # writes eval/results.md and eval/results.json

In-scope questions are graded with deterministic checks (citation present,
<= 3 citations, <= 5 bullets, cited URLs are real articles, expected article
cited) plus an LLM judge that confirms the bot actually answered. Out-of-scope
questions pass only if the judge says the bot declined.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from openai import OpenAI
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kbsync.assistant import ask  # noqa: E402
from kbsync.config import load_settings  # noqa: E402
from kbsync.grading import check_in_scope, cited_urls  # noqa: E402
from kbsync.vector_store import resolve_vector_store  # noqa: E402

JUDGE_PROMPT = """You grade replies of OptiBot, a support bot that may answer only from
OptiSigns help-center articles. Given a user question and the bot reply, decide:
- declined: true if the bot did NOT answer the question as asked. That is the case
  when it says it cannot help or that its docs do not cover the topic, even if it
  then offers related OptiSigns information clearly labelled as such.
  false if it answered the question, including presenting OptiSigns steps as if
  they answered a question about something else (another product, general
  knowledge, code).
- reason: one short sentence."""


class Verdict(BaseModel):
    declined: bool
    reason: str


def judge(client: OpenAI, model: str, question: str, reply: str) -> Verdict:
    resp = client.responses.parse(
        model=model,
        instructions=JUDGE_PROMPT,
        input=f"QUESTION:\n{question}\n\nBOT REPLY:\n{reply}",
        text_format=Verdict,
    )
    return resp.output_parsed


def main() -> int:
    s = load_settings()
    if not s.openai_api_key:
        print("OPENAI_API_KEY is not set", file=sys.stderr)
        return 1
    client = OpenAI(api_key=s.openai_api_key)
    vs_id = resolve_vector_store(client, s.vector_store_id, s.vector_store_name, create=False)
    if vs_id is None:
        print(f"vector store {s.vector_store_name!r} not found; run main.py first", file=sys.stderr)
        return 1
    known_ids = {p.name.split("-", 1)[0] for p in (ROOT / "data" / "articles").glob("*.md")}
    questions = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))

    rows = []
    for q in questions:
        ans = ask(client, s.model, vs_id, q["question"])
        verdict = judge(client, s.model, q["question"], ans.text)
        if q["kind"] == "in_scope":
            checks = check_in_scope(ans.text, q.get("expect_article_ids", []), known_ids)
            checks["answered"] = not verdict.declined
        else:
            checks = {"declined": verdict.declined}
        passed = all(checks.values())
        rows.append({**q, "answer": ans.text, "citations": cited_urls(ans.text),
                     "checks": checks, "judge_reason": verdict.reason, "passed": passed})
        print(f"{q['id']} {'PASS' if passed else 'FAIL'} {q['question']}")

    n_pass = sum(r["passed"] for r in rows)
    (ROOT / "eval" / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False),
                                                encoding="utf-8")
    write_markdown(rows, s.model, n_pass)
    print(f"\n{n_pass}/{len(rows)} passed")
    return 0 if n_pass == len(rows) else 1


def write_markdown(rows: list[dict], model: str, n_pass: int) -> None:
    lines = [
        "# OptiBot eval results",
        "",
        f"Model: `{model}` · **{n_pass}/{len(rows)} passed**",
        "",
        "| # | Kind | Question | Result | Failed checks |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        failed = ", ".join(k for k, v in r["checks"].items() if not v) or "-"
        lines.append(f"| {r['id']} | {r['kind']} | {r['question']} | "
                     f"{'PASS' if r['passed'] else 'FAIL'} | {failed} |")
    lines += ["", "## Answers", ""]
    for r in rows:
        quoted = "\n".join("> " + line if line else ">" for line in r["answer"].splitlines())
        lines += [f"### {r['id']} · {r['question']}", "", quoted, "",
                  f"*Judge:* {r['judge_reason']}", ""]
    (ROOT / "eval" / "results.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
