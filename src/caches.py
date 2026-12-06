"""O(1) cache policies used by the SmartCache benchmark."""

from __future__ import annotations

from collections import OrderedDict, defaultdict, deque
import math
import random


class _Stats:
    def __init__(self, capacity: int):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self.capacity = capacity
        self.hits = self.misses = self.evictions = 0

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    def stats(self) -> dict:
        return {"capacity": self.capacity, "hits": self.hits, "misses": self.misses,
                "evictions": self.evictions, "hit_rate": self.hit_rate}


class LRUCache(_Stats):
    """Least-recently-used cache, with the MRU entry at the right end."""
    def __init__(self, capacity: int):
        super().__init__(capacity)
        self.items: OrderedDict[str, object] = OrderedDict()

    def get(self, key):
        if key not in self.items:
            self.misses += 1
            return None
        self.hits += 1
        self.items.move_to_end(key)
        return self.items[key]

    def put(self, key, value=None):
        if key in self.items:
            self.items[key] = value
            self.items.move_to_end(key)
        else:
            if len(self.items) >= self.capacity:
                self.items.popitem(last=False)
                self.evictions += 1
            self.items[key] = value

    def access(self, key):
        if key in self.items:
            self.hits += 1
            self.items.move_to_end(key)
            return True
        self.misses += 1
        self.put(key, key)
        return False

    def snapshot(self):
        return {**self.stats(), "items": list(self.items.items())}

    def reset(self):
        self.items.clear()
        self.hits = self.misses = self.evictions = 0


class LFUCache(_Stats):
    """LFU cache; each frequency bucket is ordered for LRU tie-breaking."""
    def __init__(self, capacity: int):
        super().__init__(capacity)
        self.values = {}
        self.freqs: dict[int, OrderedDict] = defaultdict(OrderedDict)
        self.min_freq = 0

    def _touch(self, key):
        value, freq = self.values[key]
        del self.freqs[freq][key]
        if not self.freqs[freq]:
            del self.freqs[freq]
            if self.min_freq == freq:
                self.min_freq += 1
        self.values[key] = (value, freq + 1)
        self.freqs[freq + 1][key] = None
        return value

    def get(self, key):
        if key not in self.values:
            self.misses += 1
            return None
        self.hits += 1
        return self._touch(key)

    def put(self, key, value=None):
        if key in self.values:
            self.values[key] = (value, self.values[key][1])
            self._touch(key)
            return
        if len(self.values) >= self.capacity:
            victim, _ = self.freqs[self.min_freq].popitem(last=False)
            del self.values[victim]
            if not self.freqs[self.min_freq]:
                del self.freqs[self.min_freq]
            self.evictions += 1
        self.values[key] = (value, 1)
        self.freqs[1][key] = None
        self.min_freq = 1

    def access(self, key):
        if key in self.values:
            self.hits += 1
            self._touch(key)
            return True
        self.misses += 1
        self.put(key, key)
        return False

    def snapshot(self):
        return {**self.stats(), "items": {k: {"value": v, "frequency": f}
                                             for k, (v, f) in self.values.items()},
                "min_freq": self.min_freq}

    def reset(self):
        self.values.clear()
        self.freqs.clear()
        self.min_freq = 0
        self.hits = self.misses = self.evictions = 0


class SmartCache(_Stats):
    """LeCaR-style adaptive cache with O(1) LRU and LFU victim lookup."""
    def __init__(self, capacity: int, learning_rate: float = 0.45, seed: int = 42):
        super().__init__(capacity)
        if learning_rate < 0:
            raise ValueError("learning_rate must be non-negative")
        self.learning_rate, self.seed = learning_rate, seed
        self.rng = random.Random(seed)
        self.recency = OrderedDict()  # key -> value, oldest at left
        self.values = {}             # key -> (value, frequency)
        self.freqs: dict[int, OrderedDict] = defaultdict(OrderedDict)
        self.min_freq = 0
        self.h_lru: OrderedDict = OrderedDict()
        self.h_lfu: OrderedDict = OrderedDict()
        self.w_lru = self.w_lfu = 0.5
        self.lru_regrets = self.lfu_regrets = 0
        self.step = 0
        self.d = 0.005 ** (1.0 / max(1, capacity))

    def _touch(self, key):
        value, freq = self.values[key]
        del self.freqs[freq][key]
        if not self.freqs[freq]:
            del self.freqs[freq]
            if self.min_freq == freq:
                self.min_freq += 1
        self.values[key] = (value, freq + 1)
        self.freqs[freq + 1][key] = None
        self.recency.move_to_end(key)
        return value

    def get(self, key):
        if key not in self.values:
            self.misses += 1
            return None
        self.hits += 1
        return self._touch(key)

    def _remember(self, history, key):
        if key in history:
            del history[key]
        while len(history) >= self.capacity:
            history.popitem(last=False)
        history[key] = self.step

    def _regret(self, key):
        history = self.h_lru if key in self.h_lru else self.h_lfu if key in self.h_lfu else None
        if history is None:
            return
        evicted_at = history.pop(key)
        regret = self.d ** max(0, self.step - evicted_at)
        if history is self.h_lru:
            self.w_lfu *= math.exp(self.learning_rate * regret)
            self.lru_regrets += 1
        else:
            self.w_lru *= math.exp(self.learning_rate * regret)
            self.lfu_regrets += 1
        # Clamp then normalize while preserving the requested [0.01, 0.99] bounds.
        total = self.w_lru + self.w_lfu
        lru = self.w_lru / total
        self.w_lru = min(0.99, max(0.01, lru))
        self.w_lfu = 1.0 - self.w_lru

    def _evict(self):
        if self.rng.random() < self.w_lru:
            key = next(iter(self.recency))
            history = self.h_lru
        else:
            key = next(iter(self.freqs[self.min_freq]))
            history = self.h_lfu
        value, freq = self.values.pop(key)
        del self.recency[key]
        del self.freqs[freq][key]
        if not self.freqs[freq]:
            del self.freqs[freq]
            if self.min_freq == freq:
                # put() immediately installs the incoming entry at frequency 1.
                # Avoid scanning frequency buckets so victim removal stays O(1).
                self.min_freq = 0
        self._remember(history, key)
        self.evictions += 1

    def put(self, key, value=None):
        if key in self.values:
            self.values[key] = (value, self.values[key][1])
            self.recency[key] = value
            self._touch(key)
            return
        if len(self.values) >= self.capacity:
            self._evict()
        self.values[key] = (value, 1)
        self.recency[key] = value
        self.freqs[1][key] = None
        self.min_freq = 1

    def access(self, key):
        self.step += 1
        if key in self.values:
            self.hits += 1
            self._touch(key)
            return True
        self.misses += 1
        self._regret(key)
        self.put(key, key)
        return False

    def snapshot(self):
        return {**self.stats(), "items": list(self.recency.items()), "w_lru": self.w_lru,
                "w_lfu": self.w_lfu, "lru_regrets": self.lru_regrets,
                "lfu_regrets": self.lfu_regrets, "min_freq": self.min_freq}

    def reset(self):
        self.recency.clear()
        self.values.clear()
        self.freqs.clear()
        self.h_lru.clear()
        self.h_lfu.clear()
        self.min_freq = self.step = 0
        self.w_lru = self.w_lfu = 0.5
        self.lru_regrets = self.lfu_regrets = 0
        self.hits = self.misses = self.evictions = 0
        self.rng = random.Random(self.seed)
