# scripthook

The optional helper for Python functions on [ScriptHook](https://scripthook.io).

A ScriptHook function is a plain program: it reads its input on stdin, writes its result to
stdout, and logs to stderr. This package is a small layer over those three streams, with no
dependencies.

```python
from scripthook import input, output, log

n = input()["n"]
log("doubling", n)
output({"doubled": n * 2})
```

Because it's just streams, the same file runs anywhere:

```bash
echo '{"n": 21}' | python index.py
# {"doubled": 42}
```

## Install

On ScriptHook there's nothing to install: the build adds this package from your import, like any
dependency. Install it
locally to run a function on your own machine:

```bash
pip install scripthook
```

## API

| | |
|---|---|
| `input()` | stdin parsed as JSON (`None` when it's empty) |
| `raw_input_bytes()` | stdin as `bytes`, for the exact bytes (to verify a signature, for example) |
| `output(value)` | writes the result: a `str` as-is, `bytes` verbatim, anything else as JSON. Call it once |
| `output(value, status=..., headers=...)` | also sets a webhook's HTTP status and headers |
| `log()`, `warn()`, `error()` | log lines on stderr, never mixed into the output |
| `request()` | the webhook request that started the run (method, URL, headers, caller IP), or `None` |
| `email()` | the envelope of the email that started the run (sender, subject, SPF and DKIM results), or `None` |

On ScriptHook, `print()` goes to the logs, so it can't corrupt your output. Python 3.9 or newer.
Full docs: [docs.scripthook.io](https://docs.scripthook.io/languages/python).

## License

MIT
