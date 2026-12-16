.PHONY: help test install-dev run pyinstaller icon clean

help:
	@echo "Available targets:"
	@echo "  make test         - Run tests"
	@echo "  make install-dev  - Install in development mode with test dependencies"
	@echo "  make run          - Run the application from source"
	@echo "  make pyinstaller  - Build a standalone Linux executable"
	@echo "  make icon         - Regenerate the application icon files"
	@echo "  make clean        - Clean build artifacts"

test:
	python -m pytest -v

install-dev:
	pip install -e ".[dev]"

run:
	PYTHONPATH=src python main.py

icon:
	python tools/generate_icon.py

pyinstaller:
	PYTHONPATH=src pyinstaller --onefile --windowed \
		--icon=assets/icon.png \
		--collect-data=public_wifi_portal \
		--add-data "src/public_wifi_portal/webview.py:public_wifi_portal" \
		--hidden-import=PIL._tkinter_finder \
		--hidden-import=PIL._imagingtk \
		--name PublicWifiPortal-linux main.py

clean:
	rm -rf build dist *.spec __pycache__ .pytest_cache
	find . -name "*.pyc" -delete
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
