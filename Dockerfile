FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 10001 gauge && mkdir /app/.local && chown gauge /app/.local
COPY app.py model.py ./
COPY web/ ./web/
USER gauge
EXPOSE 8000
ENTRYPOINT ["python","app.py","--container"]
