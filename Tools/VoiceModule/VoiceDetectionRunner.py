import Tools.VoiceModule.quickSearch as quickSearch
import Tools.VoiceModule.PassiveVoiceDetect as PVD
import Tools.VoiceModule.ActiveVoiceDetect as AVD
import Tools.VoiceModule.LLM as LLM

import Tools.speechToText as speechToText

import logging
import queue

RESULTSRETURN = queue.Queue()


def PassiveVoiceDetect_Start():
    PVD.PassiveVoiceDetect_Start()


def PassiveVoiceDetect_End():
    PVD.PassiveVoiceDetect_End()


def RenderMicrophone(AudioConstraint=True):
    PVD.start_microphone(AudioConstraint)


def ActiveVoiceDetect_Start():
    AVD.ActiveVoiceDetect_Start()


def getActiveVoiceDetectCallout() -> bool:
    return AVD.getRecordingCallout()


RESULTSRETURN = queue.Queue()


def ProcessAudio():
    logging.info("processing audio:")
    sentence = speechToText.SpeechToText(
        "Tools/VoiceModule/Recordings/command_recording.wav"
    )
    logging.info(f"sentence: {sentence}")

    if sentence == "":
        return

    expected_want = quickSearch.run(sentence)
    logging.info(f"expected_want: {expected_want}")

    extracted_info = quickSearch.infoExtraction(expected_want, sentence)

    logging.info(f"info: {extracted_info}")

    if extracted_info != "Ask LLM":
        logging.debug("Returniong to main")
        returned_value = [expected_want, extracted_info]
        RESULTSRETURN.put(returned_value)
        return

    logging.debug("asking LLM")
    try:
        image_text = LLM.runImageDescriber(image_path=None, help_needs=sentence)
    except Exception:
        logging.exception("the image could not be described")
        image_text = "No image was provided."
    logging.info(f"image text: {image_text}")
    try:
        return_text = LLM.runLLM(sentence, image_text, expected_want)
    except Exception:
        logging.exception("the assistant could not answer")
        return_text = "Sorry, the assistant is not available right now."
    logging.info(f"help: {return_text}")

    returned_value = [expected_want, return_text]
    RESULTSRETURN.put(returned_value)
    return


def SetInterests(intents: list):
    quickSearch.set_intents(intents)


def CheckOutputQue() -> bool:
    return not RESULTSRETURN.empty()


def GetNextOutputQueElement() -> tuple[str, str] | None:
    try:
        next_item = RESULTSRETURN.get_nowait()
        RESULTSRETURN.task_done()
        return next_item[0], next_item[1]
    except queue.Empty:
        return None


def SetCurrentImage(image_path: str):
    LLM.setCurrentImage(image_path)


def clearCurrentImage():
    LLM.resetCurrentImage()


def setRecepeyAndStep(RecepyID: int, StepNumber: int) -> None:
    LLM.setRecepySelection(RecepyID, StepNumber)


def clearRecepeyAndStep() -> None:
    LLM.resetRecepySelection()
