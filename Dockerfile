FROM mcr.microsoft.com/playwright/python:v1.66.1-jammy

WORKDIR /app

RUN apt-get update && apt-get install -y xvfb && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD Xvfb :99 -screen 0 1280x800x24 -ac & sleep 2 && DISPLAY=:99 python main.py
