import os
import multiprocessing
from dataclasses import dataclass

@dataclass
class CapacityPlan:
    max_workers: int
    max_llm_inflight: int

def _get_total_ram_mb() -> int | None:
    # Linux: /proc/meminfo
    try:
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return kb // 1024
    except Exception:
        pass

    # Windows/macOS: not reliably available in stdlib
    return None

def compute_capacity() -> CapacityPlan:
    cpu = max(1, multiprocessing.cpu_count())
    ram_mb = _get_total_ram_mb()  # may be None on Windows

    # Baseline rules (safe defaults)
    # - PDF parsing + JSON + Neo4j writes: moderate CPU
    # - LLM calls: network-bound, but rate-limited
    if ram_mb is None:
        # Windows dev box: choose conservative CPU-based plan
        max_workers = min(8, max(2, cpu))
        max_llm = min(6, max(2, cpu // 2))
        return CapacityPlan(max_workers=max_workers, max_llm_inflight=max_llm)

    # RAM-aware sizing (Linux server)
    # Roughly keep at most 1-2 workers per CPU, but cap by RAM
    # (Assume 300–500MB per concurrent resume pipeline as a safe estimate.)
    ram_cap_workers = max(2, min(32, ram_mb // 400))
    cpu_cap_workers = max(2, min(32, cpu * 2))
    max_workers = max(2, min(ram_cap_workers, cpu_cap_workers))

    # LLM inflight should usually be lower than worker threads to avoid 429s
    max_llm_inflight = max(2, min(16, max_workers))

    return CapacityPlan(max_workers=max_workers, max_llm_inflight=max_llm_inflight)
