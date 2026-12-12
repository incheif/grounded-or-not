"""Download the pinned model files for local inference."""

import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from semantic import MODEL_DIR, TOKENIZER_FILE, WEIGHTS_FILE


MODEL_URL = (
    "https://huggingface.co/Xenova/nli-deberta-v3-xsmall/resolve/"
    "2a4f614a701367a02d51389039afc998faeda637"
)


def main() -> None:
    MODEL_DIR.mkdir(exist_ok=True)
    for remote_path, local_name in (
        ("tokenizer.json", TOKENIZER_FILE),
        ("onnx/model_quantized.onnx", WEIGHTS_FILE),
    ):
        destination = MODEL_DIR / local_name
        if destination.is_file():
            continue
        print(f"Downloading {local_name}…", flush=True)
        output = NamedTemporaryFile(dir=MODEL_DIR, suffix=".download", delete=False)
        temporary = Path(output.name)
        try:
            with output:
                with urlopen(f"{MODEL_URL}/{remote_path}", timeout=90) as response:
                    shutil.copyfileobj(response, output)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Model files installed in {MODEL_DIR}")


if __name__ == "__main__":
    main()
