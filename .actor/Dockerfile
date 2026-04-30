FROM --platform=linux/amd64 apify/actor-python:3.13
ENV PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

COPY . ./
RUN pip install -e . --quiet --no-cache-dir

CMD ["python3", "-u", "-m", "src.main"]
