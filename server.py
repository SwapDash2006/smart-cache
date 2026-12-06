"""Flask API and offline static-file server for the SmartCache dashboard."""

from __future__ import annotations

from collections import deque
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from src.caches import LFUCache, LRUCache, SmartCache
from src.simulator import run_benchmark
from tests.verify_engine import run_verification_suite


ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
app = Flask(__name__)

WORKLOAD_INFO = {
    "mixed_phases": {"title": "Real-World Shifts", "description":
        "Traffic switches between changing trends and scan attacks."},
    "popular_plus_scan": {"title": "Popular + Scan Attack", "description":
        "Hot items hit by one-time scan floods."},
    "shifting_trends": {"title": "Changing Trends", "description":
        "Active items rotate to brand-new groups over time."},
    "viral_spike": {"title": "Viral Traffic Spike", "description":
        "Steady favorites hit by a sudden trending burst."},
}


@app.after_request
def prevent_stale_responses(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/web/<path:filename>")
def web_files(filename):
    return send_from_directory(WEB_DIR, filename)


@app.get("/api/workloads")
def workloads():
    return jsonify({"workloads": [{"id": key, **value} for key, value in WORKLOAD_INFO.items()]})


def _json_body():
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else None


def _bounded_int(body, name, default, low, high):
    value = body.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}.")
    return value


@app.post("/api/simulate")
def simulate():
    body = _json_body()
    if body is None:
        return jsonify({"error": "Send a JSON object."}), 400
    name = body.get("workload", "mixed_phases")
    if not isinstance(name, str) or name not in WORKLOAD_INFO:
        return jsonify({"error": "Choose one of the four available workloads."}), 400
    try:
        capacity = _bounded_int(body, "capacity", 20, 4, 100)
        total = _bounded_int(body, "total_requests", 3000, 200, 10000)
        seed = _bounded_int(body, "seed", 42, 0, 2**31 - 1)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    result = run_benchmark(name, capacity=capacity, total_requests=total, seed=seed)
    result["workload_info"] = WORKLOAD_INFO[name]
    return jsonify(result)


class Playground:
    """One process-local live session shared by the playground API routes."""
    def __init__(self, capacity=8):
        self.reset(capacity)

    def reset(self, capacity=8):
        self.capacity = capacity
        self.caches = {"lru": LRUCache(capacity), "lfu": LFUCache(capacity),
                       "smart": SmartCache(capacity, seed=42)}
        self.events = deque(maxlen=10)
        self.trend_number = 0
        self.evicted = {"smart": [], "lru": [], "lfu": []}
        self.last_changed_keys = {"smart": [], "lru": [], "lfu": []}

    def begin_action(self):
        self.evicted = {"smart": [], "lru": [], "lfu": []}
        self.last_changed_keys = {"smart": [], "lru": [], "lfu": []}

    def access(self, key):
        hit = {}
        event = {"key": key}
        for name, cache in self.caches.items():
            before = self._keys(name)
            hit[name] = cache.access(key)
            after = self._keys(name)
            removed = [item for item in before if item not in after]
            changed = list(dict.fromkeys(removed + ([key] if key in after else [])))
            self.evicted[name].extend(item for item in removed if item not in self.evicted[name])
            self.last_changed_keys[name] = list(dict.fromkeys(self.last_changed_keys[name] + changed))
            event[f"{name}_hit"] = hit[name]
            event.setdefault("evicted", {})[name] = removed
            event.setdefault("last_changed_keys", {})[name] = changed
        self.events.append(event)

    def _keys(self, name):
        cache = self.caches[name]
        if name == "smart":
            return list(cache.recency)
        if name == "lru":
            return list(cache.items)
        return [key for freq in sorted(cache.freqs) for key in cache.freqs[freq]]

    def state(self):
        lru, lfu, smart = self.caches["lru"], self.caches["lfu"], self.caches["smart"]
        entries = {
            "smart": [{"key": key, "frequency": smart.values[key][1]} for key in smart.recency],
            "lru": [{"key": key, "frequency": 0} for key in lru.items],
            "lfu": [{"key": key, "frequency": freq}
                    for freq in sorted(lfu.freqs) for key in lfu.freqs[freq]],
        }
        return {"capacity": self.capacity,
                "caches": {name: {"hit_rate": cache.hit_rate, "hits": cache.hits,
                    "misses": cache.misses, "evictions": cache.evictions,
                    "items": entries[name]} for name, cache in self.caches.items()},
                "smart": {"w_lru": smart.w_lru, "w_lfu": smart.w_lfu,
                    "lru_regrets": smart.lru_regrets, "lfu_regrets": smart.lfu_regrets},
                "lru_regrets": smart.lru_regrets, "lfu_regrets": smart.lfu_regrets,
                "evicted": self.evicted, "last_changed_keys": self.last_changed_keys,
                "events": list(self.events)}


playground = Playground()


@app.get("/api/playground/state")
def playground_state():
    return jsonify(playground.state())


@app.post("/api/playground/action")
def playground_action():
    body = _json_body()
    if body is None:
        return jsonify({"error": "Send a JSON object."}), 400
    action = body.get("action")
    allowed = {"reset", "popular_burst", "scan_attack", "new_trend", "custom_key"}
    if not isinstance(action, str) or action not in allowed:
        return jsonify({"error": "Choose a valid playground action."}), 400
    if action == "reset":
        capacity = body.get("capacity", 8)
        if isinstance(capacity, bool) or not isinstance(capacity, int) or not 1 <= capacity <= 100:
            return jsonify({"error": "capacity must be an integer from 1 to 100."}), 400
        playground.reset(capacity)
        return jsonify(playground.state())
    playground.begin_action()
    if action == "custom_key":
        key = body.get("key")
        if not isinstance(key, str) or not key.strip():
            return jsonify({"error": "Enter a key before sending it."}), 400
        playground.access(key.strip()[:100])
    elif action == "popular_burst":
        hot = [f"A{i}" for i in range(1, 7)]
        for i in range(36):
            if i % 4 == 3:
                playground.access(f"NOISE_{playground.caches['smart'].step}_{i // 4 + 1}")
            else:
                playground.access(hot[(i // 4 + i) % len(hot)])
    elif action == "scan_attack":
        if playground.caches["smart"].step == 0:
            for _ in range(2):
                for i in range(1, 7):
                    playground.access(f"A{i}")
        wave = playground.caches["smart"].step // 24
        for round_number in range(2):
            for i in range(1, 7):
                playground.access(f"SCAN_{wave}_{round_number}_{i}")
            for i in range(1, 7):
                playground.access(f"A{i}")
    else:  # new_trend
        # Keep a pair of baseline favorites warm so LFU has stale items to
        # cling to while the seven-key trend arrives.
        for _ in range(5):
            playground.access(f"A{_ % 2 + 1}")
        playground.trend_number += 1
        for i in range(36):
            playground.access(f"TREND_{playground.trend_number}_{i % 7 + 1}")
    return jsonify(playground.state())


@app.post("/api/verify")
def verify():
    return jsonify(run_verification_suite())


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
