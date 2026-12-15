"""Pytest configuration and environment fixtures for CineScout tests."""

import os
import sys
from pathlib import Path

# Ensure final/ directory is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Ensure testing environment variables are defined before importing application modules
os.environ["TMDB_API_KEY"] = "mock_test_tmdb_api_key"
os.environ["GEMINI_API_KEY"] = "mock_test_gemini_api_key"
os.environ["GEMINI_MODEL"] = "gemini-2.5-flash"

