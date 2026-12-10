# Variables
VENV = .venv
PYTHON = $(VENV)/bin/python3
PIP = $(VENV)/bin/pip
STREAMLIT = $(VENV)/bin/streamlit
OLLAMA_MODEL_TEXT ?= llama3.2
OLLAMA_MODEL_IMAGE ?= llama3.2-vision

# Detect OS for cross-platform compatibility
ifeq ($(OS),Windows_NT)
    PYTHON = $(VENV)\Scripts\python.exe
    PIP = $(VENV)\Scripts\pip.exe
    STREAMLIT = $(VENV)\Scripts\streamlit.exe
    ACTIVATE = $(VENV)\Scripts\activate
else
    ACTIVATE = $(VENV)/bin/activate
endif

.PHONY: all setup install-ollama start-ollama pull-model run clean

# Default target: sets up Python, sets up Ollama, and runs the app
all: setup install-ollama start-ollama pull-model run

# 1. Create virtual environment and install Python requirements
setup: $(ACTIVATE)

$(ACTIVATE): requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install -r requirements.txt
	@touch $(ACTIVATE)

# 2. Install Ollama (Linux & macOS only)
install-ollama:
ifeq ($(OS),Windows_NT)
	@echo "Windows detected: Please download and install Ollama manually from https://ollama.com"
else
	@if ! command -v ollama >/dev/null 2>&1; then \
		echo "Installing Ollama..."; \
		curl -fsSL https://ollama.com/install.sh | sh; \
	else \
		echo "Ollama is already installed."; \
	fi
endif

# 3. Ensure the Ollama server is running
start-ollama:
	@if ! curl -s http://127.0.0.1:11434 >/dev/null 2>&1; then \
		echo "Starting Ollama server in the background..."; \
		ollama serve >/dev/null 2>&1 & \
		sleep 3; \
	else \
		echo "Ollama server is already running at 127.0.0.1:11434."; \
	fi

# 4. Pull the required LLM model (optional, defaults to llama3.2)
pull-model: start-ollama
	@echo "Ensuring model '$(OLLAMA_MODEL_TEXT)' is downloaded..."
	ollama pull $(OLLAMA_MODEL_TEXT)
	@echo "Ensuring model '$(OLLAMA_MODEL_IMAGE)' is downloaded..."
	ollama pull $(OLLAMA_MODEL_IMAGE)

# 5. Run the Streamlit application
run: start-ollama
	$(STREAMLIT) run main.py

# Clean up the environment
clean:
	rm -rf $(VENV)
	find . -type d -name "__pycache__" -exec rm -rf {} +