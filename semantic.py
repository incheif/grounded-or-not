"""Optional local natural language inference for unmatched statements."""

import re
from collections.abc import Iterable
from functools import cache
from importlib.util import find_spec
from pathlib import Path


MODEL_DIR = Path(__file__).resolve().parent / ".models"
TOKENIZER_FILE = "tokenizer.json"
WEIGHTS_FILE = "model.onnx"
NUMBERS = re.compile(r"\d+(?:[.,]\d+)*")
WORDS = re.compile(r"[a-z]+", re.IGNORECASE)
ENTAILMENT_LABEL = 1
MIN_ENTAILMENT = 0.9
MAX_CANDIDATES = 6
MAX_TOKENS = 512


def semantic_available() -> bool:
    return (
        (MODEL_DIR / WEIGHTS_FILE).is_file()
        and (MODEL_DIR / TOKENIZER_FILE).is_file()
        and find_spec("onnxruntime") is not None
        and find_spec("tokenizers") is not None
    )


class LocalMatcher:
    def __init__(self) -> None:
        from onnxruntime import InferenceSession, SessionOptions
        from tokenizers import Tokenizer

        options = SessionOptions()
        options.intra_op_num_threads = 2
        self.session = InferenceSession(
            str(MODEL_DIR / WEIGHTS_FILE), options, providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / TOKENIZER_FILE))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()

    def find_evidence(self, reference: Iterable[str], claim: str) -> str | None:
        import numpy as np

        claim_words = set(WORDS.findall(claim.lower()))
        claim_numbers = NUMBERS.findall(claim)
        candidates = sorted(
            (statement for statement in reference if NUMBERS.findall(statement) == claim_numbers),
            key=lambda statement: len(claim_words.intersection(WORDS.findall(statement.lower()))),
            reverse=True,
        )[:MAX_CANDIDATES]

        pairs = []
        evidence = []
        for statement in candidates:
            forward = self.tokenizer.encode(statement, claim)
            reverse = self.tokenizer.encode(claim, statement)
            if max(len(forward.ids), len(reverse.ids)) <= MAX_TOKENS:
                pairs.extend((forward, reverse))
                evidence.append(statement)
        if not pairs:
            return None

        length = max(len(pair.ids) for pair in pairs)
        for pair in pairs:
            pair.pad(length, pad_id=0, pad_token="[PAD]")
        fields = {
            "input_ids": "ids",
            "attention_mask": "attention_mask",
            "token_type_ids": "type_ids",
        }
        inputs = {
            item.name: np.asarray([getattr(pair, fields[item.name]) for pair in pairs], dtype="int64")
            for item in self.session.get_inputs()
        }
        logits = self.session.run(["logits"], inputs)[0]
        exp_logits = np.exp(logits - logits.max(axis=1, keepdims=True))
        entailment = exp_logits[:, ENTAILMENT_LABEL] / exp_logits.sum(axis=1)

        # Require entailment in both directions to favor meaning-preserving restatements.
        scores = entailment.reshape(-1, 2).min(axis=1)
        best = int(scores.argmax())
        return evidence[best] if scores[best] >= MIN_ENTAILMENT else None


@cache
def load_local_matcher() -> LocalMatcher | None:
    return LocalMatcher() if semantic_available() else None
