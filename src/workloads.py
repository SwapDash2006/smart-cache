"""Reproducible request traces for comparing cache policies."""

import random


def _phase(name, start, end, description):
    return {"name": name, "start": start, "end": end, "requests": end - start,
            "description": description}


def popular_plus_scan(total_requests=3000, capacity=20, seed=42):
    """Frequent core accesses with short sequential scans between them."""
    rng = random.Random(seed)
    hot = [f"hot-{i}" for i in range(max(4, capacity // 2))]
    requests = []
    scan_id = 0
    while len(requests) < total_requests:
        # Repeated, slightly shuffled core accesses build a strong LFU signal.
        for _ in range(24):
            requests.append(rng.choice(hot))
            if len(requests) >= total_requests:
                break
        # A scan longer than the cache can displace the LRU working set;
        # LFU keeps the repeatedly requested core items through the burst.
        for _ in range(max(2, capacity + 5)):
            requests.append(f"scan-{scan_id}")
            scan_id += 1
            if len(requests) >= total_requests:
                break
    return requests[:total_requests], [_phase("Popular Items + Scan Attack", 0,
        total_requests, "A repeatedly accessed hot set is interrupted by one-time scans.")]


def shifting_trends(total_requests=3000, capacity=20, seed=42):
    """Rotate the whole working set abruptly, favoring fast LRU adaptation."""
    rng = random.Random(seed)
    requests, phases = [], []
    chunk = max(1, capacity * 5)
    wave = 0
    while len(requests) < total_requests:
        start = len(requests)
        end = min(total_requests, start + chunk)
        pool = [f"trend-{wave}-{i}" for i in range(max(2, capacity))]
        requests.extend(rng.choice(pool) for _ in range(end - start))
        phases.append(_phase(f"Trend wave {wave + 1}", start, end,
                             "A compact working set is replaced by a new one."))
        wave += 1
    return requests, phases


def mixed_phases(total_requests=3000, capacity=20, seed=42):
    """Three equal-duration LRU, LFU, then LRU-friendly phases."""
    rng = random.Random(seed)
    lengths = [total_requests // 3] * 3
    for i in range(total_requests % 3):
        lengths[i] += 1
    requests, phases = [], []
    start = 0
    # Each segment is long enough to reward adaptation while preserving a
    # meaningful transition cost for the fixed policy that just lost its fit.
    for index, length in enumerate(lengths):
        end = start + length
        if index == 1:
            part, _ = popular_plus_scan(length, capacity, seed + index)
            label = "Popular Items + Scan Attack"
            desc = "LFU-friendly hot items alternate with one-time scan keys."
        else:
            # Distinct namespaces make each trend phase a true working-set shift.
            wave = index * 10
            pool_size = max(2, capacity)
            pool = [f"mixed-trend-{wave}-{i}" for i in range(pool_size)]
            part = [rng.choice(pool) for _ in range(length)]
            label = "Changing Trends" if index == 0 else "New Changing Trends Wave"
            desc = "A compact recent working set favors recency-based replacement."
        requests.extend(part)
        phases.append(_phase(label, start, end, desc))
        start = end
    return requests, phases


def viral_spike(total_requests=3000, capacity=20, seed=42):
    """Steady core traffic, a short viral burst, and a return to the core."""
    rng = random.Random(seed)
    core = [f"core-{i}" for i in range(max(3, capacity // 2))]
    viral = [f"viral-{i}" for i in range(max(2, capacity))]
    lengths = [int(total_requests * .4), int(total_requests * .2)]
    lengths.append(total_requests - sum(lengths))
    requests, phases = [], []
    for i, length in enumerate(lengths):
        start = len(requests)
        pool = viral if i == 1 else core
        requests.extend(rng.choice(pool) for _ in range(length))
        label = ("Steady Popular Traffic", "Viral Spike", "Cooling Back to Core")[i]
        phases.append(_phase(label, start, len(requests),
            "The viral items surge briefly, then baseline popularity returns." if i == 1
            else "Requests focus on the steady popular core."))
    return requests, phases


WORKLOADS = {
    "popular_plus_scan": popular_plus_scan,
    "shifting_trends": shifting_trends,
    "mixed_phases": mixed_phases,
    "viral_spike": viral_spike,
}
