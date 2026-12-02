
import logging
import os

import numpy as np
from openwakeword.model import Model

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("WakeWordTest")

MODEL_PATH = "hey_cookbook.onnx"

logger.info("Starting wake-word model test")

if not os.path.exists(MODEL_PATH):
    logger.error("Model not found: %s", MODEL_PATH)
    raise FileNotFoundError(MODEL_PATH)

logger.info("Loading custom wake-word model...")

try:
    model = Model(
        wakeword_model_paths=[MODEL_PATH]
    )
    logger.info("Wake-word model loaded successfully!")

    logger.info("Loaded models: %s", model.models.keys())

    audio_frame = np.zeros(1280, dtype=np.int16)
    logger.info("Model predictions: %s", model.predict(audio_frame))

except Exception:
    logger.exception("Failed to load wake-word model")
    raise

logger.info("Model-loading test complete!")