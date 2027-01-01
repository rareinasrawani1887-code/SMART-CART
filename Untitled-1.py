

import json
import os
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

import navigation
from products import PRODUCTS
from scale import Scale

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- Settings you can tune ----
CAMERA_SOURCE = 0            # 0 = laptop camera, 1 = external, or a phone-camera URL string
CONFIDENCE_THRESHOLD = 0.90  # below this the model's guess is ignored
MIN_BRIGHTNESS = 25          # darker than this = "Camera too dark"
SMOOTHING_FRAMES = 5         # average the last N predictions
STABLE_FRAMES = 8            # same product this many frames in a row before we trust it
CLEAR_FRAMES = 15            # product must leave the view this long before the same one can be added again
PENDING_TIMEOUT = 10         # seconds to wait for the weight to match after a product is seen
USE_SCALE = True             # False = add items on recognition alone (for testing without Arduino)
COM_PORT = None              # e.g. "COM5". None = find the Arduino automatically
WEIGHT_TOLERANCE_G = 15      # allowed weight error in grams ...
WEIGHT_TOLERANCE_PCT = 0.10  # ... or this fraction of the item's weight, whichever is bigger
WEB_PORT = 8000
# --------------------------------

scale = None


def tolerance(grams):
    return max(WEIGHT_TOLERANCE_G, WEIGHT_TOLERANCE_PCT * grams)


class Cart:
    def __init__(self):
        self.lock = threading.RLock()
        self.items = {}              # product key -> quantity
        self.status = "Starting..."
        self.kind = "info"           # info | wait | ok | error
        self.pending = ""
        self.detected = ""
        self.nav_message = ""
        self.nav_busy = False

    def set_status(self, text, kind="info"):
        self.status, self.kind = text, kind
        print(f"[{kind}] {text}")

    def add(self, key):
        with self.lock:
            self.items[key] = self.items.get(key, 0) + 1

    def remove(self, key):
        with self.lock:
            if key in self.items:
                self.items[key] -= 1
                if self.items[key] <= 0:
                    del self.items[key]

    def clear(self):
        with self.lock:
            self.items.clear()
        self.set_status("Cart cleared", "info")

    def expected_weight(self):
        with self.lock:
            return sum(PRODUCTS[k]["weight_g"] * q for k, q in self.items.items())

    def total(self):
        with self.lock:
            return sum(PRODUCTS[k]["price"] * q for k, q in self.items.items())

    def snapshot(self, scale):
        with self.lock:
            rows = [{"key": k, "name": k.title(), "qty": q,
                     "price": PRODUCTS[k]["price"], "weight_g": PRODUCTS[k]["weight_g"],
                     "line_total": PRODUCTS[k]["price"] * q}
                    for k, q in self.items.items()]
            expected = self.expected_weight()
            connected = bool(scale and scale.connected)
            measured = round(scale.weight, 1) if connected else None
            weight_ok = None
            if connected and not self.pending:
                weight_ok = abs(measured - expected) <= tolerance(expected)
            return {
                "items": rows, "total": self.total(),
                "expected_weight": expected, "measured_weight": measured,
                "scale_connected": connected, "weight_ok": weight_ok,
                "status": self.status, "kind": self.kind,
                "pending": self.pending, "detected": self.detected,
                "nav_message": self.nav_message, "nav_busy": self.nav_busy,
            }


cart = Cart()


# ---------- Voice navigation (runs in its own thread) ----------
def start_voice():
    if cart.nav_busy:
        return
    cart.nav_busy = True

    def job():
        try:
            navigation.ask_and_answer(lambda m: setattr(cart, "nav_message", m))
        except Exception as e:
            cart.nav_message = f"Voice error: {e}"
        finally:
            cart.nav_busy = False

    threading.Thread(target=job, daemon=True).start()


# ---------- Web server ----------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _reply(self, body, ctype="application/json", code=200):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                self._reply(f.read(), "text/html; charset=utf-8")
        elif path == "/api/state":
            self._reply(json.dumps(cart.snapshot(scale)))
        else:
            self._reply("not found", "text/plain", 404)

    def do_POST(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if url.path == "/api/voice":
            start_voice()
        elif url.path == "/api/tare" and scale:
            scale.tare()
        elif url.path == "/api/remove":
            cart.remove(q.get("item", [""])[0])
        elif url.path == "/api/clear":
            cart.clear()
        self._reply('{"ok": true}')


# ---------- Main: camera loop ----------
def main():
    global scale
    from keras.models import load_model

    model = load_model(os.path.join(HERE, "keras_model.h5"), compile=False)

    class_names = []
    with open(os.path.join(HERE, "labels.txt"), "r") as f:
        for line in f:
            line = line.strip()
            if line:
                parts = line.split(" ", 1)
                class_names.append(parts[1] if len(parts) == 2 else parts[0])

    for n in class_names:
        if n.lower() not in PRODUCTS:
            print(f"WARNING: '{n}' is in labels.txt but missing from products.py")

    if USE_SCALE:
        scale = Scale(COM_PORT)
        if not scale.connect():
            print("WARNING: Arduino not found - running WITHOUT the weight check")
            scale = None

    server = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Cart page: http://localhost:{WEB_PORT}")

    if isinstance(CAMERA_SOURCE, int):
        camera = cv2.VideoCapture(CAMERA_SOURCE, cv2.CAP_DSHOW)
    else:
        camera = cv2.VideoCapture(CAMERA_SOURCE)
    if not camera.isOpened():
        raise RuntimeError("Could not open the camera")

    history = deque(maxlen=SMOOTHING_FRAMES)
    last_label, same_count, clear_count, blocked_label = None, 0, 0, None
    pending = None   # {"key": ..., "started": ...} while waiting for the weight to confirm
    cart.set_status("Ready - show a product to the camera", "info")

    while True:
        ret, frame = camera.read()
        if not ret:
            break

        brightness = float(frame.mean())
        label, conf = None, 0.0

        if brightness >= MIN_BRIGHTNESS:
            h, w = frame.shape[:2]
            side = min(h, w)
            top, left = (h - side) // 2, (w - side) // 2
            square = frame[top:top + side, left:left + side]
            small = cv2.resize(square, (224, 224), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            data = np.asarray(rgb, dtype=np.float32).reshape(1, 224, 224, 3)
            data = (data / 127.5) - 1

            history.append(model.predict(data, verbose=0)[0])
            avg = np.mean(history, axis=0)
            best = int(np.argmax(avg))
            conf = float(avg[best])
            if conf >= CONFIDENCE_THRESHOLD and best < len(class_names):
                label = class_names[best].lower()
        else:
            history.clear()

        # --- how long has the same product been in view? ---
        if label:
            same_count = same_count + 1 if label == last_label else 1
            clear_count = 0
        else:
            same_count = 0
            clear_count += 1
            if clear_count >= CLEAR_FRAMES:
                blocked_label = None
        last_label = label
        cart.detected = f"{label.title()} ({conf * 100:.0f}%)" if label else ""

        # --- a new product has been seen clearly ---
        if pending is None and label and label != blocked_label and same_count >= STABLE_FRAMES:
            blocked_label = label
            if label not in PRODUCTS:
                cart.set_status(f"{label.title()} recognised but missing from products.py", "error")
            elif scale is None:
                cart.add(label)
                cart.set_status(f"Added {label.title()} (no weight check)", "ok")
            else:
                pending = {"key": label, "started": time.time()}
                cart.pending = label.title()
                cart.set_status(f"Detected {label.title()} - place it in the cart", "wait")

        # --- wait for the weight to confirm it ---
        if pending is not None:
            info = PRODUCTS[pending["key"]]
            cart_weight = cart.expected_weight()
            expected = cart_weight + info["weight_g"]
            measured = scale.weight
            if scale.stable() and abs(measured - expected) <= tolerance(info["weight_g"]):
                cart.add(pending["key"])
                cart.set_status(f"Added {pending['key'].title()} - weight verified", "ok")
                pending, cart.pending = None, ""
            elif time.time() - pending["started"] > PENDING_TIMEOUT:
                delta = measured - cart_weight
                if abs(delta) < 5:
                    msg = "No weight change - the item was not placed in the cart"
                else:
                    msg = (f"Weight mismatch: expected {info['weight_g']} g, "
                           f"measured {delta:.0f} g - item NOT added")
                cart.set_status(msg, "error")
                pending, cart.pending = None, ""

        # --- draw on the video window ---
        colours = {"ok": (0, 200, 0), "wait": (0, 165, 255), "error": (0, 0, 255), "info": (255, 255, 255)}
        cv2.putText(frame, cart.status[:55], (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, colours[cart.kind], 2)
        cv2.putText(frame, f"seeing: {cart.detected or '-'}", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
        wtext = f"scale: {scale.weight:.0f} g" if scale else "scale: not connected"
        cv2.putText(frame, f"{wtext} | cart: Rs {cart.total()} | q v t c", (10, frame.shape[0] - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        cv2.imshow("Smart cart", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        elif key == ord("v"):
            start_voice()
        elif key == ord("t") and scale:
            scale.tare()
        elif key == ord("c"):
            cart.clear()

    camera.release()
    cv2.destroyAllWindows()
    server.shutdown()
    if scale:
        scale.close()


if __name__ == "__main__":
    main()