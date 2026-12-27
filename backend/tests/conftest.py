"""Tests never send traces, whatever the developer has set."""

import os

os.environ["LANGSMITH_TRACING"] = "false"
