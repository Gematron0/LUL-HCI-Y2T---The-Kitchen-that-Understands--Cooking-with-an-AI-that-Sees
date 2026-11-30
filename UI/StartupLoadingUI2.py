import streamlit as st
def add_css():

    st.markdown("""
    <style>

    [data-testid="stAppViewContainer"] {
        background-color: rgb(255, 255, 255);
        background: linear-gradient(
            180deg,
            transparent 40%,
            rgba(255, 107, 107, 0.18)
        );
    }

    h1, h2, h3 {
        text-align: center;
    }

    .stProgress > div > div > div > div {
        background-color: #e03131;
    }

    h1 {
        color: #e03131;
        animation: fadeIn 1.2s ease-out;
    }

    @keyframes fadeIn {
        from {
            opacity: 0;
            transform: translateY(-12px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }
    .st-key-back-button,
    .st-key-next-button {
        width: fit-content;
        margin: 0 auto;
    }

    .st-key-back-button button {
        background-color: white;
        color: red;
        border: 1px solid red;
        border-radius: 999px;
        min-width: 120px;
        padding: 10px 40px;
        transition: background-color 1s, color 1s;
    }

    .st-key-back-button button:hover {
        background-color: red;
        color: white;
    }

    .st-key-next-button button {
        background-color: white;
        color: blue;
        border: 1px solid blue;
        border-radius: 999px;
        min-width: 120px;
        padding: 10px 40px;
        transition: background-color 1s, color 1s;
    }

    .st-key-next-button button:hover {
        background-color: blue;
        color: white;
    }

    </style>
    """, unsafe_allow_html=True)

def start_loading(app_ui):
    add_css()
    placeholder= app_ui.empty()
    with placeholder.container():
       st.title("Voice Assistant AI Cooker")
       st.header("Setting things up")

       _, middle,_ = st.columns([1,2,1])

       with middle:
          master_bar = st.progress(0, text="Please wait while we complete some final checks")
          sub_bar = st.progress(0, text="")

    return placeholder, master_bar, sub_bar

def stop_loading(placeholder):
    placeholder.empty()

def next_page():
    st.session_state.step += 1


def back_button():
    if st.session_state.step > 1:
        st.session_state.step -= 1

def get_step_text(step):

    if hasattr(step, "getStepInstructions"):
        return step.getStepInstructions()
    return None

def cookbook_page():
 st.title("Your Cookbook")

 AllRecipes = st.session_state.AllRecipes
 RecipeKeys = st.session_state.RecipeKeys

 if not RecipeKeys:
     st.info("No recipes are currently available.")

 else:
     st.subheader("Your available recipes")
     selected_recipe = st.selectbox("Choose a recipe:",list(RecipeKeys.keys()))

     if selected_recipe:
         try:
             recipe = AllRecipes[RecipeKeys[selected_recipe]]

             st.subheader(selected_recipe)

             total_steps = recipe.GetTotalSteps()

             st.write(f"Total steps: {total_steps}")

             st.divider()

             st.subheader("Instructions")

             for step_number in range(total_steps): 
                 step = recipe.Get_step(step_number)
                 title = str(step.getStepTitle())
                 if title.lower().startswith("step"):
                     heading = title
                 else:
                     heading = f"Step {step_number + 1}: {title}"
                 st.markdown(f"**{heading}**")

                 text = get_step_text(step)
                 if text:
                     st.write(text)
                 else:
                     methods = [m for m in dir(step) if not m.startswith("_")]
                     st.caption(f"No text getter found. Step methods: {methods}")

         except Exception as error:
             st.error("Could not display this recipe.")
             st.exception(error)

 st.divider()

 if st.button("Back", key="back-button"):
     back_button()
     st.rerun()
     
 if st.button("Next step", key="next-button"):
     st.rerun() #gonna work on this to make it bold every step 

def main():

    if "step" not in st.session_state:
        st.session_state.step = 1

    add_css()

    if st.session_state.step == 1:
        cookbook_page()
