import os
import subprocess
import sys
TM_PYTHON = r"C:\Users\rarei\tm-env\Scripts\python.exe"
if os.path.normcase(sys.executable) != os.path.normcase(TM_PYTHON):
    # Started with the wrong Python (e.g. VS Code's play button): restart with the right one
    sys.exit(subprocess.call([TM_PYTHON, os.path.abspath(__file__)]))



import os
from collections import deque

import cv2
import numpy as np

# Folder that contains keras_model.h5 and labels.txt
HERE = r"C:\Users\rarei\Downloads\predict_webcam.py"

# ---- Settings you can tune ----
CONFIDENCE_THRESHOLD = 0.90  # below this the screen says "No product"
MIN_BRIGHTNESS = 25          # average pixel value (0-255); darker than this = "Camera too dark"
SMOOTHING_FRAMES = 5         # average the last N predictions so the label stops flickering
# --------------------------------


def decide(avg_prediction, brightness, class_names,
           threshold=CONFIDENCE_THRESHOLD, min_brightness=MIN_BRIGHTNESS):
    """Return (text, colour) to show on the screen."""
    if avg_prediction is None or brightness < min_brightness:
        return "Camera too dark", (0, 165, 255)

    best = int(np.argmax(avg_prediction))
    confidence = float(avg_prediction[best])
    if confidence < threshold:
        return "No product", (0, 0, 255)

    label = class_names[best] if best < len(class_names) else str(best)
    return f"{label}: {confidence * 100:.0f}%", (0, 255, 0)


def main():
    from keras.models import load_model

    model = load_model(os.path.join(HERE, "keras_model.h5"), compile=False)

    # labels.txt lines look like "0 BRU", "1 OLIVE OIL" ... so drop the leading number
    class_names = []
    with open(os.path.join(HERE, "labels.txt"), "r") as f:
        for line in f:
            line = line.strip()
            if line:
                parts = line.split(" ", 1)
                class_names.append(parts[1] if len(parts) == 2 else parts[0])

    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)  # 0 = laptop camera; try 1 for an external one
    if not camera.isOpened():
        raise RuntimeError("Could not open the camera")

    print("Camera running. Press q in the video window to quit.")
    history = deque(maxlen=SMOOTHING_FRAMES)

    while True:
        ret, frame = camera.read()
        if not ret:
            break

        brightness = float(frame.mean())
        avg = None
        guess = ""

        if brightness >= MIN_BRIGHTNESS:
            # Centre-crop to a square, then resize to 224x224 (same as Teachable Machine does)
            h, w = frame.shape[:2]
            side = min(h, w)
            top, left = (h - side) // 2, (w - side) // 2
            square = frame[top:top + side, left:left + side]
            small = cv2.resize(square, (224, 224), interpolation=cv2.INTER_AREA)

            # OpenCV gives BGR, the model was trained on RGB
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            data = np.asarray(rgb, dtype=np.float32).reshape(1, 224, 224, 3)
            data = (data / 127.5) - 1  # normalise to -1 .. 1

            history.append(model.predict(data, verbose=0)[0])
            avg = np.mean(history, axis=0)

            best = int(np.argmax(avg))
            name = class_names[best] if best < len(class_names) else str(best)
            guess = f"best guess: {name} {avg[best] * 100:.0f}%"
        else:
            history.clear()

        text, colour = decide(avg, brightness, class_names)
        cv2.putText(frame, text, (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 1, colour, 2)
        cv2.putText(frame, guess, (10, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
        cv2.putText(frame, f"brightness: {brightness:.0f}", (10, frame.shape[0] - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        cv2.imshow("Teachable Machine - press q to quit", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    camera.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
    