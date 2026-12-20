import asyncio
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from threading import Thread
from models import TrainQuery, WatchRequest
from irctc_scraper import fetch_availability, get_cookies
from watcher import add_watch, remove_watch, list_watches
from bot import poll_bot


_loop: asyncio.AbstractEventLoop = None


def run_async(coro):
    future = asyncio.run_coroutine_threadsafe(coro, _loop)
    return future.result()


class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        print(f"[HTTP] {args[0]} {args[1]}")

    def send_json(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length)) if length else {}

    def do_GET(self):
        if self.path == "/":
            self.send_json(200, {"message": "Indian Train Ticket Availability API"})
        elif self.path == "/watch":
            self.send_json(200, list_watches())
        else:
            self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        body = self.read_body()
        if self.path == "/availability":
            try:
                q = TrainQuery(
                    train_no=body["train_no"],
                    from_station=body["from_station"],
                    to_station=body["to_station"],
                    journey_date=body["journey_date"],
                    classes=body.get("classes", ["SL", "3A", "2A", "1A"]),
                    quota=body.get("quota", "GN")
                )
                data = run_async(fetch_availability(
                    q.train_no, q.from_station, q.to_station,
                    q.journey_date, q.classes, q.quota
                ))
                trains = data.get("trainBtwnStnsList", [])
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
                                {"date": d["availablityDate"], "status": d["availablityStatus"]}
                                for d in cls.get("avlDayList", [])
                            ]
                        })
                self.send_json(200, result)
            except Exception as e:
                self.send_json(502, {"error": str(e)})

        elif self.path == "/watch":
            try:
                req = WatchRequest(
                    train_no=body["train_no"],
                    from_station=body["from_station"],
                    to_station=body["to_station"],
                    journey_date=body["journey_date"],
                    chat_id=body["chat_id"],
                    classes=body.get("classes", ["SL", "3A", "2A", "1A"]),
                    quota=body.get("quota", "GN"),
                    frequency_minutes=body.get("frequency_minutes", 30)
                )
                watch_id = add_watch(
                    req.train_no, req.from_station, req.to_station,
                    req.journey_date, req.classes, req.quota,
                    req.chat_id, req.frequency_minutes
                )
                self.send_json(200, {"watch_id": watch_id, "message": f"Watching every {req.frequency_minutes} min"})
            except Exception as e:
                self.send_json(502, {"error": str(e)})
        else:
            self.send_json(404, {"error": "Not found"})

    def do_DELETE(self):
        if self.path.startswith("/watch/"):
            watch_id = self.path.split("/watch/")[1]
            if remove_watch(watch_id):
                self.send_json(200, {"message": f"Watch {watch_id} stopped"})
            else:
                self.send_json(404, {"error": "Watch not found"})
        else:
            self.send_json(404, {"error": "Not found"})


async def main():
    global _loop
    _loop = asyncio.get_running_loop()

    await get_cookies()
    asyncio.create_task(poll_bot(add_watch, remove_watch, list_watches))

    server = HTTPServer(("0.0.0.0", 8000), Handler)
    print("Server running on http://0.0.0.0:8000")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, server.serve_forever)


if __name__ == "__main__":
    asyncio.run(main())
