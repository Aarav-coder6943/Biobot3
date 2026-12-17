# How to run Biobot

Biobot is a local study tutor for Cambridge AS Biology, Chemistry and Physics. It
retrieves answers from the papers and mark schemes you provide, then runs a language
model on your computer to explain them. Your questions and papers are not sent to an
online AI service.

## What you need

- Python 3.11 or newer
- [Ollama](https://ollama.com) installed and running
- Enough disk space for Python packages, the Ollama language model, and the local
  search index. The default model (`qwen2.5:14b`) is several gigabytes and works best
  on a computer with ample memory. On a smaller computer, use a smaller Ollama model.
- Past-paper and mark-scheme PDFs, if you want answers grounded in your own papers

The first setup downloads Python packages, the language model and, when indexing,
the embedding model. Allow time and internet access for those downloads. Afterward,
the tutor runs locally.

## 1. Unzip and open a terminal

Unzip the project and open Terminal (macOS/Linux) or PowerShell (Windows). Change into
the unzipped project folder, the one containing `pyproject.toml`:

```sh
cd path/to/biobot3
```

Keep using this terminal for the commands below. On Windows, use `py` in place of
`python3` if that is how Python is installed.

## 2. Create the Python environment

macOS/Linux:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e .
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e .
```

If PowerShell blocks environment activation, run this once in that PowerShell window,
then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 3. Start Ollama and download a model

Install Ollama from [ollama.com](https://ollama.com). Start the Ollama app, then in a
terminal run:

```sh
ollama pull qwen2.5:14b
```

This downloads the default language model. Leave Ollama running while you use Biobot.
If your computer cannot run this model, pull a smaller model supported by Ollama and
set its name in the `.env` file as described under Configuration.

## 4. Add papers and build the local index

Create the expected folders:

```sh
biobot init
```

Copy PDFs into the matching subject folder. Include both the question paper (`qp`) and
its matching mark scheme (`ms`) where available. Use Cambridge-style filenames, for
example:

```text
data/raw/biology/9700_s22_qp_22.pdf
data/raw/biology/9700_s22_ms_22.pdf
data/raw/chemistry/9701_*.pdf
data/raw/physics/9702_*.pdf
```

Biobot also accepts PDF notes in `data/notes/biology/`, `data/notes/chemistry/`, or
`data/notes/physics/`. It does not read Word documents. This version handles AS Paper 1
(multiple choice) and Paper 2 (written); it skips practical and A2 papers.

Build the search index:

```sh
biobot ingest
```

The first ingest also downloads the local embedding model. Ingest can take a while. It
prints a result for each file; warnings identify files or questions that need attention.
You can re-run `biobot ingest` after adding papers. To work on one paper while checking
the output, use (replace the example with part of a filename):

```sh
biobot ingest --only 9700_s22_qp_22
```

## 5. Ask a question

For a one-off question, include the subject:

```sh
biobot ask --subject biology "Explain how water moves through xylem. [3]"
```

Valid subjects are `biology`, `chemistry`, and `physics`. Biobot prints its answer,
coverage grade and any paper citations. It can also run as a text conversation:

```sh
biobot ask --subject physics
```

Type `clear` to start that conversation over, or `quit` to leave.

## Or use the web app

Start the local website:

```sh
biobot serve
```

Open <http://127.0.0.1:8000> in a browser. Choose a subject, ask a question, and open
citations to see the source paper. Keep the terminal and Ollama running while using the
site. Stop the server with Ctrl+C in the terminal.

The app is designed for local use on the same computer. Do not expose it to the internet
or a shared network; this version does not have user accounts.

## Corrections and saved data

Use the feedback controls in the web app to rate an answer or suggest a correction.
With the default local settings, submitted corrections are approved immediately and can
be retrieved on later questions. Biobot stores its database, processed papers and search
index in the project folders (`var/`, `data/processed/`, and `vector_db/`). Keep the
project folder if you want to retain that work.

## Optional synthetic practice papers

The project may include `biobot3_doubt_bank.zip` and `biobot3_full_papers.zip`. These
contain generated practice fixtures, not Cambridge papers. They are not needed to run
Biobot and are not indexed by default. If you want to try them, extract one archive into
`data/synthetic/`, then set `INCLUDE_SYNTHETIC=true` in `.env` before running
`biobot ingest`. Use only one of these sets at a time because they overlap in questions.
Do not treat their questions or mark schemes as examiner-approved material.

## Configuration

Settings are optional. To change one, copy `.env.example` to `.env` in the project
folder and edit it. For example, set `OLLAMA_MODEL` to the exact name of a smaller model
you have downloaded with `ollama pull`. `biobot config` shows the resolved settings.

Changing `EMBED_MODEL` requires rebuilding the search index with:

```sh
biobot ingest --reset
```

## Common checks

- `biobot: ... Ollama ...`: open/start Ollama and make sure the configured model was
  downloaded with `ollama pull`.
- `the store is empty`: add PDFs and run `biobot ingest` first.
- A paper does not appear in search: check its subject folder and filename, then run
  `biobot ingest` again. AS Paper 1/2 PDFs are supported; other paper types are skipped.
- To see available commands: `biobot --help`.

For project details and parser limitations, see [README.md](README.md). Real-paper
parsing and answer quality have not been fully evaluated for every subject, so check
citations and mark-scheme wording when studying.
