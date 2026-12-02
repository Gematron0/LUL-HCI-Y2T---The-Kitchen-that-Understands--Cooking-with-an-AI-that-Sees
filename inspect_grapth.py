
import onnx
import logging
import os

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("ModelGraphInspector")

MODEL_PATH = "hey_cookbook.onnx"

logger.info("Starting ONNX graph inspection")

if not os.path.exists(MODEL_PATH):
    logger.error("Model not found: %s", MODEL_PATH)
    raise FileNotFoundError(MODEL_PATH)

logger.info("Loading ONNX model...")
model = onnx.load(MODEL_PATH)

logger.info("Model loaded successfully")
logger.info("IR version: %s", model.ir_version)
logger.info("Opset imports: %s", model.opset_import)

logger.info("Inspecting graph nodes...")

for index, node in enumerate(model.graph.node):
    logger.info("--------------------------------")
    logger.info("NODE %s", index)
    logger.info("Operation: %s", node.op_type)
    logger.info("Name: %s", node.name)
    logger.info("Inputs: %s", list(node.input))
    logger.info("Outputs: %s", list(node.output))

logger.info("--------------------------------")
logger.info("Inspecting initializers...")

for initializer in model.graph.initializer:
    logger.info(
        "Initializer: %s | Dimensions: %s | Data type: %s",
        initializer.name,
        list(initializer.dims),
        initializer.data_type
    )

logger.info("Graph inspection complete!")
