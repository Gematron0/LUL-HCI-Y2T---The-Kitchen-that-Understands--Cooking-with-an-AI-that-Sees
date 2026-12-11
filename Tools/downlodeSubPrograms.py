import streamlit as st
import Tools.ingredientScanner as ingredientScanner
import Tools.speechToText as speechToText
import Tools.VoiceModule.quickSearch as quickSearch
import Tools.textToSpeech as textToSpeech
import Tools.VoiceModule.LLM as LLM


def downlodeSubPrograms(_subProgressBar) -> None:
    _subProgressBar.progress(0)

    # download ingredient scanner model
    ingredientScanner.downlodeIngredientScannerModel()
    _subProgressBar.progress(17)

    # speech to text model
    speechToText.downlodeSpeechToTextModel()
    _subProgressBar.progress(33)

    # quick search
    quickSearch.downlodeQuickUnderstand()
    _subProgressBar.progress(50)

    # text to speech voice
    textToSpeech.downlodeTextToSpeechModel()
    _subProgressBar.progress(66)

    LLM.downlodeImageLLM()
    _subProgressBar.progress(83)

    LLM.downlodeTextLLM()
    _subProgressBar.progress(100)
    return
