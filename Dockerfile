FROM python:3.12-slim
WORKDIR /game
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HUNTER_DB=/data/players.sqlite
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001:10001 /data
COPY --chown=10001:10001 server.py multiplayer.py game.html test_server.py test_multi.py ./
USER 10001:10001
RUN python -m unittest
CMD ["python","server.py"]
