import os
import subprocess
import sys
TM_PYTHON = r"C:\Users\rarei\tm-env\Scripts\python.exe"
if os.path.normcase(sys.executable) != os.path.normcase(TM_PYTHON):
    # Started with the wrong Python (e.g. VS Code's play button): restart with the right one
    sys.exit(subprocess.call([TM_PYTHON, os.path.abspath(__file__)]))


import os
import cv2
import numpy as np
from keras.models import load_model

# Folder that contains keras_model.h5 and labels.txt
HERE = r"C:\Users\rarei\Downloads\predict_webcam.py"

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

while True:
    ret, frame = camera.read()
    if not ret:
        break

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

    prediction = model.predict(data, verbose=0)[0]
    best = int(np.argmax(prediction))
    label = class_names[best] if best < len(class_names) else str(best)
    confidence = float(prediction[best]) * 100

    text = f"{label}: {confidence:.0f}%"
    cv2.putText(frame, text, (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    cv2.imshow("Teachable Machine - press q to quit", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

camera.release()
cv2.destroyAllWindows()
