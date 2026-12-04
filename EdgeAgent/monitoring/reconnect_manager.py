"""Exponential backoff reconnect manager for Edge Agent camera streams."""


class ReconnectManager:
    def __init__(self, base_delay_s: float = 2.0, max_delay_s: float = 60.0) -> None:
        self.base_delay_s = base_delay_s
        self.max_delay_s = max_delay_s
        self._failures: dict[str, int] = {}

    def record_failure(self, camera_id: str) -> float:
        count = self._failures.get(camera_id, 0) + 1
        self._failures[camera_id] = count
        return min(self.max_delay_s, self.base_delay_s * (2 ** (count - 1)))

    def record_success(self, camera_id: str) -> None:
        self._failures.pop(camera_id, None)

    def failure_count(self, camera_id: str) -> int:
        return self._failures.get(camera_id, 0)
