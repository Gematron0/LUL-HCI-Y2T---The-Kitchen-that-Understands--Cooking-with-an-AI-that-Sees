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
                progressbar = progressbar or tqdm(
                    total=total, unit="B", unit_scale=True
                )
                progressbar.update(chunk.get("completed", 0) - progressbar.n)
    except ConnectionError:
        logging.error(
            "Error: Ollama is not running. Please start it with 'ollama serve'."
        )

    logging.info(f"Compleat: {time.time() - Start}")


def downlodeImageLLM():
    Start = time.time()
    logging.info("Installing immage based LLM")
    try:
        progressbar = None
        for chunk in ollama.pull("qwen2.5vl", stream=True):
            if total := chunk.get("total"):
                progressbar = progressbar or tqdm(
                    total=total, unit="B", unit_scale=True
                )
                progressbar.update(chunk.get("completed", 0) - progressbar.n)
    except ConnectionError:
        logging.error(
            "Error: Ollama is not running. Please start it with 'ollama serve'."
        )
    logging.info(f"Compleat: {time.time() - Start}")


# to the person that will be reading this code, yes i am lazy, and yes i didn't want to use a class
IMAGE_PATH = None


def setCurrentImage(image_path: str) -> None:
    global IMAGE_PATH
    IMAGE_PATH = image_path
    logging.info(f"updated image path to {image_path}")


def getCurrentImage() -> str | None:
    return IMAGE_PATH


def runImageDescriber(image_path: str | None = None) -> str | None:
    if image_path is None:
        image_path = getCurrentImage()

    if image_path is None:
        logging.warning("no image found to send thru LLM")
        return None

    logging.info("sending information thru llm")

    response = ollama.chat(
        model="qwen2.5vl",
        messages=[
            {
                "role": "user",
                "content": "What is in this image?",
                "images": [image_path],
            }
        ],
    )

    logging.info(f"{response}")
    return response["message"]["content"]
