"""One LLM client for the whole project: Groq, Anthropic, or an offline mock, with a disk cache.

- Every request/response pair is cached by a hash of (provider, model, system, user, temperature,
  max_tokens). The cache is committed, so results reproduce without an API key: with
  `offline: true` a cache miss is an error instead of a network call.
- Keys come from environment variables or a local `.env` file (never committed):
  GROQ_API_KEY, ANTHROPIC_API_KEY.
- Failures are raised as LLMError. Callers record them as missing; nothing is silently replaced
  by a default answer (a lesson from the reviewed repo, see docs/decision_log.md).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OLLAMA_URL = "http://localhost:11434/v1/chat/completions"  # free, local, no limits (optional)
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


class LLMError(RuntimeError):
    pass


class DailyLimitReached(LLMError):
    """The provider's daily quota is used up. Stop the run; cached progress is kept."""


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env reader: KEY=value lines; existing environment variables win."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def parse_json(text: str) -> dict:
    """Parse a JSON object from a model reply, tolerating ```json fences and surrounding prose."""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    try:
        out = json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if start < 0 or end <= start:
            raise LLMError(f"no JSON object in reply: {text[:120]!r}")
        try:
            out = json.loads(t[start : end + 1])
        except json.JSONDecodeError as e:
            raise LLMError(f"invalid JSON in reply: {e}") from e
    if not isinstance(out, dict):
        raise LLMError("reply JSON is not an object")
    return out


@dataclass
class LLMClient:
    provider: str
    model: str
    cache_dir: Path
    temperature: float = 0.0
    max_tokens: int = 700
    min_interval_s: float = 0.0
    max_retries: int = 4
    offline: bool = False
    extra: dict = field(default_factory=dict)   # extra request fields for this model (e.g. reasoning settings)
    stats: dict = field(default_factory=lambda: {"cache_hits": 0, "live_calls": 0, "errors": 0})
    _last_call: float = 0.0
    _cache: dict | None = None

    @classmethod
    def from_config(cls, cfg: dict, provider: str | None = None, offline: bool = False) -> "LLMClient":
        load_dotenv()
        c = cfg["llm"]
        prov = provider or c["provider"]
        model = "mock-1" if prov == "mock" else c["models"][prov]
        return cls(prov, model, Path(c["cache_dir"]), c["temperature"], c["max_tokens"],
                   0.0 if prov in ("mock", "ollama") else c["min_interval_s"], c["max_retries"], offline)

    @classmethod
    def for_judge(cls, cfg: dict, offline: bool = False) -> "LLMClient":
        """The judge: a different model family from the agent, with its own settings (configs/default.yaml: judge)."""
        load_dotenv()
        c, j = cfg["llm"], cfg["judge"]
        prov = j["provider"]
        model = "mock-1" if prov == "mock" else j["model"]
        return cls(prov, model, Path(c["cache_dir"]), 0.0, j["max_tokens"],
                   0.0 if prov in ("mock", "ollama") else c["min_interval_s"], c["max_retries"], offline,
                   dict(j.get("extra") or {}))

    # ---------- cache ----------
    @property
    def cache_file(self) -> Path:
        return self.cache_dir / f"{self.provider}__{self.model.replace('/', '_')}.jsonl"

    def _load_cache(self) -> dict:
        if self._cache is None:
            self._cache = {}
            if self.cache_file.exists():
                for line in self.cache_file.read_text().splitlines():
                    if line.strip():
                        rec = json.loads(line)
                        self._cache[rec["key"]] = rec["response"]
        return self._cache

    def _key(self, system: str, user: str) -> str:
        parts = [self.provider, self.model, system, user, self.temperature, self.max_tokens]
        if self.extra:  # only when set, so existing cache keys stay valid
            parts.append(sorted(self.extra.items()))
        blob = json.dumps(parts)
        return hashlib.sha256(blob.encode()).hexdigest()

    def _store(self, key: str, system: str, user: str, response: str) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with open(self.cache_file, "a") as f:
            f.write(json.dumps({"key": key, "system_sha": hashlib.sha256(system.encode()).hexdigest()[:12],
                                "user": user, "response": response}, ensure_ascii=False) + "\n")
        self._load_cache()[key] = response

    # ---------- calls ----------
    def complete(self, system: str, user: str) -> str:
        key = self._key(system, user)
        cache = self._load_cache()
        if key in cache:
            self.stats["cache_hits"] += 1
            return cache[key]
        if self.offline:
            raise LLMError("cache miss in offline mode (run with a key to regenerate)")
        text = self._call_with_retries(system, user)
        self._store(key, system, user, text)
        return text

    def complete_json(self, system: str, user: str) -> dict:
        return parse_json(self.complete(system, user))

    def _call_with_retries(self, system: str, user: str) -> str:
        last: Exception | None = None
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval_s - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()
            try:
                self.stats["live_calls"] += 1
                try:
                    return self._call(system, user)
                except requests.RequestException as e:  # dropped connection, timeout, DNS: worth retrying
                    raise LLMError(f"{self.provider} network error: {e}") from e
            except LLMError as e:
                last = e
                msg = str(e).lower()
                if "429" in msg and any(w in msg for w in ("per day", "tpd", "rpd", "daily")):
                    raise DailyLimitReached(f"{self.provider} daily limit reached: {e}") from e
                if "status 4" in str(e) and "429" not in str(e):
                    break  # client errors other than rate limits won't fix themselves
                time.sleep(min(60, 2 ** attempt * 3))
        self.stats["errors"] += 1
        raise LLMError(f"{self.provider} failed after retries: {last}")

    def _call(self, system: str, user: str) -> str:
        if self.provider == "mock":
            from src.llm.mock import respond
            return respond(system, user)
        if self.provider in ("groq", "ollama"):
            key = os.environ.get("GROQ_API_KEY") if self.provider == "groq" else "ollama"
            if not key:
                raise LLMError("GROQ_API_KEY not set (put it in .env)")
            url = GROQ_URL if self.provider == "groq" else OLLAMA_URL
            body = {
                "model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            }
            if "gpt-oss" in self.model:
                # gpt-oss reasons before answering, and the reasoning counts toward max_tokens;
                # at the default effort it could use up the budget before writing the JSON.
                body["reasoning_effort"] = "low"
            body.update(self.extra)
            r = requests.post(url, timeout=300, headers={"Authorization": f"Bearer {key}"}, json=body)
            if r.status_code != 200:
                raise LLMError(f"{self.provider} status {r.status_code}: {r.text[:300]}")
            return r.json()["choices"][0]["message"]["content"]
        if self.provider == "anthropic":
            key = os.environ.get("ANTHROPIC_API_KEY")
            if not key:
                raise LLMError("ANTHROPIC_API_KEY not set (put it in .env)")
            r = requests.post(ANTHROPIC_URL, timeout=90, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}, json={
                "model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens,
                "system": system, "messages": [{"role": "user", "content": user}],
            })
            if r.status_code != 200:
                raise LLMError(f"anthropic status {r.status_code}: {r.text[:200]}")
            return "".join(b.get("text", "") for b in r.json()["content"])
        raise LLMError(f"unknown provider {self.provider}")
