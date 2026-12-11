"""Local Ollama model. Returns None on any problem, so the chatbot never breaks.

Env: OLLAMA_URL, OLLAMA_MODEL (a name shown by `ollama list`), OLLAMA_TIMEOUT.
"""
import os
import re

import requests

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")
TIMEOUT = float(os.environ.get("OLLAMA_TIMEOUT", "60"))

SYSTEM = ("You are a campus energy assistant. Answer in at most 3 short sentences "
          "using ONLY the FACTS given. Copy numbers exactly; never calculate or invent. "
          "If the facts do not answer the question, say you do not have that data. "
          "You cannot switch devices; an admin must click Approve.")


def _numbers(text):
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}


def ask(question: str, facts: str):
    try:
        r = requests.post(f"{URL}/api/chat", timeout=TIMEOUT, json={
            "model": MODEL, "stream": False, "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"FACTS: {facts}\nQUESTION: {question}"}],
        })
        r.raise_for_status()
        reply = r.json()["message"]["content"].strip()
    except Exception as e:
        print(f"[llm] Ollama not used: {e!r}")
        return None
    # guard against made-up figures
    if not reply or _numbers(reply) - _numbers(facts + " " + question):
        return None
    return reply
