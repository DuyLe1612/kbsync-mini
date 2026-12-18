"""Ask OptiBot a question from the terminal.

    python scripts/ask.py "How do I add a YouTube video?"
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openai import OpenAI  # noqa: E402

from kbsync.assistant import ask  # noqa: E402
from kbsync.config import load_settings  # noqa: E402
from kbsync.vector_store import resolve_vector_store  # noqa: E402


def main() -> int:
    question = " ".join(sys.argv[1:]) or "How do I add a YouTube video?"
    s = load_settings()
    if not s.openai_api_key:
        print("OPENAI_API_KEY is not set", file=sys.stderr)
        return 1
    client = OpenAI(api_key=s.openai_api_key)
    vs_id = resolve_vector_store(client, s.vector_store_id, s.vector_store_name, create=False)
    if vs_id is None:
        print(f"vector store {s.vector_store_name!r} not found; run main.py first", file=sys.stderr)
        return 1
    ans = ask(client, s.model, vs_id, question)
    print(f"Q: {question}\n")
    print(ans.text)
    if ans.cited_urls:
        print("\n[file_search citations]")
        for url in ans.cited_urls:
            print(f"  - {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
