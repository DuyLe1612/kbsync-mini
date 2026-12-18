"""OptiBot: the verbatim system prompt + a Responses API call with file_search.

The same prompt and vector store are attached to the assistant created in the
OpenAI Playground; this module lets scripts (ask CLI, eval) query it from code.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from openai import OpenAI

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""


@dataclass
class Answer:
    text: str
    # URLs of the files the model cited (from file_search annotations).
    cited_urls: list[str] = field(default_factory=list)
    retrieved_urls: list[str] = field(default_factory=list)


def ask(client: OpenAI, model: str, vector_store_id: str, question: str, max_results: int = 8) -> Answer:
    resp = client.responses.create(
        model=model,
        instructions=SYSTEM_PROMPT,
        input=question,
        tools=[{
            "type": "file_search",
            "vector_store_ids": [vector_store_id],
            "max_num_results": max_results,
        }],
        include=["file_search_call.results"],
    )

    url_by_file: dict[str, str] = {}
    retrieved: list[str] = []
    cited_files: list[str] = []
    for item in resp.output:
        if item.type == "file_search_call":
            for r in item.results or []:
                url = (r.attributes or {}).get("url")
                if url:
                    url_by_file[r.file_id] = str(url)
                    if url not in retrieved:
                        retrieved.append(str(url))
        elif item.type == "message":
            for part in item.content:
                for ann in getattr(part, "annotations", None) or []:
                    if ann.type == "file_citation" and ann.file_id not in cited_files:
                        cited_files.append(ann.file_id)

    cited = [url_by_file[f] for f in cited_files if f in url_by_file]
    return Answer(text=resp.output_text, cited_urls=cited, retrieved_urls=retrieved)
