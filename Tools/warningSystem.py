from ultralytics import YOLO
import logging
import time

Model = None

# what to look for in the image: (how big the issue is, what to tell the user)
Issues = {
    "fire": ("big", "There is fire in the kitchen, turn off the heat right away."),
    "smoke": ("big", "I can see smoke, check if something is burning."),
    "burnt food": ("big", "The food looks burnt, take it off the heat."),
    "pot boiling over": ("small", "The pot is boiling over, turn the heat down."),
    "spilled liquid": ("small", "Something got spilled, wipe it up so you don't slip."),
}


def CheckForIssues(ImagePath) -> list:
    global Model
    logging.info(f"Started checking image for issues")
    StartTime = time.time()

    if not isinstance(ImagePath, str):
        logging.error(f"ImagePath must be a str; got: {type(ImagePath)}")
        raise ValueError("ImagePath must be an str.")

    if Model is None:
        Model = YOLO("yolov8x-worldv2.pt")
        Model.set_classes(list(Issues))

    Found = set()
    for Result in Model.predict(ImagePath, conf=0.25, verbose=False):
        for Box in Result.boxes or []:
            Found.add(Model.names[int(Box.cls[0])])

    logging.info(f"Completed, time: {time.time()-StartTime}; found: {Found}")
    return [(Issue, Issues[Issue][0]) for Issue in Found]


def GetWarningText(ImagePath) -> str:
    # only the big issues get turned into text so the user isn't interrupted all the time
    Messages = [
        Issues[Issue][1] for Issue, Size in CheckForIssues(ImagePath) if Size == "big"
    ]
    return " ".join(Messages)
