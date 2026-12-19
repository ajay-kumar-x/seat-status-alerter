from fastapi import FastAPI, HTTPException
from contextlib import asynccontextmanager
import asyncio
from models import TrainQuery, WatchRequest
from irctc_scraper import fetch_availability, get_cookies
from watcher import add_watch, remove_watch, list_watches
from bot import poll_bot


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_cookies()  # warm up browser + fetch Akamai cookies on startup
    asyncio.create_task(poll_bot(add_watch, remove_watch, list_watches))  # start Telegram bot polling
    yield


app = FastAPI(title="Indian Train Ticket Availability", lifespan=lifespan)


@app.get("/")
async def home():
    return {"message": "Indian Train Ticket Availability API"}


@app.post("/availability")
async def check_availability(query: TrainQuery):
    try:
        data = await fetch_availability(
            query.train_no, query.from_station, query.to_station,
            query.journey_date, query.classes, query.quota
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

    trains = data.get("trainBtwnStnsList", [])
    if not trains:
        raise HTTPException(status_code=404, detail="No trains found")

    result = []
    for train in trains:
        for cls in train.get("classAvlDTO", []):
            result.append({
                "train_no": train["trainNumber"],
                "from": train["fromStnCode"],
                "to": train["toStnCode"],
                "class": cls["enqClass"],
                "total_fare": cls["totalFare"],
                "availability": [
                    {"date": day["availablityDate"], "status": day["availablityStatus"]}
                    for day in cls.get("avlDayList", [])
                ]
            })
    return result


@app.post("/watch")
async def start_watch(req: WatchRequest):
    watch_id = add_watch(
        req.train_no, req.from_station, req.to_station,
        req.journey_date, req.classes, req.quota,
        req.chat_id, req.frequency_minutes
    )
    return {
        "watch_id": watch_id,
        "message": f"Watching train {req.train_no} every {req.frequency_minutes} min. Updates sent to Telegram."
    }


@app.get("/watch")
async def get_watches():
    return list_watches()


@app.delete("/watch/{watch_id}")
async def stop_watch(watch_id: str):
    if not remove_watch(watch_id):
        raise HTTPException(status_code=404, detail="Watch not found")
    return {"message": f"Watch {watch_id} stopped"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
