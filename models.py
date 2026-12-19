from pydantic import BaseModel, field_validator
from typing import List


class TrainQuery(BaseModel):
    train_no: str
    from_station: str
    to_station: str
    journey_date: str
    classes: List[str] = ["SL", "3A", "2A", "1A"]
    quota: str = "GN"

    @field_validator("from_station", "to_station", "quota", mode="before")
    @classmethod
    def uppercase_str(cls, v):
        return v.upper()

    @field_validator("classes", mode="before")
    @classmethod
    def uppercase_classes(cls, v):
        return [c.upper() for c in v]


class WatchRequest(BaseModel):
    train_no: str
    from_station: str
    to_station: str
    journey_date: str
    classes: List[str] = ["SL", "3A", "2A", "1A"]
    quota: str = "GN"
    chat_id: str
    frequency_minutes: int = 30

    @field_validator("from_station", "to_station", "quota", mode="before")
    @classmethod
    def uppercase_str(cls, v):
        return v.upper()

    @field_validator("classes", mode="before")
    @classmethod
    def uppercase_classes(cls, v):
        return [c.upper() for c in v]
