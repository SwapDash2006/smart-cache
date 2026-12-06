Deployment Link: https://smart-cache.onrender.com
# SmartCache

An $O(1)$ self-tuning cache engine in Python that adapts its eviction policy in real time using online reinforcement learning (based on the LeCaR algorithm).

Fixed cache policies break down when access patterns shift: **LRU** gets wiped out by one-time sequential scan floods, while **LFU** hoards stale high-count items when trends rotate. SmartCache maintains both recency and frequency indexes in $O(1)$ time, tracks recently evicted keys in bounded ghost history lists, and shifts probability weights between LRU and LFU whenever a premature eviction causes a regret miss.



## How It Works

1. **Dual-Index $O(1)$ Engine (`src/caches.py`):** Implements `LRUCache`, `LFUCache`, and `SmartCache`. SmartCache backs a single live key-value store with an `OrderedDict` (for $O(1)$ recency order) and frequency buckets + `min_freq` (for $O(1)$ frequency order), so either eviction rule runs in constant time.
2. **Online Regret Learning (`src/caches.py`):** Tracks evicted keys and timestamps in two bounded ghost lists (`h_lru` and `h_lfu`). If an evicted key is requested again soon after, SmartCache computes a time-decayed regret penalty and updates policy weights (`w_lru`, `w_lfu`, clamped to `[0.01, 0.99]`) via exponential weighting.
3. **Traffic Simulators & Benchmark Runner (`src/workloads.py`, `src/simulator.py`):** Seeded generators for four access patterns (`mixed_phases`, `popular_plus_scan`, `shifting_trends`, `viral_spike`) that feed identical request streams into all three engines.
4. **Interactive Web Dashboard (`server.py`, `web/`):** Offline Flask + vanilla HTML/CSS/JS interface (`textContent`/DOM-only rendering) with three views:
   - **Live Race:** Animated SVG hit-rate and AI rule-trust charts with phase dividers and interactive hover tooltips.
   - **Playground:** Interactive 8-slot live memory viewer where you can trigger popular bursts, scan attacks, trend shifts, or custom keys.
   - **Auto Checks:** Runs the 6-scenario verification suite live, including edge cases and a 10,000-access speed benchmark.



## Benchmark Snapshot (Capacity = 20, 3,000 Requests)

| Workload | SmartCache (AI) | LRU | LFU | Final AI Trust (`w_lru` / `w_lfu`) |
| :--- | :---: | :---: | :---: | :---: |
| Real-World Phase Shifts (`mixed_phases`) | **78.1%** | 75.6% | 36.3% | 0.33 / 0.67 |
| Popular + Scan Attack (`popular_plus_scan`) | **44.4%** | 30.3% | 48.8% | 0.04 / 0.96 |
| Changing Trends (`shifting_trends`) | **78.9%** | 80.1% | 7.8% | 0.98 / 0.02 |
| Viral Traffic Spike (`viral_spike`) | **98.3%** | 98.7% | 90.2% | 0.71 / 0.29 |

## Setup & Usage

```bash
git clone [https://github.com/SwapDash2006/smart-cache.git](https://github.com/SwapDash2006/smart-cache.git)
cd smart-cache

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

Start the local web dashboard:

```bash
python server.py
```

Open `http://127.0.0.1:5000` in your browser.

### CLI Benchmark & Tests

```bash
# Run the terminal comparison table across all 4 workloads
python -m src.simulator

# Run all unit and API tests
pytest -v

# Run the 6-scenario verification suite
python tests/verify_engine.py
```

## Project Layout

```text
smart-cache/
├── src/
│   ├── caches.py         # O(1) LRUCache, LFUCache, and SmartCache (LeCaR)
│   ├── workloads.py      # Seeded request stream generators
│   └── simulator.py      # Side-by-side benchmark runner
├── web/                  # Offline vanilla HTML/CSS/JS dashboard & SVG charts
├── tests/                # Unit tests, API tests, and 6-scenario verification suite
├── server.py             # Flask server and JSON API
└── requirements.txt
```
