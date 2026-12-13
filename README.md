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

## To test code without downloading
there is a website, check it out: [Click Hear](https://cookbook-ing.streamlit.app/)

## To launch code (NEW METHOD)
(note: for lancaster univercity leipzig students, the lab mecheans come preinstalled with docker and VSCODE, skip step 1 and 2)
1) Install docker [Downlode link](https://www.docker.com/products/docker-desktop/) | [instalation guide](https://docs.docker.com/desktop/setup/install/windows-install/), if you have an NVIDIA GPU it is also recomended to install the Docker NVIDIA Container Toolkit [Install instructions](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
2) it is recomended to use VSCode becuase of the docker extention that exsists, else any commands you see form this point need to be manualy translated [Downlode Link](https://code.visualstudio.com/download)
3) once lanched vscode inside of the reposotory (if you are using a termnal it will be ```code .``` ) go to extentions on the sidebar and install the Devcontainer extention [Marketplace Link](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
4) if you did the Docker NVIDIA Container Toolkit in step 1, skip this step, everyone else: go to the .devcontainer>devcontainer.json file and remove the following 3 lines:
``` 
    "runArgs": [
        "--gpus=all"
    ],
``` 
5) in VSCode, open the Command Palette (```crt+shift+p by defalt```) and run the (```>Dev Containers: Reopen in Container```), note that instalation will take around 10 miniuts with all the packages
6) open a termanl and run ```make all```
7) when the streamlit promp comes up asking for an email, simplay press ```enter``` without inputing anything
8) congrads, it workes (homefully), if you ever close the applecation, open the termnal and run the command ```make all```

## to launch code (OLD METHOD)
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
