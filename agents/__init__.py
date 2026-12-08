"""
NeuronForce AI agents package: tool registry + LangGraph tool-calling orchestrator.
"""

import sys
from pathlib import Path

__version__ = "2.0.0"

# The CRM models/services live in backend/app; make them importable from anywhere (API, evals, Studio).
_BACKEND = Path(__file__).resolve().parent.parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))
