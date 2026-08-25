FROM ubuntu:20.04

ENV PYTHONUNBUFFERED 1

ARG DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y python3 python3-pip

COPY app /app

ENV PATH="${PATH}:/app"

WORKDIR /app

RUN pip3 install -r requirements.txt

STOPSIGNAL SIGINT

CMD ["python3 /app/main.py"]
