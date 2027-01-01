import threading
import time
from collections import deque

import serial
from serial.tools import list_ports


class Scale:
    """Reads weight (in grams) from the Arduino + HX711 over USB serial."""

    def __init__(self, port=None, baud=115200, window=4, stable_range=4.0):
        self.port = port
        self.baud = baud
        self.stable_range = stable_range      # grams the readings may vary and still be "stable"
        self.history = deque(maxlen=window)
        self.last_update = 0.0
        self.connected = False
        self.ser = None

    def _find_port(self):
        for p in list_ports.comports():
            text = f"{p.description} {p.manufacturer}".lower()
            if any(k in text for k in ("arduino", "ch340", "usb serial", "usb-serial")):
                return p.device
        return None

    def connect(self):
        port = self.port or self._find_port()
        if not port:
            return False
        try:
            self.ser = serial.Serial(port, self.baud, timeout=1)
        except serial.SerialException as e:
            print("Could not open", port, "-", e, "(is the Arduino Serial Monitor still open?)")
            return False
        time.sleep(2)  # the Uno resets when the port opens
        self.connected = True
        threading.Thread(target=self._read_loop, daemon=True).start()
        print("Arduino connected on", port)
        return True

    def _read_loop(self):
        while self.connected:
            try:
                line = self.ser.readline().decode(errors="ignore").strip()
            except (serial.SerialException, OSError):
                self.connected = False
                print("Arduino disconnected")
                break
            if line.startswith("W:"):
                try:
                    self.history.append(float(line[2:]))
                    self.last_update = time.time()
                except ValueError:
                    pass
            elif line:
                print("[Arduino]", line)

    @property
    def weight(self):
        h = list(self.history)
        return sum(h) / len(h) if h else 0.0

    def stable(self):
        h = list(self.history)
        return (self.connected
                and len(h) == self.history.maxlen
                and max(h) - min(h) <= self.stable_range
                and time.time() - self.last_update < 2)

    def send(self, text):
        if self.connected:
            self.ser.write((text + "\n").encode())

    def tare(self):
        self.send("T")
        self.history.clear()

    def close(self):
        self.connected = False
        if self.ser:
            self.ser.close()
