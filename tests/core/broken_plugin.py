"""Module that fails on import, standing in for a faulty third-party plugin."""

message = "faulty plugin"
raise RuntimeError(message)
