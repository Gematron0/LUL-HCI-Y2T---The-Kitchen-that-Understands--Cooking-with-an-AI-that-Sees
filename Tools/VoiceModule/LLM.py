import ollama
import logging
import time
from tqdm import tqdm

def downlodeTextLLM():
    Start = time.time()
    logging.info("Installing text based LLM")
    try:
        progressbar = None
        for chunk in ollama.pull("llama3.2", stream=True):
            if total := chunk.get("total"):
                progressbar = progressbar or tqdm(total=total, unit="B", unit_scale=True)
                progressbar.update(chunk.get("completed", 0) - progressbar.n)
    except ConnectionError:
        logging.error("Error: Ollama is not running. Please start it with 'ollama serve'.")

    logging.info(f"Compleat: {time.time()-Start}")

def downlodeImageLLM():
    Start = time.time()
    logging.info("Installing immage based LLM")
    try:
        progressbar = None
        for chunk in ollama.pull("llama3.2-vision", stream=True):
            if total := chunk.get("total"):
                progressbar = progressbar or tqdm(total=total, unit="B", unit_scale=True)
                progressbar.update(chunk.get("completed", 0) - progressbar.n)
    except ConnectionError:
        logging.error("Error: Ollama is not running. Please start it with 'ollama serve'.")
    logging.info(f"Compleat: {time.time()-Start}")