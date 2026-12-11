# Variables
VENV = venv
PYTHON = $(VENV)/bin/python
PIP = $(PYTHON) -m pip
STREAMLIT = $(PYTHON) -m streamlit

OLLAMA_MODEL_TEXT ?= llama3.2
OLLAMA_MODEL_IMAGE ?= qwen2.5vl

# Detect OS for cross-platform compatibility
ifeq ($(OS),Windows_NT)
    PYTHON = $(VENV)\Scripts\python.exe
    PIP = $(PYTHON) -m pip
    STREAMLIT = $(VENV)\Scripts\streamlit.exe
    ACTIVATE = $(VENV)\Scripts\activate
else
    ACTIVATE = $(VENV)/bin/activate
endif

.PHONY: all setup install-ollama start-ollama pull-model run clean

# Default target
all: setup install-ollama start-ollama pull-model run
docker_all: install-ollama start-ollama pull-model run

# 1. Create virtual environment and install Python requirements
setup:
	@echo "Checking Python environment..."

	@if [ ! -x "$(PYTHON)" ] || ! $(PYTHON) -m pip --version >/dev/null 2>&1; then \
		echo "Creating or repairing virtual environment..."; \
		rm -rf $(VENV); \
		python3 -m venv --without-pip $(VENV); \
		$(PYTHON) -m ensurepip --upgrade; \
	fi

	@echo "Upgrading pip..."
	$(PYTHON) -m pip install --upgrade pip setuptools wheel

	@echo "Installing project dependencies..."
	$(PYTHON) -m pip install -r requirements.txt

	@echo "Installing Streamlit..."
	$(PYTHON) -m pip install streamlit

	@echo "Python environment ready."



# 2. Install Ollama and its dependencies (Linux & macOS)
install-ollama:
ifeq ($(OS),Windows_NT)
	@echo "Windows detected: Please install Ollama manually from https://ollama.com"
else
	@set -e; \
	if ! command -v ollama >/dev/null 2>&1; then \
		echo "Checking Ollama dependencies..."; \
		if [ "$$(uname -s)" = "Linux" ] && { ! command -v zstd >/dev/null 2>&1 || ! command -v lspci >/dev/null 2>&1; }; then \
			echo "Installing missing dependencies..."; \
			if command -v apt-get >/dev/null 2>&1; then \
				sudo apt-get -o Dir::Etc::sourcelist="sources.list.d/debian.sources" \
					-o Dir::Etc::sourceparts="-" \
					-o APT::Get::List-Cleanup="0" update; \
				sudo apt-get install -y zstd pciutils; \
			elif command -v dnf >/dev/null 2>&1; then \
				sudo dnf install -y zstd pciutils; \
			elif command -v pacman >/dev/null 2>&1; then \
				sudo pacman -Sy --noconfirm zstd pciutils; \
			else \
				echo "ERROR: Cannot automatically install dependencies."; \
				exit 1; \
			fi; \
		fi; \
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

# 4. Pull the required LLM models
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
