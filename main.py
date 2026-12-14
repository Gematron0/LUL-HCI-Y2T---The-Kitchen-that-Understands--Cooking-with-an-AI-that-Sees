# plugin imports
import logging
import os
import time
import streamlit as st
import sys

# file imports
import filesInitialise
import convertRecipesIntoClass
import Tools.searchRecipes as searchRecipes
import Tools.ingredientScanner as ingredientScanner
import Tools.downlodeSubPrograms as downlodeSubPrograms
import Tools.getAllItems as getAllItems
import Tools.speechToText as speechToText
import Tools.textToSpeech as textToSpeech

import Tools.VoiceModule.VoiceDetectionRunner as VDR

import UI.StartupLoadingUI as LoadingUI_page
import UI.StartupLoadingUI3 as UI_page
import UI.WarningPanel as WarningPanel
import UI.RecipeResults as RecipeResults
import UI.UserSettings as UserSettings
import UI.WarningPanel as WarningPanel
import UI.ShowRecepy as ShowRecepy


def startup():
    logging.debug(f"Program started! [PID: {os.getpid()}]")
    AppUi = st.container()

    placeholder, masterProgressBar, subProgressBar = LoadingUI_page.start(
        AppUi)
    StartTime = time.time()

    # check the files to see if they exist and if not, create them
    masterProgressBar.progress(0, text="checking files")
    filesInitialise.CheckIfRootFileExists(subProgressBar)

    # download all dependence
    masterProgressBar.progress(34, text="testing neral networks")
    downlodeSubPrograms.downlodeSubPrograms(subProgressBar)

    # lode up all the recipes so that it can get displayed inside of the streamlit app into a class
    masterProgressBar.progress(67, text="updating recipes")
    AllRecipes, RecipeKeys = convertRecipesIntoClass.ConvertRecipesIntoClass(
        subProgressBar
    )

    # hands the recipes to the UI (StartuploadingUI2 reads them from session_state)
    st.session_state.AllRecipes = AllRecipes
    st.session_state.RecipeKeys = RecipeKeys

    subProgressBar.progress(100)
    masterProgressBar.progress(100, text="compleat!!")

    # make it so that if it lodes to fast, it skips the 1 second wait to display that it completed
    logging.info(f"Startup time is : {time.time() - StartTime}")
    if time.time() - StartTime >= 1:
        logging.debug(f"waiting one extra second")
        time.sleep(1)

    LoadingUI_page.stop(placeholder)
    st.session_state.started = True


def main():
    # Run startup only once per Streamlit session
    if "started" not in st.session_state:
        startup()

    # removed the while true loop since it was causing some issues in the UI for steps . You can put it back if you want :)
    # WarningTop = st.container()

    # UserSettings._Demo()
    VDR.PassiveVoiceDetect_Start()

    UI_page.main()
    # ShowRecepy.DisplayUI(0)
    # RecipeResults._Demo()
    # UserSettings._Demo()
    # WarningPanel.Run(WarningTop)


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.DEBUG,
        format="[%(levelname)s] [%(asctime)s] [%(filename)s | %(funcName)s()] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    logging.getLogger("aiortc").setLevel(logging.WARNING)
    logging.getLogger("aioice").setLevel(logging.WARNING)
    logging.getLogger("streamlit_webrtc").setLevel(logging.WARNING)
    # call the main function
    main()
