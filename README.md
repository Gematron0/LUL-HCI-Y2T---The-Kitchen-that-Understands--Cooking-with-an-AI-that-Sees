https://github.com/Gematron0/LUL-HCI-Y2T---The-Kitchen-that-Understands--Cooking-with-an-AI-that-Sees

# (LUL/HCI/Y2T) The Kitchen that Understands: Cooking with an AI that Sees
## project basics
the project revolves on producing an application for day to day use for making a better cooking experience for the end user

Research question: Can a cooking companion that recognizes ingredients and follows the cooking progress guide a
beginner better than a recipe on a screen, and how should it speak so as not to take over the cook’s attention?

This application functions:
1) Take a photo of the ingredient the user has and propose some dish recipes based on the ingredient the user has.
2) Open the recipe and display a simple recipe step by step guide.
3) Finger out when the cooking companion should say something that will help or hinder you while cooking.
4) An app (probably cross platform) or webpage.

## to launch code
there are 2 diffrent ways

1) automatic way
* open the terminal in where the Makefile is at (where also main.py is at) and run ```make setup```
* then run either ```streamlit run main.py``` or ```make run```, dose not matter, they both do the same thing
* ```make all``` will run both ```make setup``` and ```make run```

2) manual way
* go create a virtual environment (python 3.11 is the one the project is made for) and activate it
    * linux and mac: ```python3 -m venv .venv``` and ```source .venv/bin/activate```
    * Windows (PowerShell): ```py -3.11 -m venv .venv``` and ```.\.venv\Scripts\Activate.ps1```
        * if PowerShell says that running scripts is disabled: ```Set-ExecutionPolicy -Scope Process RemoteSigned``` and try again
    * Windows (cmd): ```.\.venv\Scripts\activate.bat```
* install the packages needed to run the program
    * linux: ```pip install -r requirements.txt```
    * Windows and mac: ```python install_requirements.py``` (requirements.txt has some lines (nvidia-, cuda-, triton) that only exist on linux, the script leaves them out)
* run the command ```streamlit run main.py``` (if the terminal says that streamlit is not recognized: ```python -m streamlit run main.py```)

if you have new packages you added, run this command ```pip freeze > requirements.txt```

you will know if the code ran when there is a flash of a loading screen, and then the User settings page (microphone, speaker, camera) opens, after it comes the cookbook
