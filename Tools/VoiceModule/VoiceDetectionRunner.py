import Tools.VoiceModule.quickSearch as quickSearch
import Tools.VoiceModule.PassiveVoiceDetect as PVD
import Tools.VoiceModule.ActiveVoiceDetect as AVD

def PassiveVoiceDetect_Start():
    PVD.PassiveVoiceDetect_Start()

def PassiveVoiceDetect_End():
    PVD.PassiveVoiceDetect_End()

def RenderMicrophone():
    PVD.start_microphone()

def ActiveVoiceDetect_Start():
    AVD.ActiveVoiceDetect_Start()

def ProcessAudio():
    return

def SetInterests(intents: list):
    quickSearch.set_intents(intents)

def CheckOutputQue():
    return

def GetNextOutputQueElement():
    return