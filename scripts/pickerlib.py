"""A response-caching LLM picker for the two-stage benchmark.

Every LLM reply is cached in results/picker_cache.jsonl (task, candidate ids, reply, latency, tokens; never
a key), keyed by sha256 of (model, temperature, the exact messages). So the benchmark can be replayed
offline, deterministically, in CI. Live calls need an API key in an environment variable (the NAME is
given, the value is never read into logs) and only happen with live=True.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from uasp import OpenAICompatPicker, PickerError, build_picker_messages, parse_pick

MODEL = "grok-4.20-0309-non-reasoning"
TEMPERATURE = 0.0
DEFAULT_K = 5
CACHE = Path(__file__).resolve().parents[1] / "results" / "picker_cache.jsonl"


def cache_key(model: str, temperature: float, messages: list[dict]) -> str:
    blob = json.dumps({"model": model, "temperature": temperature, "messages": messages}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


class CachedPicker:
    """pick(task, candidates) -> id | None, answered from the cache; live=True fills misses from the API."""

    def __init__(self, *, live: bool = False, model: str = MODEL, key_env: str = "XAI_API_KEY",
                 base_url: str = "https://api.x.ai/v1", path: Path = CACHE, retries: int = 3) -> None:
        self.live, self.model, self.path, self.retries = live, model, path, retries
        self.entries: dict[str, dict] = {}
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    e = json.loads(line)
                    self.entries[e["key"]] = e
        self._api = OpenAICompatPicker(model, base_url=base_url, api_key_env=key_env, temperature=TEMPERATURE,
                                       max_tokens=32, timeout=60.0) if live else None
        self.reset()

    def reset(self) -> None:
        self.used: list[dict] = []
        self.misses = 0
        self.errors = 0
        self.live_calls = 0

    def _fetch(self, task, cands, messages, key):
        last = None
        for attempt in range(self.retries):
            try:
                t0 = time.perf_counter()
                raw_before = self._api.total_latency_s
                text = self._api.complete(messages)
                latency = time.perf_counter() - t0
                return {"key": key, "model": self.model, "temperature": TEMPERATURE, "task": task,
                        "candidates": [c.seed_id for c in cands], "prompt_chars": sum(len(m["content"]) for m in messages), "reply": text, "latency_s": round(latency, 3)}
            except PickerError as exc:
                last = exc
                time.sleep(2 * (attempt + 1))
        raise last

    def __call__(self, task, cands):
        messages = build_picker_messages(task, cands)
        key = cache_key(self.model, TEMPERATURE, messages)
        entry = self.entries.get(key)
        if entry is None:
            if not self.live:
                self.misses += 1
                return None
            try:
                entry = self._fetch(task, cands, messages, key)
            except PickerError:
                self.errors += 1  # not cached: a failed call must not become a fallback measurement
                return None
            self.entries[key] = entry
            with self.path.open("a") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
            self.live_calls += 1
        self.used.append(entry)
        return parse_pick(entry["reply"], cands)

    @property
    def mean_latency_s(self) -> float:
        return sum(e["latency_s"] for e in self.used) / len(self.used) if self.used else 0.0
