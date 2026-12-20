from pydantic import BaseModel, validator
from typing import List


class TrainQuery(BaseModel):
    train_no: str
    from_station: str
    to_station: str
    journey_date: str
    classes: List[str] = ["SL", "3A", "2A", "1A"]
    quota: str = "GN"

    @validator("from_station", "to_station", "quota", pre=True)
    def uppercase_str(cls, v):
        return v.upper()

    @validator("classes", pre=True, each_item=True)
    def uppercase_classes(cls, v):
        return v.upper()


class WatchRequest(BaseModel):
    train_no: str
    from_station: str
    to_station: str
    journey_date: str
    classes: List[str] = ["SL", "3A", "2A", "1A"]
    quota: str = "GN"
    chat_id: str
    frequency_minutes: int = 30

    @validator("from_station", "to_station", "quota", pre=True)
    def uppercase_str(cls, v):
        return v.upper()

    @validator("classes", pre=True, each_item=True)
    def uppercase_classes(cls, v):
        return v.upper()
