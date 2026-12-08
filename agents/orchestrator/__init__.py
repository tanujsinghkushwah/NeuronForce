"""
NeuronForce tool-calling agent orchestrator.

- graph:     LangGraph StateGraph (agent -> tools -> gate)
- runtime:   checkpointed graph per event loop (SQLite in prod, memory in tests)
- stream:    turns/resumes as an async stream of UI events (consumed by the SSE API)
"""
