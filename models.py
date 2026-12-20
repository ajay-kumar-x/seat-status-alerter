from dataclasses import dataclass, field
from typing import List


@dataclass
class TrainQuery:
    train_no: str
    from_station: str
    to_station: str
    journey_date: str
    classes: List[str] = field(default_factory=lambda: ["SL", "3A", "2A", "1A"])
    quota: str = "GN"

    def __post_init__(self):
        self.from_station = self.from_station.upper()
        self.to_station = self.to_station.upper()
        self.quota = self.quota.upper()
        self.classes = [c.upper() for c in self.classes]


@dataclass
class WatchRequest:
    train_no: str
    from_station: str
    to_station: str
    journey_date: str
    chat_id: str
    classes: List[str] = field(default_factory=lambda: ["SL", "3A", "2A", "1A"])
    quota: str = "GN"
    frequency_minutes: int = 30

    def __post_init__(self):
        self.from_station = self.from_station.upper()
        self.to_station = self.to_station.upper()
        self.quota = self.quota.upper()
        self.classes = [c.upper() for c in self.classes]
