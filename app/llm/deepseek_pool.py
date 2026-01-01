import threading
import time
from typing import Any, Dict, List, Optional

from app.llm.deepseek_client import DeepSeekClient


class DeepSeekPool:
    def __init__(self, api_keys: List[str], model_name: str, per_key_concurrency: int = 2):
        if not api_keys:
            raise ValueError("No DeepSeek API keys configured")

        self.clients = [DeepSeekClient(api_key=k, model_name=model_name) for k in api_keys]
        self.sems = [threading.BoundedSemaphore(per_key_concurrency) for _ in api_keys]

        self._rr = 0
        self._lock = threading.Lock()

    def _pick_index(self) -> int:
        with self._lock:
            i = self._rr
            self._rr = (self._rr + 1) % len(self.clients)
            return i

    def _acquire_any(self) -> int:
        # fast path: try a few times non-blocking
        for _ in range(len(self.clients) * 2):
            i = self._pick_index()
            if self.sems[i].acquire(blocking=False):
                return i

        # slow path: block until any semaphore is available
        while True:
            for i in range(len(self.clients)):
                if self.sems[i].acquire(blocking=False):
                    return i
            time.sleep(0.02)

    def extract_resume(self, resume_text: str) -> Dict[str, Any]:
        i = self._acquire_any()
        try:
            return self.clients[i].extract_resume(resume_text)
        finally:
            self.sems[i].release()

    def extract_jd_requirements(self, jd_text: str) -> Dict[str, Any]:
        i = self._acquire_any()
        try:
            return self.clients[i].extract_jd_requirements(jd_text)
        finally:
            self.sems[i].release()
