# Grounded or not

A React demo and Python checker that label each claim in an AI answer against a reference policy. Supported claims show the matching policy statement.

## Run it

Try the mixed example from the terminal with Python 3.10 or later. This command uses the bundled fictional policy and needs no additional packages.

```sh
python checker.py --example mixed
```

Expect two supported claims and one unsupported claim. The unsupported one starts the refund clock when the customer opens a return. The policy starts it when the returned item is received.

### Browser demo

With Python 3.10+ and Node.js 22.12+ or 24, install the frontend dependencies and start the app.

```sh
npm ci
npm start
```

Open `http://127.0.0.1:8000` and select **Check answer** or press **Enter** in the AI answer field. Use **Shift+Enter** for a new line. Try another example, edit the answer, or choose **Show reference** to read the policy and **Edit document** to paste your own.

### Deploy on Render

Create a Node Web Service from this repository. Use `npm ci --include=dev && npm run build` as the build command and `python3 render_server.py` as the start command. Render sets `PORT` for the server. These commands deploy the whole-statement checker.

### Check your own files and run the tests

```sh
python checker.py path/to/policy.txt path/to/answer.txt
python -m unittest -v
```

The CLI emits JSON with `claim`, `verdict`, and `evidence` for each statement in answer order. Python callers can import `check(reference, answer)` from `checker.py`.

The tests cover the example verdicts and evidence, changed deadlines, missing conditions, negation, formatting, and the HTTP API. Two additional tests run when the local paraphrase model is installed.

### Enable local paraphrase checking

In the Python environment you use to run the app, install the optional inference dependencies and download the model once. The model and tokenizer download is about 96 MB. The app reads those files from disk and runs the model on the CPU. Inference can run offline, and your inputs stay on your machine.

```sh
python -m pip install -r requirements-semantic.txt
python setup_model.py
python checker.py --example paraphrase
npm start
```

The checker uses whole-statement matching when the model or its dependencies are absent. Use `--exact` to select that behavior explicitly on the CLI. The [DeBERTa model card](https://huggingface.co/cross-encoder/nli-deberta-v3-xsmall) describes the underlying natural language inference model.

## Examples

The bundled policy and answers are fictional. The policy covers eligibility, starting a return, refunds, and exchanges. The browser, CLI, and tests share the same fixtures.

| Example | Expected result |
| --- | --- |
| Supported answer | Both statements match the policy. |
| Unsupported answer | The answer changes 30 days to 60 and extends a delivery-charge refund for wrong items to all returns. |
| Mixed answer | The return window and refund method match. The answer starts the five-business-day refund clock when the customer opens a return. The policy starts it when the returned item is received. |
| Policy contradiction | The answer says final-sale items can be returned and is marked unsupported. |
| Off-topic claim | The gift-wrapping claim has no match. |
| Refund paraphrase | The answer restates the refund method. The local model can recognize the equivalent wording. |

## How it checks

The checker splits the text into sentences or bullets using punctuation and line structure. It skips Markdown headings in the reference and ignores case, whitespace differences, and final periods or exclamation marks for whole-statement matching.

When that match is absent and the local model is installed, the checker ranks policy statements by shared words and evaluates up to six candidates. It requires the claim and evidence to preserve the same written digits and checks whether each statement implies the other. An `unsupported` verdict means the checker found no qualifying evidence.

Sentence splitting is approximate. A valid paraphrase can still miss the match, especially when it shares little vocabulary with a long policy or rewrites digits as words. The model can confuse subtle policy changes, and the checker operates on single statements. Questions that require combining several rules and coverage of facts the answer omitted are outside its scope.

With more time, I'd build a larger set of faithful paraphrases paired with near-identical claims that change a deadline, condition, or negation. I'd use it to measure how often the checker accepts unsupported claims.
