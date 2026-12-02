
import onnxruntime as ort
import logging
import os
import json

# -----------------------------------
# LOGGING
# -----------------------------------

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("ModelInspector")


# -----------------------------------
# MODEL LOCATION
# -----------------------------------

MODEL_PATH = "hey_cookbook.onnx"

logger.info("Starting ONNX model inspection")

if not os.path.exists(MODEL_PATH):
    logger.error("Model not found: %s", MODEL_PATH)
    raise FileNotFoundError(MODEL_PATH)


# -----------------------------------
# LOAD MODEL
# -----------------------------------

logger.info("Loading ONNX model...")

session = ort.InferenceSession(
    MODEL_PATH,
    providers=["CPUExecutionProvider"]
)

logger.info("Model loaded successfully")


# -----------------------------------
# MODEL INFORMATION
# -----------------------------------

logger.info("Model providers: %s", session.get_providers())

logger.info("Inspecting model inputs...")

for index, input_meta in enumerate(session.get_inputs()):

    logger.info("------------------------------")
    logger.info("INPUT %s", index)
    logger.info("Name: %s", input_meta.name)
    logger.info("Shape: %s", input_meta.shape)
    logger.info("Type: %s", input_meta.type)


logger.info("Inspecting model outputs...")

for index, output_meta in enumerate(session.get_outputs()):

    logger.info("------------------------------")
    logger.info("OUTPUT %s", index)
    logger.info("Name: %s", output_meta.name)
    logger.info("Shape: %s", output_meta.shape)
    logger.info("Type: %s", output_meta.type)


# -----------------------------------
# MODEL METADATA
# -----------------------------------

logger.info("Inspecting model metadata...")

metadata = session.get_modelmeta()

logger.info("Producer: %s", metadata.producer_name)
logger.info("Graph name: %s", metadata.graph_name)
logger.info("Description: %s", metadata.description)
logger.info("Version: %s", metadata.version)

logger.info("Custom metadata:")

for key, value in metadata.custom_metadata_map.items():
    logger.info("%s: %s", key, value)


logger.info("Model inspection complete!")
