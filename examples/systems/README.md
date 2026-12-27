# Two systems to test, and a template for your own

DocStress talks to a system under test over four HTTP calls
([protocol](../../docs/docstress/README.md#http-protocol)). Here are two complete examples. Both
follow an official tutorial and answer with a local language model, so nothing leaves your
computer and nothing costs money.

| File | System |
|---|---|
| [`langchain_app.py`](langchain_app.py) | LangChain's documented question answering over PDFs |
| [`llamaindex_app.py`](llamaindex_app.py) | LlamaIndex's starter tutorial with local models |
| [`protocol.py`](protocol.py) | the four calls, in the Python standard library: copy it and write `load`, `ask` and `extracted` for your system |

## Run one

You need Python 3.12, [Ollama](https://ollama.com) and about 8 GB of free memory. Each system has
its own environment, apart from DocStress, because their dependencies differ.

```bash
ollama pull llama3.1                                        # 4.9 GB, once
python -m venv env-langchain
env-langchain/bin/pip install -r examples/systems/requirements-langchain.txt
env-langchain/bin/python examples/systems/langchain_app.py --port 8001
```

(On Windows: `env-langchain\Scripts\python`.) In a second terminal, in the environment of
DocStress:

```bash
docstress run --suite kestrel_sla --fact maintenance_notice --timeout 600 \
  --system "LangChain example=http://127.0.0.1:8001" --out runs/langchain
docstress ui                                                # open runs/langchain/report.json
```

One fact is about a dozen tests. Without a graphics card, a question takes roughly a minute with
the 8-billion-parameter model; `--model` accepts any other model of your Ollama. Several systems
can be compared in one run: repeat `--system`.

The two examples show what a tutorial gives you, not what the libraries can do. What DocStress found
in them: [results of the study](../../docs/docstress/EXTERNAL_SYSTEMS.md) and its
[protocol](../../evaluation/external-systems/PROTOCOL.md).
