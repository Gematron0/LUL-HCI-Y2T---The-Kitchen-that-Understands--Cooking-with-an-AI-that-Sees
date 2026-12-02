
import logging
import inspect
import openwakeword

from openwakeword.model import Model
from openwakeword.utils import AudioFeatures

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("OpenWakeWordDiagnostic")

logger.info("Checking openWakeWord installation")

logger.info(
    "openWakeWord version: %s",
    getattr(openwakeword, "__version__", "Not available")
)

logger.info(
    "Installed package location: %s",
    openwakeword.__file__
)

logger.info(
    "Model constructor: %s",
    inspect.signature(Model.__init__)
)

logger.info(
    "AudioFeatures constructor: %s",
    inspect.signature(AudioFeatures.__init__)
)

logger.info("Diagnostic complete")
