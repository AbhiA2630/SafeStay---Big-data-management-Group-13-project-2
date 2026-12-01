"""One way to call every LLM. Owner: C.

Each call = one HTTPS request with a system message (rules) and a user message
(question + data), temperature 0. Responses are cached via common.cache, so the
same prompt never costs a second API call.

Usage:
    from common.llm import chat, chat_json
    text, meta = chat(SYSTEM, user_msg)                  # Groq gpt-oss-120b (main)
    text, meta = chat(SYSTEM, user_msg, provider="gemini")
    obj, text, meta = chat_json(SYSTEM, user_msg)        # parses JSON from the reply
"""
import json
import re

from .cache import cached_post, ServiceUnavailable
from .config import (GROQ_URL, GROQ_MODEL, OPENROUTER_URL, OPENROUTER_MODEL,
                     GEMINI_MODEL, CACHE_DIR)
from .env import get_key

CALL_LOG = []  # (provider, from_cache) per call; Task 7 counts API calls from this


def _openai_style(service, url, model, key, system, user):
    body = {"model": model, "temperature": 0,
            # gpt-oss reasons before it answers; with the default limit a long prompt
            # (Task 3 with data) used every token on reasoning and returned empty content.
            "max_completion_tokens": 8192,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]}
    if service == "groq":
        body["reasoning_effort"] = "low"   # gpt-oss otherwise spends the whole token budget reasoning
    resp, meta = cached_post(service, url, body,
                             headers={"Authorization": f"Bearer {key}"})
    return resp["choices"][0]["message"]["content"], meta


def _gemini(system, user):
    """Gemini through Google's official SDK; cached by hand in the same folder layout."""
    import hashlib
    from datetime import datetime, timezone
    key = hashlib.sha256(json.dumps([GEMINI_MODEL, system, user]).encode()).hexdigest()[:32]
    path = CACHE_DIR / "gemini" / f"{key}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        rec = json.loads(path.read_text())
        return rec["response"], {"from_cache": True, "received_at": rec["received_at"]}
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=get_key("GEMINI_API_KEY"))
    import time
    from google.genai import errors
    for attempt in range(4):
        try:
            r = client.models.generate_content(
                model=GEMINI_MODEL, contents=user,
                config=types.GenerateContentConfig(system_instruction=system, temperature=0))
            break
        except errors.ServerError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    rec = {"received_at": datetime.now(timezone.utc).isoformat(), "response": r.text}
    path.write_text(json.dumps(rec))
    return r.text, {"from_cache": False, "received_at": rec["received_at"]}

def chat(system, user, provider="groq"):
    """Returns (reply_text, meta). Falls back from Groq to OpenRouter if Groq is down
    (say so in the report if this ever happens)."""
    if provider == "groq":
        try:
            text, meta = _openai_style("groq", GROQ_URL, GROQ_MODEL,
                                       get_key("GROQ_API_KEY"), system, user)
        except ServiceUnavailable:
            text, meta = _openai_style("openrouter", OPENROUTER_URL, OPENROUTER_MODEL,
                                       get_key("OPENROUTER_API_KEY"), system, user)
            meta["fallback"] = "openrouter"
    elif provider == "gemini":
        text, meta = _gemini(system, user)
    elif provider == "ollama":
        text, meta = _openai_style("ollama", "http://localhost:11434/v1/chat/completions",
                                   "llama3.2", "ollama", system, user)
    else:
        raise ValueError(provider)
    CALL_LOG.append((provider, meta.get("from_cache")))
    return text, meta


def extract_json(text):
    """Pull the first JSON object/array out of a reply (models sometimes wrap it in ```json)."""
    if not text or not text.strip():
        raise ValueError("empty reply (the model may have hit its token limit)")
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=-1)
    if start == -1:
        raise ValueError("no JSON in reply")
    return json.loads(text[start:])  # TODO: handle trailing text after the JSON if it occurs


def chat_json(system, user, provider="groq"):
    text, meta = chat(system, user, provider)
    return extract_json(text), text, meta


def _retry_429(fn):
    """Groq's free tier allows 8,000 tokens/minute: on 429, wait and retry instead of failing."""
    import time
    def wrapped(service, *args, **kwargs):
        for attempt in range(5):
            try:
                return fn(service, *args, **kwargs)
            except ServiceUnavailable as e:
                if "429" not in str(e) or attempt == 4:
                    raise
                wait = 15 * (attempt + 1)
                print(f"[{service}] rate limited, waiting {wait}s ...")
                time.sleep(wait)
    return wrapped


_openai_style = _retry_429(_openai_style)
