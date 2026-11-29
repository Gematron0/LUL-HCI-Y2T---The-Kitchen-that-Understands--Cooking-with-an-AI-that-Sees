import streamlit as st
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

if "step" not in st.session_state:
    st.session_state.step = 1

if "downloaded" not in st.session_state:  #checking if subprograms are downloaded or not
    st.session_state.downloaded= False

if "setup_warnings" not in st.session_state:
    st.session_state.setup_warnings = [] 


st.markdown("""
 <style>
 .st-key-back-button {
 width: fit-content;
 margin: 0 auto;
}
 .st-key-back-button button{
 background-color: white;
 color: red;
 border-radius: 999px;
 border-color: red;
 border-style: solid;
 cursor: pointer;
 transition: background-color 1s, color 1s;
 min-width: 120px;
 padding: 10px 40px;
}
.st-key-back-button button:hover{
 background-color: red ;
 color: white ;
 border-color: red ;
}
.st-key-next-button {
 width: fit-content;
 margin: 0 auto;
}
.st-key-next-button button{
 background-color: white;
 color: blue;
 border-radius: 999px;
 border-color: blue;
 border-style: solid;
 cursor: pointer;
 transition: background-color 1s, color 1s;
 min-width: 120px;
 padding: 10px 40px;
}
.st-key-next-button button:hover{
 background-color: blue ;
 color: white ;
 border-color: blue ;
}
img {
        border-radius: 200%;
        object-fit: cover;
    }
</style>
""", unsafe_allow_html=True)
def first_pagecss():
    st.markdown(""" 
    <style> 

    [data-testid="stAppViewContainer"] {
      background-color: rgb(255, 255, 255) ;
      background: linear-gradient(180deg, transparent 40%, rgba(255, 107, 107, 0.18));
    }
     h1, h2, h3 { text-align: center; }
        h1 { color: #e03131; animation: fadeIn 1.2s ease-out; }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(-12px); }
            to   { opacity: 1; transform: translateY(0); }
        }
        [data-testid="stSpinner"] { display: flex; justify-content: center; }
    [data-testid="stImage"] {
        display: flex;
        justify-content: center;
    }
        
    </style>
    """, unsafe_allow_html= True)

def prepare_extras(status):
    warnings = []

    status.caption("Checking the Recipes folder...")
    recipes_dir = ROOT / "Recipes"
    recipes_dir.mkdir(exist_ok=True)
    if not any(p.is_dir() for p in recipes_dir.iterdir()):
        warnings.append(
            "The Recipes folder is empty. Add recipe folders (0, 1, 2, ...) "
            "or create one in the app."
        )
    st.session_state.setup_warnings = warnings

def download_everything(status, bar):
    import filesInitialise
    import Tools.downlodeSubPrograms as downlodeSubPrograms
    import Tools.getAllItems as GetAll

    status.caption("Checking files...")
    filesInitialise.CheckIfRootFileExists(bar)

    status.caption("Downloading subprograms (first start can take a few minutes)...")
    downlodeSubPrograms.downlodeSubPrograms(bar)

    prepare_extras(status)


def next_page():
    st.session_state.step+=1
    time.sleep(2)
    st.rerun()

def back_button():
    if st.session_state.step>1:
     st.session_state.step-=1
     st.rerun()

if st.session_state.step == 1:
    first_pagecss()
    st.title("Voice Assistant AI Cooker")
    st.header( "Your personal AI cooker")
    if not st.session_state.downloaded:
     status = st.empty() 
     bar = st.progress(0)

     try:
         with st.spinner("Initializing your AI cooker..."):
             download_everything(status, bar)
     except Exception as error:
         st.error("Something went wrong while setting things up.")
         st.exception(error)
         st.button("Try again")  
         st.stop() 

     st.session_state.downloaded = True
     status.success("Everything is ready!")
     time.sleep(1)
    next_page()

elif st.session_state.step == 2:
    st.header("page2")
    if st.button("back", key="back-button"):
     back_button()
