FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y python3 python3-pip ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/xiooy
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt
COPY app.py .
RUN mkdir -p /var/lib/xiooy/downloads
EXPOSE 8080
CMD ["gunicorn","--bind","127.0.0.1:8080","--workers","2","--threads","4","--timeout","3600","app:app"]
