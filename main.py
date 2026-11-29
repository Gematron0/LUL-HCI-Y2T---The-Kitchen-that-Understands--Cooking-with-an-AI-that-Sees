# plugin imports
import logging
import os
import time
import streamlit as st
import sys
import psutil

# file imports
import filesInitialise
import convertRecipesIntoClass
import Tools.searchRecipes as searchRecipes
import Tools.ingredientScanner as ingredientScanner
import Tools.downlodeSubPrograms as downlodeSubPrograms
import Tools.getAllItems as getAllItems
import Tools.speechToText as speechToText
import Tools.VoiceModule.passiveVoiceDetection as passiveVoiceDetection
import Tools.VoiceModule.activeVoiceDetection as activeVoiceDetection
import Tools.textToSpeech as textToSpeech
import Tools.VoiceModule.quickSearch as quickSearch

import UI.StartupLoadingUI as StartupLoadingUI


def main():

    if "app_initialized" not in st.session_state:
        logging.debug(f"Program started! [PID: {os.getpid()}]")
        AppUi = st.container()

        placeholder, masterProgressBar, subProgressBar = StartupLoadingUI.start(AppUi)
        StartTime = time.time()


        # check the files to see if they exist and if not, create them
        masterProgressBar.progress(0, text="checking files")
        filesInitialise.CheckIfRootFileExists(subProgressBar)

        # download all dependence
        masterProgressBar.progress(34, text="testing neral networks")
        downlodeSubPrograms.downlodeSubPrograms(subProgressBar)
            

        # lode up all the recipes so that it can get displayed inside of the streamlit app into a class
        masterProgressBar.progress(67, text="updating recipes")
        AllRecipes, RecipeKeys = convertRecipesIntoClass.ConvertRecipesIntoClass(subProgressBar)

        subProgressBar.progress(100)
        masterProgressBar.progress(100, text="compleat!!")

        # make it so that if it lodes to fast, it skips the 1 second wait to display that it completed
        logging.info(f"Startup time is : {time.time() - StartTime}")
        if time.time() - StartTime >= 1:
            logging.debug(f"waiting one extra second")
            time.sleep(1)
        
        StartupLoadingUI.stop(placeholder)

        st.session_state["app_initialized"] = True

    # how to get elements form the class
    # logging.warning(f"{AllRecipes[RecipeKeys["test3"]].GetTotalSteps()}")
    # logging.warning(f"{AllRecipes[RecipeKeys["test3"]].Get_step(1).getStepTitle()}")

    # code function that you need below hear
    """
    welcome to the cookbook app
    """

    time.sleep(2)

    logging.info("Test 1")
    passiveVoiceDetection.start()
    _audio_player_fragment()

@st.fragment(run_every=0.2)
def _audio_player_fragment():
    textToSpeech.render_queued_audio()



if __name__ == "__main__":

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="[%(levelname)s] [%(asctime)s] [%(filename)s | %(funcName)s()] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    logging.getLogger("aiortc").setLevel(logging.WARNING)
    logging.getLogger("aioice").setLevel(logging.WARNING)
    logging.getLogger("streamlit_webrtc").setLevel(logging.WARNING)
    # call the main function
    main()
