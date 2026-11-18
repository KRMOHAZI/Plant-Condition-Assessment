"""CPU inference for the portable app, using exported PyTorch weights."""

import json

import numpy as np
import onnxruntime as ort
from PIL import Image

MEAN = np.array((0.485, 0.456, 0.406), dtype=np.float32)
STD = np.array((0.229, 0.224, 0.225), dtype=np.float32)


class OnnxPredictor:
    def __init__(self, path):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        try:
            self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        except Exception as error:
            raise RuntimeError(f"Unable to open ONNX model {path}") from error
        metadata = self.session.get_modelmeta().custom_metadata_map
        self.labels = json.loads(metadata["labels"])
        self.image_size = int(metadata["image_size"])

    def predict(self, image):
        size = self.image_size
        rgb = image.resize((size, size), Image.Resampling.BILINEAR)
        normalized = (np.asarray(rgb, dtype=np.float32) / 255 - MEAN) / STD
        batch = np.ascontiguousarray(normalized.transpose(2, 0, 1)[None])
        try:
            logits = self.session.run(["logits"], {"image": batch})[0][0]
        except Exception as error:
            raise RuntimeError("Unable to run ONNX model") from error
        scores = np.exp(logits - logits.max())
        scores /= scores.sum()
        return [(self.labels[index], float(scores[index])) for index in np.argsort(-scores)]
