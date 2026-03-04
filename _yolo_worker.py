"""
_yolo_worker.py
Runs inside venv_yolo. Called by ocr_pipeline.py via subprocess when
ultralytics is not available in the main environment.
Usage: python _yolo_worker.py <image> <model> <conf> <output_json>
"""
import sys, json
from ultralytics import YOLO

image_path, model_path, conf, out_path = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]

model   = YOLO(model_path)
results = model.predict(source=image_path, conf=conf, verbose=False)

detections = []
for r in results:
    names = r.names
    for box in r.boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        detections.append({
            "label": names[int(box.cls)],
            "bbox":  [int(x1), int(y1), int(x2), int(y2)],
            "conf":  float(box.conf),
        })

with open(out_path, "w") as f:
    json.dump(detections, f)