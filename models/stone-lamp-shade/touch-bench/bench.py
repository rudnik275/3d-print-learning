#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyserial"]
# ///
"""Уровни касаний в браузере: читает плату по USB и отдаёт http://localhost:8733"""
import argparse, glob, json, queue, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import serial

PAGE = Path(__file__).with_name("page.html")
clients, lock = set(), threading.Lock()
state = {"hello": None, "port": None}
link = {"ser": None}


def publish(msg):
    with lock:
        for q in clients:
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass  # вкладка в фоне отстала — пропускаем кадр


def find_port():
    for pat in ("usbserial*", "usbmodem*", "wchusbserial*", "SLAB*"):
        hit = sorted(glob.glob(f"/dev/cu.{pat}"))
        if hit:
            return hit[0]


def reader(fixed):
    while True:
        port = fixed or find_port()
        if not port:
            time.sleep(0.5)
            continue
        try:
            ser = serial.Serial(port, 115200, timeout=1)
            try:
                ser.dtr = ser.rts = False  # иначе плата может висеть в сбросе
            except OSError:
                pass  # порт без этих линий
            link["ser"], state["port"] = ser, port
            publish({"link": port})
            while True:
                line = ser.readline()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue  # мусор загрузчика и обрезанные строки
                if not isinstance(msg, dict):
                    continue
                if "chip" in msg:
                    state["hello"] = msg
                publish(msg)
        except (serial.SerialException, OSError):
            link["ser"], state["port"], state["hello"] = None, None, None
            publish({"link": None})
            time.sleep(0.7)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/stream":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            q = queue.Queue(maxsize=200)
            q.put({"link": state["port"]})
            if state["hello"]:
                q.put(state["hello"])
            with lock:
                clients.add(q)
            try:
                while True:
                    try:
                        data = json.dumps(q.get(timeout=5))
                        self.wfile.write(f"data: {data}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                with lock:
                    clients.discard(q)
        else:
            self.send_error(404)

    def do_POST(self):
        ser = link["ser"]
        ok = self.path == "/calibrate" and ser is not None
        if ok:
            try:
                ser.write(b"c")
            except (serial.SerialException, OSError):
                ok = False
        self.send_response(204 if ok else 503)
        self.end_headers()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="порт платы; по умолчанию первый найденный")
    ap.add_argument("--http", type=int, default=8733)
    a = ap.parse_args()
    threading.Thread(target=reader, args=(a.port,), daemon=True).start()
    print(f"http://localhost:{a.http}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.http), Handler).serve_forever()
