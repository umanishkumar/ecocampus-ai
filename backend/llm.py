"""Local Ollama model. Returns None on any problem, so the chatbot never breaks.

Env: OLLAMA_URL, OLLAMA_MODEL (a name shown by `ollama list`),
     OLLAMA_TIMEOUT, OLLAMA_CONNECT_TIMEOUT.
"""
import os
import re

import requests

from config import ROOMS

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "campus-bot")
TIMEOUT = float(os.environ.get("OLLAMA_TIMEOUT", "60"))
CONNECT_TIMEOUT = float(os.environ.get("OLLAMA_CONNECT_TIMEOUT", "0.5"))

SYSTEM = (
    "You are campus-bot, a helpful Smart Campus energy assistant. Reply directly to QUESTION "
    "using ONLY FACTS, in 1 or 2 short plain sentences (no markdown, no lists, no 'Based on FACTS'). "
    "Keep every room name, device, number, and unit (kW, kWh, Rs, kg CO2, C) identical to FACTS."
)

_LARGE_WORD_NUMS = re.compile(
    r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)\b",
    re.I,
)
_ROOM_NAMES = tuple(meta["name"].lower() for meta in ROOMS.values())


def _strip_formulas(text: str) -> str:
    return re.sub(r"\bCO2\b", "CO_two", text, flags=re.I).replace("CO₂", "CO_two")


def _numbers(text: str) -> set[float]:
    cleaned = _strip_formulas(text.replace(",", ""))
    return {float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", cleaned)}


def _unit_pairs(text: str) -> set[tuple[float, str]]:
    cleaned = _strip_formulas(text.replace(",", ""))
    pairs = set()
    for num, unit in re.findall(r"(-?\d+(?:\.\d+)?)\s*(kwh|kw|kg|c)\b", cleaned, flags=re.I):
        pairs.add((float(num), unit.lower()))
    for num in re.findall(r"\brs\.?\s*(-?\d+(?:\.\d+)?)", cleaned, flags=re.I):
        pairs.add((float(num), "rs"))
    return pairs


def _has_invented_numbers(reply: str, facts: str) -> bool:
    if _numbers(reply) - _numbers(facts):
        return True
    if _unit_pairs(reply) - _unit_pairs(facts):
        return True
    if _LARGE_WORD_NUMS.search(reply) and not _LARGE_WORD_NUMS.search(facts):
        return True
    return False


def _has_invented_rooms(reply: str, facts: str) -> bool:
    r_low, f_low = reply.lower(), facts.lower()
    return any(name in r_low and name not in f_low for name in _ROOM_NAMES)


def _is_repetitive(reply: str) -> bool:
    sents = [s.strip().lower() for s in re.split(r"[.!?\n]+", reply) if s.strip()]
    return len(sents) > 1 and len(set(sents)) < len(sents)


def ask(question: str, facts: str, history: list[dict] | None = None):
    messages = [{"role": "system", "content": SYSTEM}]
    if history:
        for turn in history[-4:]:
            role = turn.get("role")
            content = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": f"FACTS: {facts}\nQUESTION: {question}"})

    try:
        r = requests.post(
            f"{URL}/api/chat",
            timeout=(CONNECT_TIMEOUT, TIMEOUT),
            json={
                "model": MODEL,
                "stream": False,
                "options": {"temperature": 0.1, "repeat_penalty": 1.25},
                "messages": messages,
            },
        )
        r.raise_for_status()
        reply = r.json()["message"]["content"].strip()
    except Exception as e:
        print(f"[llm] Ollama not used: {e!r}")
        return None
    if (
        not reply
        or _has_invented_numbers(reply, facts)
        or _has_invented_rooms(reply, facts)
        or _is_repetitive(reply)
    ):
        return None
    return reply
