"""Summarize and clear the single Qwen4 inference slot."""

import json
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from secrets import compare_digest
from threading import Lock
import time
from urllib.parse import urlsplit


class Qwen4Pool:
    def __init__(self, origin, key=None):
        self.address = urlsplit(origin)
        self.headers = {"Authorization": f"Bearer {key}"} if key else {}
        self.action_lock = Lock()

    def authorizes(self, authorization):
        expected = self.headers.get("Authorization")
        return bool(expected) and compare_digest(authorization.encode("utf-8"), expected.encode("utf-8"))

    def read(self, method, path, limit=65536, timeout=3):
        connect = HTTPSConnection if self.address.scheme == "https" else HTTPConnection
        connection = connect(self.address.hostname, self.address.port, timeout=timeout)
        try:
            connection.request(method, path, headers=self.headers)
            response = connection.getresponse()
            body = response.read(limit + 1) if response.status == 200 else b""
            if len(body) > limit:
                raise ValueError("Qwen4 response exceeded the read limit.")
            return response.status, body
        finally:
            connection.close()

    def metrics(self, timeout):
        names = {b"llamacpp:kv_cache_tokens": "cache_tokens", b"llamacpp:requests_deferred": "queued"}
        values = {}
        if self.headers:
            try:
                status, body = self.read("GET", "/metrics", timeout=timeout)
                if status == 200:
                    for line in body.splitlines():
                        name, _, value = line.partition(b" ")
                        if name in names and value.strip().isdigit():
                            values[names[name]] = int(value)
            except (OSError, HTTPException, ValueError):
                pass
        return values

    def snapshot(self, timeout=3):
        try:
            status, body = self.read("GET", "/health?include_slots", limit=8 * 1024 * 1024, timeout=timeout)
            if status != 200:
                return {"error": f"Qwen4 health check returned HTTP {status}."}
            health = json.loads(body)
            active, idle = health["slots_processing"], health["slots_idle"]
            if type(active) is not int or type(idle) is not int or min(active, idle) < 0:
                raise ValueError("Invalid slot counts.")
            # Slot objects can include full prompts. Keep only numeric telemetry.
            slots = []
            for slot in health.get("slots", []):
                slot_id, capacity = slot["id"], slot["n_ctx"]
                if type(slot_id) is not int or type(capacity) is not int or slot_id < 0 or capacity < 1:
                    raise ValueError("Invalid slot information.")
                task = slot.get("id_task")
                slots.append({
                    "id": slot_id, "capacity": capacity,
                    "request_id": task if slot.get("state") and type(task) is int and task >= 0 else None,
                })
            metrics = self.metrics(timeout)
            return {
                "active": active, "idle": idle, "slots": slots,
                "can_clear": active == 0 and idle == 1 and len(slots) == 1 and metrics.get("queued") == 0,
                "control_configured": bool(self.headers), **metrics,
            }
        except TimeoutError:
            return {"error": "Qwen4 slot telemetry timed out.", "delayed": True}
        except (OSError, HTTPException, KeyError, TypeError, ValueError):
            return {"error": "Qwen4 slot telemetry is unavailable."}

    def clear(self):
        if not self.headers:
            return {"error": "Cache control is disabled."}, 403
        if not self.action_lock.acquire(blocking=False):
            return {"error": "A cache clear is already in progress."}, 409
        try:
            state = self.snapshot()
            if "error" in state:
                return state, 503
            if not state["can_clear"]:
                return {"error": "Wait until Qwen4 has one idle slot and no queued requests."}, 409
            slot_id = state["slots"][0]["id"]
            status, body = self.read("POST", f"/slots/{slot_id}?action=erase", timeout=4)
            if status != 200:
                return {"error": f"Qwen4 rejected the cache clear (HTTP {status})."}, 502
            erased = json.loads(body)["n_erased"]
            if type(erased) is not int or erased < 0:
                raise ValueError("Invalid erase result.")
            return {"erased": erased}, 200
        except (OSError, HTTPException, KeyError, TypeError, ValueError):
            return {"error": "Qwen4 did not confirm the cache clear. Check the slot before retrying."}, 502
        finally:
            self.action_lock.release()


def latest_reading(sample, previous):
    if sample.get("delayed") and "sampled_at" in previous:
        return {**previous, "delayed": True, "can_clear": False}
    if "active" in sample:
        return {**sample, "sampled_at": time.monotonic()}
    return sample


def display_reading(reading):
    if not reading or "sampled_at" not in reading:
        return reading
    age = int(time.monotonic() - reading["sampled_at"])
    if age >= 8 or reading.get("delayed"):
        return {**reading, "delayed": True, "age_seconds": age, "can_clear": False}
    return reading
