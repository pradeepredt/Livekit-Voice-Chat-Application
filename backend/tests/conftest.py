"""Keep unit tests independent of the configured Atlas cluster."""

import os

if os.getenv("RUN_INTEGRATION") != "true":
    os.environ["MONGODB_URI"] = "mongodb://127.0.0.1:27071"
    os.environ["MONGODB_DATABASE"] = "test_hellobuddy"
