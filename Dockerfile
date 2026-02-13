FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py .

# Don't copy .env into image - mount it at runtime
# docker run --env-file .env polymarket-bot

CMD ["python", "-u", "bot.py"]
