import Tools.VoiceModule.quickSearch as quickSearch
import Tools.VoiceModule.PassiveVoiceDetect as PVD

def PassiveVoiceDetect_Start():
    PVD.PassiveVoiceDetect_Start()

def PassiveVoiceDetect_End():
    PVD.PassiveVoiceDetect_End()

def RenderMicrophone():
    PVD.start_microphone()

def ActiveVoiceDetect_Start():
    return

def ProcessAudio():
    return

def SetInterests(intents: list):
    quickSearch.set_intents(intents)

def CheckOutputQue():
    return

def GetNextOutputQueElement():
    return
