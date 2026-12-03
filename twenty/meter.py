import threading
from dataclasses import dataclass


@dataclass(frozen=True)
class Call:
    seconds: float
    input_tokens: int
    output_tokens: int


class Meter:
    def __init__(self):
        self.calls: list[Call] = []
        self.lock = threading.Lock()

    def record(self, seconds: float, input_tokens: int, output_tokens: int) -> None:
        with self.lock:
            self.calls.append(Call(seconds, input_tokens, output_tokens))


meter = Meter()
