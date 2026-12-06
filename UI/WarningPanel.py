# this file contains AI

"""
Warning system of the kitchen app, everything that warns the cook is in this file.

What the cooking screen already uses:
    Issues              the hazards the camera looks for, {name: (size, message)}
    CheckForIssues(p)   [(name, size)] of the hazards in the picture at path p
    GetWarningText(p)   the text for the "big" ones
    IsDangerousStep(t)  True if a step has something hot or sharp in it (the warning sign next to a step)

The rest works with the recipe and its steps:
    WarningSystem       SetUserAllergens -> StartRecipe -> StartStep -> Update (every 1-2 seconds) -> RenderWarnings

Update returns the warnings worst first. INFO is only shown on screen, WARNING and CRITICAL can be spoken,
but only one warning per update has ShouldSpeak = True so we don't talk over the cook.

No warning doesn't mean the food is safe. The allergen check only uses Allergen.json and a keyword list,
and the camera part is a guess.
"""

import logging
import re
import threading
import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Callable, Iterable, Optional, Union

import cv2
import numpy as np


# data types
class SeverityLevel(IntEnum):
    INFO = 1
    WARNING = 2
    CRITICAL = 3


@dataclass
class CookingWarning:
    Code: str
    Severity: SeverityLevel
    Title: str
    Message: str
    Source: str  # "image", "timer", "step" or "recipe"
    Confidence: float = 1.0
    SpokenMessage: str = ""
    ShouldSpeak: bool = False  # True = send SpokenMessage to the voice
    FixedSentence: str = ""
    CreatedAt: float = field(default_factory=time.time)


@dataclass
class Detection:
    Name: str
    Confidence: float
    AreaRatio: float  # 0..1, box size compared to the image


# hazards and messages
@dataclass
class HazardType:
    Prompts: list  # YOLO-World text prompts
    MinConfidence: float  # ignore detections below this
    Severity: SeverityLevel
    IssueKey: Optional[str] = None  # its name in Issues, None = only the engine shows it


# the hazard table, used by Issues, CheckForIssues and WarningSystem
HAZARDS = {
    "fire":           HazardType(["fire", "flames"],                                       0.25, SeverityLevel.CRITICAL, "fire"),
    "smoke":          HazardType(["smoke"],                                                0.25, SeverityLevel.WARNING, "smoke"),
    "burnt_food":     HazardType(["burnt food", "charred food"],                           0.25, SeverityLevel.WARNING, "burnt food"),
    "boil_over":      HazardType(["pot boiling over", "overflowing pot", "foam spilling out of a pot"], 0.25, SeverityLevel.INFO, "pot boiling over"),
    "spilled_liquid": HazardType(["spilled liquid"],                                       0.25, SeverityLevel.INFO, "spilled liquid"),
    "hot_oil":        HazardType(["smoking oil", "splattering oil"],                       0.40, SeverityLevel.WARNING, "smoking oil"),
    "boiling_water":  HazardType(["boiling water", "steam"],                               0.40, SeverityLevel.INFO),
    "raw_food":       HazardType(["raw meat", "raw chicken", "raw egg"],                   0.40, SeverityLevel.INFO),
}

# code -> (title, screen text, spoken sentence). {Step}, {Food} etc get filled in later
MESSAGES = {
    # from the camera
    "fire": ("Fire!",
             "Flames detected. Turn off the heat now and cover the pan with a lid. Never use water on a grease fire.",
             "Fire! Turn off the heat and cover the pan with a lid. No water!"),
    "possible_fire": ("Possible flames",
                      "Something bright orange might be flames. Check the pan now.",
                      "I might see flames. Please check the pan."),
    "heavy_smoke": ("Heavy smoke",
                    "A lot of smoke detected. Turn off the heat, open a window and check the pan.",
                    "Lots of smoke. Turn off the heat and open a window."),
    "smoke": ("Smoke",
              "Smoke detected. Lower the heat and check the food.",
              "I see smoke. Lower the heat."),
    "burnt_food": ("Food is burning",
                   "The food looks burnt. Lower the heat or take it off the stove.",
                   "The food is burning. Lower the heat."),
    "getting_dark": ("Food is getting dark",
                     "The picture is getting much darker than at the start of this step. The food may be burning.",
                     "The food is getting dark. Take a look."),
    "spilled_liquid": ("Spilled liquid",
                       "Something got spilled, wipe it up so nobody slips.",
                       "Something got spilled. Wipe it up."),
    "boil_over": ("Boiling over",
                  "The pot looks like it is boiling over. Lower the heat or slide the pot off the burner.",
                  "The pot is boiling over. Lower the heat."),
    "hot_oil": ("Oil is too hot",
                "The oil looks like it is smoking or splattering. Lower the heat. If it ignites, cover the pan with a lid and never use water.",
                "The oil is too hot. Lower the heat."),

    # tips, only shown on screen
    "boiling_water": ("Boiling water",
                      "Boiling water and steam can scald. Lower food in gently, open lids away from your face and drain away from you.",
                      "Careful, boiling water."),
    "hot_oil_pan": ("Hot pan or oil",
                    "Pan and oil get very hot. Pat food dry before it goes in to avoid splatter, never leave it alone and keep the handle turned inward.",
                    "Careful, hot pan."),
    "raw_food": ("Raw food",
                 "Handling {Food}: wash your hands, board and knife afterwards. {Advice}",
                 "Raw food. Wash your hands afterwards."),
    "marinate_fridge": ("Marinate in the fridge",
                        "Marinate in the fridge, not on the counter, and never reuse the marinade on cooked food.",
                        "Marinate in the fridge, not on the counter."),

    "knife": ("Sharp knife",
              "Keep your fingers curled away from the blade and cut on a steady board.",
              "Careful, sharp knife."),
    "hot_oven": ("Hot oven",
                 "The oven and the tray are very hot, use oven gloves and open the door slowly.",
                 "Careful, hot oven."),

    # raw food left out
    "raw_left_out": ("Raw food left out",
                     "Raw meat or eggs have been in view for over 2 hours. If they were not kept cold, it is safer to throw them away.",
                     "Raw food has been out for hours. Check if it is still safe."),

    # allergens
    "allergen_recipe": ("Allergy alert",
                        "{Recipe} contains {Allergens}, which you marked as an allergy.",
                        "Allergy alert. This recipe contains {Allergens}."),
    "allergen_maybe": ("Possible allergen",
                       "{Recipe} may contain {Allergens} (from: {Foods}), which you marked as an allergy. Check the labels.",
                       "Possible allergen: {Allergens}. Check the labels."),
    "allergen_step": ("Allergen in this step",
                      "This step uses {Foods}, which can contain {Allergens}, one of your allergies.",
                      "Careful, this step has {Allergens}."),

    # timers
    "timer_window": ("It can be ready",
                     "It can be ready now. Start checking {Step}.",
                     "It can be ready now. Start checking."),
    "timer_done": ("Time is up",
                   "Time is up for {Step}. Check it now.",
                   "Time is up. Check it now."),
    "timer_overdue": ("Running late",
                      "It has been 50% longer than planned for {Step}. Check it.",
                      "This is taking longer than planned. Please check."),
    "timer_unattended": ("Twice the planned time",
                         "It has been twice the planned time for {Step}. Check it now and turn off the heat if needed.",
                         "Twice the planned time. Check it now."),
    "heat_check": ("Heat check",
                   "{Step} has been on the heat for a while. Remember to check on it.",
                   "Remember to check the heat."),
}

def _Size(Hazard: HazardType) -> str:
    return "big" if Hazard.Severity >= SeverityLevel.WARNING else "small"  # "big" ones get spoken


# the camera screen: name -> (size, message)
Issues = {Hazard.IssueKey: (_Size(Hazard), MESSAGES[Code][1]) for Code, Hazard in HAZARDS.items() if Hazard.IssueKey}

# these belong to one step, so they can show again in the next step
_STEP_CODES = {"boiling_water", "hot_oil_pan", "knife", "hot_oven", "raw_food", "marinate_fridge", "allergen_step",
               "heat_check", "timer_window", "timer_done", "timer_overdue", "timer_unattended"}

# these would be annoying if they came back every minute while the thing stays in view
_DEFAULT_CODE_COOLDOWNS = {"boiling_water": 300, "raw_food": 600, "raw_left_out": 1800}


# time in the step text ("for 1 to 2 hours", "After 10 minutes")
_NUM = r"(\d+(?:\.\d+)?)"
_UNIT = r"(seconds?|secs?|minutes?|mins?|hours?|hrs?)"
_COMPOUND_RE = re.compile(rf"{_NUM}\s*(hours?|hrs?)\s*(?:and\s*)?{_NUM}\s*(minutes?|mins?)\b", re.IGNORECASE)
_RANGE_RE = re.compile(rf"{_NUM}\s*(?:to|-|–|or)\s*{_NUM}\s*{_UNIT}\b", re.IGNORECASE)
_SINGLE_RE = re.compile(rf"{_NUM}\s*-?\s*{_UNIT}\b", re.IGNORECASE)  # also catches "5-minute"
_HEAT_RE = re.compile(r"\b(boil\w*|fry\w*|cook\w*|simmer\w*|bake\w*|baking|roast\w*|grill\w*|heat\w*|sear\w*|saut[eé]\w*|toast\w*)\b",
                      re.IGNORECASE)


def _UnitToSeconds(Unit: str) -> int:
    Unit = Unit.lower()
    if Unit.startswith("h"):
        return 3600
    if Unit.startswith("m"):
        return 60
    return 1


def ParseStepDuration(StepText: str) -> Optional[tuple]:
    """Returns (min, max) seconds written in the step or None. '1 to 2 hours' -> (3600, 7200)"""
    Found = _FindDuration(StepText)
    return Found if Found and Found[1] > 0 else None  # "0 minutes" is not a timer


def _FindDuration(StepText: str) -> Optional[tuple]:
    if not isinstance(StepText, str):
        raise ValueError("StepText must be an str.")

    Match = _COMPOUND_RE.search(StepText)
    if Match:
        Total = float(Match.group(1)) * 3600 + float(Match.group(3)) * 60
        return (Total, Total)

    Match = _RANGE_RE.search(StepText)
    if Match:
        Factor = _UnitToSeconds(Match.group(3))
        Low, High = sorted((float(Match.group(1)) * Factor, float(Match.group(2)) * Factor))
        return (Low, High)

    Match = _SINGLE_RE.search(StepText)
    if Match:
        Total = float(Match.group(1)) * _UnitToSeconds(Match.group(2))
        return (Total, Total)

    return None


_LEADING_WAIT_RE = re.compile(r"^\s*(?:then[,\s]+)?after\s+(?:about\s+|around\s+)?", re.IGNORECASE)


def LeadingWaitDuration(StepText: str) -> Optional[tuple]:
    """'After 10 minutes, remove the pasta' -> (600, 600). That wait started in the previous step."""
    if not isinstance(StepText, str):
        return None
    Match = _LEADING_WAIT_RE.match(StepText)
    if not Match:
        return None
    return ParseStepDuration(StepText[Match.end():].split(",")[0])


def StepUsesHeat(StepText: str) -> bool:
    """True if the step has something on the stove or in the oven."""
    return _HEAT_RE.search(StepText) is not None


# tips from the words in a step
_BOIL_RE = re.compile(r"\b(boil\w*|strain\w*|drain\w*|blanch\w*|scald\w*|steam\w*|hot (?:water|stock|broth|liquid))\b", re.IGNORECASE)
_HOT_PAN_RE = re.compile(r"\b(fry\w*|deep[- ]fr\w*|saut[eé]\w*|sear\w*|burn\w*|skillet|wok|griddle|hot (?:pan|oil)|heat\w*\s+(?:the\s+)?pan)\b",
                         re.IGNORECASE)
_KNIFE_RE = re.compile(r"\b(knife|knives|cut|cuts|cutting|chop\w*|slice\w*|slicing|dice\w*|dicing|mince\w*)\b", re.IGNORECASE)
_OVEN_RE = re.compile(r"\b(oven|bake\w*|roast\w*|grill\w*|broil\w*)\b", re.IGNORECASE)
_OIL_RE = re.compile(r"\boil\b", re.IGNORECASE)  # oil alone could be a dressing, so it also needs a heat word
_MARINADE_RE = re.compile(r"\bmarinad\w*|\bmarinat\w*", re.IGNORECASE)

def FindStepDangers(StepText) -> list:
    """What in a step can hurt the cook: "boiling_water", "hot_oil_pan", "knife", "hot_oven" (the codes of MESSAGES)."""
    Text = str(StepText)
    Found = []
    if _BOIL_RE.search(Text):
        Found.append("boiling_water")
    if _HOT_PAN_RE.search(Text) or (_OIL_RE.search(Text) and StepUsesHeat(Text)):
        Found.append("hot_oil_pan")
    if _KNIFE_RE.search(Text):
        Found.append("knife")
    if _OVEN_RE.search(Text):
        Found.append("hot_oven")
    return Found


def IsDangerousStep(StepText) -> bool:
    return bool(FindStepDangers(StepText))


# "once the egg is cooked" is about food that is already cooked
_ALREADY_COOKED_RE = re.compile(r"\b(?:once|after|when)\s+(?:the\s+|your\s+)?(?:\w+\s+){0,2}"
                                r"(?:is\s+|are\s+|has\s+been\s+|have\s+been\s+)?(?:fully\s+|completely\s+|thoroughly\s+)?"
                                r"(?:cooked|done)\b", re.IGNORECASE)

# name -> (regex, label, advice with the safe temperature)
RAW_FOODS = {
    "chicken": (re.compile(r"\b(chicken|turkey|duck|poultry)\b(?!\s+(?:stock|broth|bouillon|soup))", re.IGNORECASE),
                "raw chicken", "Cook it until it reaches 74°C (165°F) inside."),
    "ground meat": (re.compile(r"\b(ground (?:beef|pork|meat|lamb)|minced?|burgers?|sausages?)\b", re.IGNORECASE),
                    "raw ground meat", "Cook it until it reaches 71°C (160°F) inside."),
    "meat or fish": (re.compile(r"\b(beef|pork|lamb|steaks?|fish|salmon|tuna|cod)\b", re.IGNORECASE),
                     "raw meat or fish", "Cook it until it reaches 63°C (145°F) inside."),
    "egg": (re.compile(r"\beggs?\b", re.IGNORECASE),
            "raw eggs", "Do not use cracked eggs and cook them until the white and yolk are firm."),
}


def FindRawFoods(StepText: str) -> tuple:
    """Returns (label, advice) for the raw food in a step, or ("", "") if there is none."""
    if _ALREADY_COOKED_RE.search(StepText):
        return "", ""

    Hits = [(Name, Label, Advice) for Name, (Pattern, Label, Advice) in RAW_FOODS.items() if Pattern.search(StepText)]
    if any(Name == "ground meat" for Name, _, _ in Hits):  # "ground beef" should not also count as "beef"
        Hits = [Hit for Hit in Hits if Hit[0] != "meat or fish"]
    if not Hits:
        return "", ""
    return " and ".join(Hit[1] for Hit in Hits), " ".join(Hit[2] for Hit in Hits)


# for the allergy picker in the ui
KNOWN_ALLERGENS = ["milk", "egg", "peanut", "tree nut", "soy", "wheat", "gluten", "fish", "shellfish", "sesame"]

# other names -> our names ("nuts" means two)
_ALLERGEN_ALIASES = {
    "soya": ("soy",), "soybean": ("soy",), "soybeans": ("soy",),
    "dairy": ("milk",), "lactose": ("milk",),
    "eggs": ("egg",),
    "peanuts": ("peanut",),
    "nuts": ("tree nut", "peanut"), "tree nuts": ("tree nut",),
    "crustacean": ("shellfish",), "crustaceans": ("shellfish",),
}

# allergen -> words that usually mean the food has it, longest first
# "flower" is there because our recipes spell flour like that, and most soy sauce has wheat
_ALLERGEN_KEYWORDS = {
    "soy": ["soy sauce", "soy", "soybean", "tofu", "edamame", "miso", "tempeh"],
    "wheat": ["soy sauce", "wheat", "flour", "flower", "bread", "breadcrumb", "pasta", "noodle", "couscous", "cracker", "tortilla"],
    "gluten": ["soy sauce", "wheat", "flour", "flower", "bread", "breadcrumb", "pasta", "noodle", "couscous", "cracker", "tortilla",
               "barley", "rye"],
    "milk": ["milk", "butter", "cheese", "cream", "yogurt", "yoghurt", "ghee", "whey"],
    "egg": ["egg", "mayonnaise", "mayo"],
    "peanut": ["peanut butter", "peanut"],
    "tree nut": ["almond", "walnut", "cashew", "pecan", "pistachio", "hazelnut"],
    "fish": ["fish", "salmon", "tuna", "cod", "anchovy", "anchovies"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "clam", "mussel", "oyster", "scallop"],
    "sesame": ["sesame", "tahini"],
}
# "peanut butter" and "coconut milk" are not dairy
_ALLERGEN_IGNORE_AFTER = {
    "butter": ("peanut", "almond", "cashew", "nut", "cocoa", "shea", "apple"),
    "milk": ("coconut", "almond", "oat", "rice", "soy", "cashew"),
}


def _KeywordPattern(Word: str) -> str:
    Ignore = "".join(f"(?<!{re.escape(Prefix)} )" for Prefix in _ALLERGEN_IGNORE_AFTER.get(Word, ()))
    return Ignore + re.escape(Word)


_ALLERGEN_REGEX = {
    Allergen: re.compile(r"\b(" + "|".join(_KeywordPattern(W) for W in sorted(Words, key=len, reverse=True)) + r")s?\b",
                         re.IGNORECASE)
    for Allergen, Words in _ALLERGEN_KEYWORDS.items()
}


def ExpandAllergen(Name: str) -> set:
    """'Soya' -> {'soy'}, 'nuts' -> {'tree nut', 'peanut'}"""
    Clean = str(Name).strip().lower()
    return set(_ALLERGEN_ALIASES.get(Clean, (Clean,))) if Clean else set()


def _ExpandMany(Names: Iterable[str]) -> set:
    Result = set()
    for Name in Names:
        Result |= ExpandAllergen(Name)
    return Result


def FindAllergenFoods(Text: str, Allergens: set) -> dict:
    """Returns {allergen: [foods in the text that usually have it]}."""
    Found = {}
    for Allergen in sorted(Allergens):
        Pattern = _ALLERGEN_REGEX.get(Allergen)
        if Pattern is None:
            continue
        Words = []
        for Match in Pattern.finditer(Text):
            Word = Match.group(0).lower()
            if Word not in Words:
                Words.append(Word)
        if Words:
            Found[Allergen] = Words
    return Found


# image helpers
def _LoadImage(Image: Union[str, np.ndarray]) -> np.ndarray:
    """Takes a path or a BGR array (webcam frame) and gives back a BGR array."""
    if isinstance(Image, str):
        Loaded = cv2.imread(Image)
        if Loaded is None:
            logging.error(f"Could not read image: {Image}")
            raise ValueError(f"Could not read image: {Image}")
        return Loaded

    if isinstance(Image, np.ndarray) and Image.ndim == 3 and Image.shape[2] == 3 and Image.dtype == np.uint8 and Image.size > 0:
        return Image

    logging.error(f"Image must be a path or a BGR numpy array; got: {type(Image)}")
    raise ValueError("Image must be an str path or a non-empty BGR uint8 numpy array.")


def ImageFromBytes(Data: bytes) -> np.ndarray:
    """For streamlit: ImageFromBytes(st.camera_input(...).getvalue())"""
    Decoded = cv2.imdecode(np.frombuffer(Data, np.uint8), cv2.IMREAD_COLOR)
    if Decoded is None:
        raise ValueError("Could not decode image bytes.")
    return Decoded


def AnalyseColours(Bgr: np.ndarray) -> tuple:
    """
    Cheap colour check without AI, returns (fire_ratio, dark_ratio): the share of very bright
    orange/red pixels and the share of almost black pixels.
    """
    Height, Width = Bgr.shape[:2]
    Scale = 320 / max(Height, Width)
    if Scale < 1:
        Bgr = cv2.resize(Bgr, (max(1, int(Width * Scale)), max(1, int(Height * Scale))), interpolation=cv2.INTER_AREA)

    Hsv = cv2.cvtColor(Bgr, cv2.COLOR_BGR2HSV)
    H, S, V = Hsv[..., 0], Hsv[..., 1], Hsv[..., 2]

    FireMask = ((H <= 30) | (H >= 175)) & (S >= 110) & (V >= 230)
    DarkMask = V < 55
    return float(FireMask.mean()), float(DarkMask.mean())


def BuildYoloDetector(ModelPath: str = "yolov8x-worldv2.pt", Confidence: float = 0.25) -> Callable:
    """
    Loads YOLO-World once with the hazard prompts and returns Detect(bgr) -> list[Detection].
    ingredientScanner reloads its model on every call, that would be too slow for a live loop.
    yolov8s-worldv2.pt is faster than the x model if it feels slow.
    """
    from ultralytics import YOLO  # imported here so the rest still works without ultralytics

    Start = time.time()
    Model = YOLO(ModelPath)
    Prompts = [Prompt for Hazard in HAZARDS.values() for Prompt in Hazard.Prompts]
    Model.set_classes(Prompts)
    logging.info(f"Hazard detector ready; time: {time.time() - Start}")

    def Detect(Bgr: np.ndarray) -> list:
        Found = []
        for Result in Model.predict(Bgr, conf=Confidence, verbose=False):
            if Result.boxes is None:
                continue
            Height, Width = Result.orig_shape
            for Box in Result.boxes:
                X1, Y1, X2, Y2 = Box.xyxy[0].tolist()
                Area = max(0.0, X2 - X1) * max(0.0, Y2 - Y1) / float(Width * Height)
                Found.append(Detection(Model.names[int(Box.cls[0])], float(Box.conf[0]), Area))
        return Found

    return Detect


_SharedDetector = None
_DetectorLock = threading.Lock()


def GetDetector() -> Callable:
    """The one detector of the app. The camera screen and WarningSystem share it, loading it takes seconds."""
    global _SharedDetector
    with _DetectorLock:
        if _SharedDetector is None:
            _SharedDetector = BuildYoloDetector()
    return _SharedDetector


def BestPerHazard(Detections: list) -> dict:
    """{hazard code: the most sure detection that is above the threshold of that hazard}"""
    Best = {}
    for Item in Detections:
        for Code, Hazard in HAZARDS.items():
            if Item.Name in Hazard.Prompts and Item.Confidence >= Hazard.MinConfidence:
                if Code not in Best or Item.Confidence > Best[Code].Confidence:
                    Best[Code] = Item
    return Best


def CheckForIssues(ImagePath) -> list:
    """Looks at the picture at ImagePath. Returns [(issue, size)], every issue is a key of Issues."""
    if not isinstance(ImagePath, str):
        logging.error(f"ImagePath must be a str; got: {type(ImagePath)}")
        raise ValueError("ImagePath must be an str.")

    logging.info("Started checking image for issues")
    StartTime = time.time()
    Best = BestPerHazard(GetDetector()(_LoadImage(ImagePath)))
    Found = [(HAZARDS[Code].IssueKey, _Size(HAZARDS[Code])) for Code in Best if HAZARDS[Code].IssueKey]
    logging.info(f"Completed, time: {time.time() - StartTime}; found: {Found}")
    return Found


def GetWarningText(ImagePath) -> str:
    # only the big issues get turned into text so the user isn't interrupted all the time
    return " ".join(Issues[Issue][1] for Issue, Size in CheckForIssues(ImagePath) if Size == "big")


class WarningSystem:
    def __init__(self,
                 Detector: Optional[Callable] = None,
                 UseYolo: bool = True,
                 SpeakFromLevel: SeverityLevel = SeverityLevel.WARNING,
                 CooldownSeconds: Optional[dict] = None,
                 CodeCooldownSeconds: Optional[dict] = None,
                 UseTimers: bool = True,
                 DefaultHeatCheckSeconds: int = 15 * 60,
                 RawLeftOutSeconds: int = 2 * 3600,
                 UserAllergens: Optional[Iterable[str]] = None,
                 NaturalLanguageFn: Optional[Callable] = None) -> None:
        """
        Detector: function Detect(bgr) -> list[Detection], None builds the YOLO one on first use
        UseYolo: False = colour checks, timers and tips only (no model gets loaded)
        UseTimers: False = no timer warnings (for when another part of the app already has timers)
        SpeakFromLevel: lowest level that may be spoken
        CooldownSeconds / CodeCooldownSeconds: how long before the same warning can come back
        DefaultHeatCheckSeconds: reminder for heat steps that have no time in the text
        RawLeftOutSeconds: raw meat or eggs in view this long -> "left out" warning
        UserAllergens: for example ["soy", "milk"]
        NaturalLanguageFn: optional function(prompt) -> text (an LLM), only used to reword CRITICAL sentences
        """
        self.Detector = Detector
        self.UseYolo = UseYolo
        self.UseTimers = UseTimers
        self.SpeakFromLevel = SpeakFromLevel
        self.CooldownSeconds = {SeverityLevel.INFO: 120, SeverityLevel.WARNING: 60, SeverityLevel.CRITICAL: 20}
        self.CooldownSeconds.update(CooldownSeconds or {})
        self.CodeCooldownSeconds = dict(_DEFAULT_CODE_COOLDOWNS)
        self.CodeCooldownSeconds.update(CodeCooldownSeconds or {})
        self.DefaultHeatCheckSeconds = DefaultHeatCheckSeconds
        self.RawLeftOutSeconds = RawLeftOutSeconds
        self.RawGapResetSeconds = 10 * 60  # not seen for 10 min = it was put away
        self.UserAllergens = _ExpandMany(UserAllergens or [])
        self.NaturalLanguageFn = NaturalLanguageFn

        # colour check settings
        self.HeuristicFireRatio = 0.02  # 2% of the picture looks like flames
        self.HeuristicDarkIncrease = 0.12  # 12 points darker than at the start of the step
        self.HeuristicConfirmFrames = 2  # frames in a row before it counts

        self._LastEmitted = {}  # code -> (time, level)
        self._Streaks = {}  # code -> how many frames in a row it triggered
        self._Pending = []  # made by StartRecipe / StartStep, handed out by the next Update
        self._BaselineDark = None
        self._RawFirstSeen = None
        self._RawLastSeen = None
        self._RecipeName = "This recipe"
        self._StepStart = None
        self._StepLabel = "this step"
        self._Duration = None
        self._UsesHeat = False
        self._FiredTimers = set()

    def SetUserAllergens(self, Allergens: Iterable[str]) -> None:
        """What the user is allergic to. Call it before StartRecipe."""
        self.UserAllergens = _ExpandMany(Allergens)
        logging.info(f"User allergens: {sorted(self.UserAllergens)}")

    def StartRecipe(self, Recipe) -> None:
        """
        Checks the recipe against the user's allergies. Listed in Allergen.json = CRITICAL,
        only found in the ingredient names = WARNING.
        """
        self.Reset()
        self._RecipeName = str(Recipe.get_name())

        if not self.UserAllergens:
            return

        Declared = _ExpandMany(Recipe.get_Allergies())
        DeclaredHit = sorted(Declared & self.UserAllergens)
        if DeclaredHit:
            self._Pending.append(self._Make("allergen_recipe", SeverityLevel.CRITICAL, "recipe",
                                            Recipe=self._RecipeName, Allergens=", ".join(DeclaredHit)))

        # Allergen.json can miss things, so look at the ingredient names too
        Inferred = {}
        for Item in Recipe.Get_Ingredients():
            for Allergen, Foods in FindAllergenFoods(Item.getIngredient(), self.UserAllergens - Declared).items():
                Inferred.setdefault(Allergen, [])
                Inferred[Allergen] += [F for F in Foods if F not in Inferred[Allergen]]
        if Inferred:
            Foods = []
            for Words in Inferred.values():
                Foods += [W for W in Words if W not in Foods]
            self._Pending.append(self._Make("allergen_maybe", SeverityLevel.WARNING, "recipe",
                                            Recipe=self._RecipeName, Allergens=", ".join(sorted(Inferred)),
                                            Foods=", ".join(Foods)))

    def StartStep(self, StepText: str, StepLabel: str = "", UsesHeat: Optional[bool] = None,
                  Now: Optional[float] = None, NextStepText: Optional[str] = None) -> None:
        """
        Call when a new step opens: starts the timer and prepares the tips.
        StepLabel: how the step is called in a sentence, like "the pasta"
        UsesHeat: None = guess from the words, or force True / False
        NextStepText: if it starts with "After 10 minutes" then those 10 minutes are the timer of this step
        """
        if not isinstance(StepText, str):
            raise ValueError("StepText must be an str.")

        self._StepStart = time.time() if Now is None else Now
        self._StepLabel = StepLabel or "this step"
        if LeadingWaitDuration(StepText) is not None:
            # "After 10 minutes, ..." was already running since the last step, only a second time
            # later in the sentence is a new timer
            self._Duration = ParseStepDuration(StepText.split(",", 1)[1]) if "," in StepText else None
        else:
            self._Duration = ParseStepDuration(StepText)
            if self._Duration is None and NextStepText:
                self._Duration = LeadingWaitDuration(NextStepText)
        self._UsesHeat = StepUsesHeat(StepText) if UsesHeat is None else UsesHeat
        self._FiredTimers = set()
        self._BaselineDark = None
        self._Streaks = {}

        # drop tips from the old step that were never shown
        self._Pending = [W for W in self._Pending if W.Source != "step"]
        self._Pending += self._StepTips(StepText)

        # new step, so its warnings can show again
        for Key in [K for K in self._LastEmitted if K in _STEP_CODES]:
            del self._LastEmitted[Key]

        logging.info(f"Step started; duration: {self._Duration}, uses heat: {self._UsesHeat}, "
                     f"tips: {[W.Code for W in self._Pending if W.Source == 'step']}")

    def _StepTips(self, StepText: str) -> list:
        Tips = []

        for Code in FindStepDangers(StepText):
            Tips.append(self._Make(Code, SeverityLevel.INFO, "step"))

        if _MARINADE_RE.search(StepText):
            Tips.append(self._Make("marinate_fridge", SeverityLevel.INFO, "step"))

        Food, Advice = FindRawFoods(StepText)
        if Food:
            Tips.append(self._Make("raw_food", SeverityLevel.INFO, "step", Food=Food, Advice=Advice))

        if self.UserAllergens:
            Hits = FindAllergenFoods(StepText, self.UserAllergens)
            if Hits:
                Foods = []
                for Words in Hits.values():
                    Foods += [W for W in Words if W not in Foods]
                Tips.append(self._Make("allergen_step", SeverityLevel.WARNING, "step",
                                       Foods=", ".join(Foods), Allergens=", ".join(sorted(Hits))))
        return Tips

    def Reset(self) -> None:
        self._LastEmitted = {}
        self._Streaks = {}
        self._Pending = []
        self._BaselineDark = None
        self._RawFirstSeen = None
        self._RawLastSeen = None
        self._StepStart = None
        self._Duration = None
        self._FiredTimers = set()

    def CheckTimers(self, Now: Optional[float] = None) -> list:
        if self._StepStart is None or not self.UseTimers:
            return []

        Now = time.time() if Now is None else Now
        Elapsed = Now - self._StepStart
        Found = []

        # (code, seconds, level)
        if self._Duration is not None:
            Low, High = self._Duration
            Plan = []
            if Low < High:
                Plan.append(("timer_window", Low, SeverityLevel.INFO))
            Plan += [("timer_done", High, SeverityLevel.WARNING),
                     ("timer_overdue", High * 1.5, SeverityLevel.WARNING),
                     ("timer_unattended", High * 2.0,
                      SeverityLevel.CRITICAL if self._UsesHeat else SeverityLevel.WARNING)]
        elif self._UsesHeat:
            Plan = [("heat_check", self.DefaultHeatCheckSeconds, SeverityLevel.INFO),
                    ("timer_unattended", self.DefaultHeatCheckSeconds * 2, SeverityLevel.WARNING)]
        else:
            return []

        for Code, Seconds, Level in Plan:
            if Elapsed >= Seconds and Code not in self._FiredTimers:
                self._FiredTimers.add(Code)
                Found.append(self._Make(Code, Level, "timer"))

        # if the app was asleep and passed several thresholds, keep only the worst one
        # reversed, so the later one wins when they are equally bad
        if len(Found) > 1:
            Found = [max(reversed(Found), key=lambda W: W.Severity)]
        return Found

    def AnalyseImage(self, Image: Union[str, np.ndarray], Now: Optional[float] = None) -> list:
        Now = time.time() if Now is None else Now
        Bgr = _LoadImage(Image)
        Found = []

        # ai detector
        if self.UseYolo and self.Detector is None:
            try:
                self.Detector = GetDetector()
            except Exception as Error:
                logging.warning(f"Hazard detector could not be loaded, using colour checks only: {Error}")
                self.UseYolo = False

        Detections = []
        if self.Detector is not None:
            try:
                Detections = self.Detector(Bgr)
            except Exception as Error:
                logging.error(f"Hazard detector failed on this frame: {Error}")

        Found += self._WarningsFromDetections(Detections)
        FireByAi = any(W.Code == "fire" for W in Found)

        # raw meat or eggs sitting in view for hours
        if any(W.Code == "raw_food" for W in Found):
            if self._RawLastSeen is None or Now - self._RawLastSeen > self.RawGapResetSeconds:
                self._RawFirstSeen = Now
            self._RawLastSeen = Now
            if Now - self._RawFirstSeen >= self.RawLeftOutSeconds:
                Found.append(self._Make("raw_left_out", SeverityLevel.WARNING, "image"))

        # colour checks as a backup. They stay at WARNING because they get fooled easily
        # (orange carrots, black pan), only the detector may say "Fire!"
        FireRatio, DarkRatio = AnalyseColours(Bgr)

        if self._BaselineDark is None:
            self._BaselineDark = DarkRatio

        if not FireByAi and self._Streak("possible_fire", FireRatio >= self.HeuristicFireRatio):
            Found.append(self._Make("possible_fire", SeverityLevel.WARNING, "image",
                                    Confidence=min(1.0, FireRatio / (self.HeuristicFireRatio * 5))))

        Darker = DarkRatio - self._BaselineDark >= self.HeuristicDarkIncrease
        if not any(W.Code == "burnt_food" for W in Found) and self._Streak("getting_dark", Darker):
            Found.append(self._Make("getting_dark", SeverityLevel.WARNING, "image",
                                    Confidence=min(1.0, (DarkRatio - self._BaselineDark) / 0.4)))

        logging.debug(f"colours: fire {FireRatio:.3f}, dark {DarkRatio:.3f} (baseline {self._BaselineDark:.3f})")
        return Found

    def _WarningsFromDetections(self, Detections: list) -> list:
        Found = []
        for Code, Item in BestPerHazard(Detections).items():
            Level = HAZARDS[Code].Severity
            Fields = {}
            if Code == "smoke" and Item.AreaRatio >= 0.25:
                Code, Level = "heavy_smoke", SeverityLevel.CRITICAL
            elif Code == "raw_food":
                Fields = {"Food": Item.Name, "Advice": "Keep it away from food that is eaten raw."}
            Found.append(self._Make(Code, Level, "image", Confidence=Item.Confidence, **Fields))
        return Found

    def _Streak(self, Code: str, Triggered: bool) -> bool:
        """True when the colour check fired a few frames in a row."""
        self._Streaks[Code] = self._Streaks.get(Code, 0) + 1 if Triggered else 0
        return self._Streaks[Code] >= self.HeuristicConfirmFrames

    def Update(self, Image: Optional[Union[str, np.ndarray]] = None, Now: Optional[float] = None) -> list:
        """
        Call every 1-2 seconds with the newest frame (or without one to only check timers, recipe and step).
        Returns the warnings, worst first, and at most one of them has ShouldSpeak = True.
        """
        Now = time.time() if Now is None else Now

        Found = self._Pending
        self._Pending = []
        if Image is not None:
            Found += self.AnalyseImage(Image, Now)
        Found += self.CheckTimers(Now)

        Output = []
        for Item in sorted(Found, key=lambda W: (-int(W.Severity), W.Code)):
            Last = self._LastEmitted.get(Item.Code)
            if Last is not None:
                LastTime, LastLevel = Last
                Cooldown = self.CodeCooldownSeconds.get(Item.Code, self.CooldownSeconds[Item.Severity])
                if Item.Severity <= LastLevel and Now - LastTime < Cooldown:
                    continue  # said recently and not worse
            self._LastEmitted[Item.Code] = (Now, Item.Severity)
            Output.append(Item)

        # only the worst warning may speak, so the app never talks over the cook
        for Item in Output:
            if Item.Severity >= self.SpeakFromLevel:
                Item.ShouldSpeak = True
                Item.SpokenMessage = self._SpokenSentence(Item)
                break

        if Output:
            logging.info(f"Warnings: {[(W.Code, W.Severity.name, W.ShouldSpeak) for W in Output]}")
        return Output

    def _Make(self, Code: str, Level: SeverityLevel, Source: str, Confidence: float = 1.0, **Fields) -> CookingWarning:
        Title, Screen, Spoken = MESSAGES[Code]
        Values = {"Step": self._StepLabel, "Recipe": self._RecipeName, **Fields}
        return CookingWarning(Code=Code, Severity=Level, Title=Title, Message=Screen.format(**Values),
                              Source=Source, Confidence=Confidence, FixedSentence=Spoken.format(**Values))

    def _SpokenSentence(self, Item: CookingWarning) -> str:
        # CRITICAL + a language model: let it reword the sentence (short only)
        if Item.Severity == SeverityLevel.CRITICAL and self.NaturalLanguageFn is not None:
            Prompt = (f"You are a calm kitchen assistant. Problem: {Item.Title}. Required action: {Item.Message} "
                      f"Say it to the cook in ONE short imperative sentence (max 15 words). No emojis.")
            try:
                Text = str(self.NaturalLanguageFn(Prompt)).strip()
                if 0 < len(Text) <= 160:
                    return Text
            except Exception as Error:
                logging.warning(f"NaturalLanguageFn failed, using the fixed sentence: {Error}")

        return Item.FixedSentence


# streamlit
def RenderWarnings(Container, Warnings: list) -> None:
    """Shows the warnings in a streamlit container, worst first."""
    for Item in sorted(Warnings, key=lambda W: -int(W.Severity)):
        Text = f"**{Item.Title}**: {Item.Message}"
        if Item.Severity == SeverityLevel.CRITICAL:
            Container.error(Text, icon="🚨")
        elif Item.Severity == SeverityLevel.WARNING:
            Container.warning(Text, icon="⚠️")
        else:
            Container.info(Text, icon="💡")


# quick demo: python Tools/warningSystem.py (fake clock and recipe, no model needed)
if __name__ == "__main__":
    from types import SimpleNamespace

    logging.basicConfig(level=logging.WARNING, format='[%(levelname)s] %(message)s')

    FakeRecipe = SimpleNamespace(
        get_name=lambda: "Teriyaki Chicken",
        get_Allergies=lambda: ["Soy", "Wheat", "Gluten"],
        Get_Ingredients=lambda: [SimpleNamespace(getIngredient=lambda: "chicken breast"),
                                 SimpleNamespace(getIngredient=lambda: "soy sauce")])

    Warner = WarningSystem(UseYolo=False, UserAllergens=["soy"])
    Warner.StartRecipe(FakeRecipe)
    Warner.StartStep("marinade [chicken breast, 100%] with [soy sauce, 33%] for 1 hour", StepLabel="the marinade", Now=0)

    for Seconds in (0, 60, 3600, 7200):
        for Item in Warner.Update(Now=Seconds):
            print(f"t={Seconds:>5}s  {Item.Severity.name:<8} speak={Item.ShouldSpeak!s:<5} {Item.Title}: {Item.Message}")
