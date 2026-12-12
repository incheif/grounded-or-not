"""Run the demo on the port assigned by Render."""

import os

from server import serve


if __name__ == "__main__":
    serve("0.0.0.0", int(os.environ.get("PORT", "10000")))
