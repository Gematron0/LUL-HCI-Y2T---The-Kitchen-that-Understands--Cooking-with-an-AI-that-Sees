# this file contains AI

from ultralytics import YOLO
from ultralytics.engine.results import Results as YOLOResults
import logging
import threading
import time
import streamlit as st

_ModelName = "yolov8x-worldv2.pt"
_Model = None
_ModelLock = threading.Lock()  # the model is shared, and set_classes + predict must not be mixed up between two scans


@st.cache_resource(show_spinner=False)
def downlodeIngredientScannerModel() -> None:
    Start = time.time()
    logging.info(f"Downloading yolov8x-worldv2.pt")
    YOLO("yolov8x-worldv2.pt")
    logging.info(f"DownLode compleat; time: {time.time()-Start}")
    return None


def _GetModel():
    """The model is big, so it is loaded once and then kept (before, every scan loaded it again)."""
    global _Model
    if _Model is None:
        _Model = YOLO(_ModelName)
    return _Model


def ImageToIngredientScanner(ImagePath, TargetIngredients) -> set:
    logging.info(f"Started Image to ingredient scanning")
    StartTime = time.time()

    try:
        TargetIngredients = list(TargetIngredients)
    except TypeError:
        pass  # not something to loop over: the check below gives the error

    if not isinstance(TargetIngredients, list):
        logging.error(
            f"TargetIngredients must be a list; got: {type(TargetIngredients)}"
        )
        raise ValueError("TargetIngredients must be an list.")

    if not isinstance(ImagePath, str):
        logging.error(f"ImagePath must be a str; got: {type(ImagePath)}")
        raise ValueError("ImagePath must be an str.")

    if not TargetIngredients:  # nothing to look for (the model can not take an empty list)
        return set()

    with _ModelLock:
        model = _GetModel()

        set_classes = model.set_classes
        if set_classes is None:
            raise RuntimeError("The loaded model does not support setting classes.")

        set_classes(TargetIngredients)
        Predictions = model.predict(ImagePath, conf=0.15, iou=0.5, agnostic_nms=False)

        logging.debug(f"AI results: {Predictions}")

        FoundIngredient = set()
        for result in Predictions:
            if not isinstance(result, YOLOResults):
                raise TypeError(f"Expected YOLO results, got {type(result).__name__}.")

            if result.boxes is not None:
                for box in result.boxes:
                    cls_id = int(box.cls[0])
                    name = model.names[cls_id]
                    conf = float(box.conf[0])
                    logging.debug(f"{name}: {conf:.2%}")

                    FoundIngredient.add(name)

    logging.info(f"Completed, time: {time.time()-StartTime}")
    logging.info(f"cleaned up results: {FoundIngredient}")
    return FoundIngredient
