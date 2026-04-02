# Honours Research Project — Programming Journal Validator

A research tool that automatically validates student claims in programming journals against their GitHub commit history using Large Language Models. Developed as part of an Honours research project and deployed on AWS EC2, where it is triggered via SSH on demand.

The system cross-references what students wrote in their journals with what they actually committed to version control, using an LLM to classify claims and judge whether each claim is supported by evidence in the commit history.

---

## How It Works

The pipeline has three main stages:

**1. Preprocessing** — Reads student journals (DOCX/PDF or Excel) and rosters, then matches each student to their GitHub account and retrieves their repository details.

**2. Remote Processing** — For each student, the LLM:
- Extracts discrete claims from the journal text
- Retrieves and summarises commits from GitHub within a date range
- Judges each claim as validated, partially validated, or not validated against the commit evidence
- Optionally performs a self-refine pass to improve accuracy

**3. Postprocessing** — Parses the LLM's delimited responses into structured counts and writes results to Excel.

The system supports two course formats (CS235 and CS399), which differ in how claims are sourced and how students are identified. New formats can be added by subclassing the relevant base classes — the system auto-discovers variants at runtime via reflection.

---

## How to Run

This project is designed to run with LLM inference offloaded to an AWS EC2 instance equipped with a GPU (CUDA). The local machine handles the GUI and coordinates processing via SSH; the EC2 instance does the heavy lifting.

**Prerequisites:**

- An EC2 instance with Python, project dependencies installed, Ollama running, and CUDA available
- The project cloned on both the local machine and the EC2 instance
- A GitHub personal access token with access to the relevant organisation's repositories

**Setup:**

1. Create a `.env` file in the project root (or use `key_manager.py` to populate it) with the following values:

   ```
   EC2_HOSTNAME=<your-ec2-public-hostname-or-ip>
   EC2_USERNAME=<ssh-username>          # typically "ubuntu" or "ec2-user"
   EC2_KEY_PATH=<path-to-your-.pem-key>
   GITHUB_TOKEN=<your-github-personal-access-token>
   ```

2. Ensure the EC2 instance is running and reachable via SSH using the key at `EC2_KEY_PATH`.

3. On the EC2 instance, make sure Ollama is running and the required model is available (default: `llama3.1:8b-instruct-q8_0`).

**Running:**

Launch the main GUI from the project root on your local machine:

```bash
python gui.py
```

From there, configure your run (course format, date range, input files, etc.) and start processing. Results are displayed in real time via `results_gui.py`, which is spawned automatically.

---

## Entry Points

| File | Purpose |
|------|---------|
| `gui.py` | Main GUI for configuring and launching a processing run |
| `results_gui.py` | Real-time results display with charts and per-student cards; spawned by the main GUI |
| `call_judgement_json.py` | CLI entry point for batch processing — takes an input JSON, runs the pipeline, writes output JSON. Usage: `python call_judgement_json.py [INPUT_JSON] [OUTPUT_JSON] [REFINE_ITERATIONS]` |
| `key_manager.py` | Manages API tokens and credentials stored in `.env` |
| `set_roster_file.py` | Utility to import a roster file into the correct location. Usage: `python set_roster_file.py [git\|canvas] [FILE_PATH]` |

---

## Module Reference

### `processing/`

The core processing pipeline.

**`judgement_manager.py`** — Top-level orchestrator. Coordinates preprocessing, remote processing, and postprocessing into a single `process()` call. Handles logging, checkpointing, and optional UPI/repo whitelisting.

**`judgement_preprocessor.py`** — Merges student claims with roster data and GitHub account information to produce a structured table. Generates per-repository JSON payloads for the remote processor. Dispatches to a course-format-specific `InputProcessorCore` and `GithubAccountMatcher` variant.

**`judgement_remote_processor.py`** — The main LLM processing logic. For each student, runs three stages: journal claim classification, commit retrieval and validation, and optional self-refine. Uses `OllamaClassifier` for inference and `CommitSweeper` for GitHub data.

**`judgement_postprocessor.py`** — Parses the structured delimiter output from the LLM (`total / validated / partially validated / not validated`) into numeric counts.

#### `processing/claim_file_processors/`

Handles reading student claims from source files.

**`input_processor.py`** — Abstract base class (`InputProcessorCore`) using a variant/registration pattern. Subclasses are auto-discovered at runtime.

**`input_processor_variants/235_input_processor.py`** — Reads CS235 group evaluation Excel files. Finds the self-responsibility criterion and extracts each student's self-reported contributions.

**`input_processor_variants/399_input_processor.py`** — Reads CS399 individual journal submissions (DOCX or PDF). Requires a Canvas roster to map Canvas IDs to UPIs.

#### `processing/git_collection/`

GitHub integration and commit analysis.

**`commit_sweeper.py`** — GitHub API client. Authenticates, selects an organisation and repository, retrieves all commits by a given author within a date range (across main and non-main branches), and generates structured JSON summaries. Uses `ThreadPoolExecutor` for parallel API calls.

**`commit_diff_summarizer.py`** — Extracts semantic information from commit diffs: modified functions, classes, control structures, and imports. Supports Python, JavaScript, Java, and C++. Skips large files and common noise directories (e.g. `node_modules`, `venv`).

**`git_utils.py`** — Shared utilities: comparing non-main branches with main, grouping commits by author, generating date intervals for parallel processing, and parsing Canvas journal filenames.

#### `processing/git_account_matchers/`

**`github_account_matcher.py`** — Abstract base class for mapping student identifiers to GitHub usernames. CS235 variant uses `roster_identifier`; CS399 variant uses `identifier`.

#### `processing/journal_parsing/`

**`journal_parser.py`** — Extracts plain text from DOCX files (via `python-docx`) and PDFs (via Apache Tika). Normalises whitespace and formatting.

**`student_log_processing.py`** — Parses remote processing log output into a results table using regex patterns to find delimited sections.

### `classification/`

**`classification/journal_classification/ollama_classifier.py`** — LLM inference client using Ollama. Default model: `llama3.1:8b-instruct-q8_0`. Handles journal claim extraction, commit validation prompts, and a two-step self-refine loop (critic → refinement). Uses `%BEGIN%`/`%END%` delimiters for structured output parsing. System prompts are stored under `artificial_data/prompting/`.

### `artificial_data/`

Tools for generating and analysing synthetic training data.

**`journal_entry_generator.py`** — Generates synthetic journal entries using OpenAI (GPT-4o-mini) for training and evaluation purposes. Supports batch generation by task type with configurable word counts and class distributions.

**`journal_statistics.py`** — Analyses real journal statistics (length distributions, word frequencies) and compares them to synthetic data. Produces visualisations of real vs. synthetic distributions.

### `legacy/`

Older or deprecated code kept for reference.

**`legacy/SSH/auto_ssh_manager.py`** — Earlier SSH orchestration layer that managed the full remote workflow from the GUI side: connecting to EC2, waking the Ollama service, sending journal files, running the judgement script, retrieving results, and updating the GUI via an observer pattern. Superseded by the current architecture.

---

## Course Format Variants

The system uses a variant/registration pattern to support different course formats without changing core logic. Each format specifies its own `InputProcessorCore` subclass and `GithubAccountMatcher` subclass, which are auto-discovered at startup.

| Format | Claims Source | Roster | Student Grouping |
|--------|--------------|--------|-----------------|
| CS235 | Excel group evaluation forms | Git roster | Teams/groups |
| CS399 | Individual DOCX/PDF journals | Git roster + Canvas roster | Individual students |

---

## Known Issues and Suggested Improvements

This project was completed under significant time and resource constraints (Honours-level, low funding), for the purpose of evaluating the potential for this type of system in an academic environment. The following are known limitations that would matter to anyone seriously extending or deploying this system.

**Edge case robustness**

The pipeline does not reliably survive all edge cases. Unexpected GitHub API responses (rate limits, malformed data, missing fields) and unusual LLM outputs can cause silent failures or uncaught exceptions at various points in the pipeline. A production-quality version would need comprehensive error handling and retry logic throughout `judgement_remote_processor.py` and `commit_sweeper.py`.

**LLM model size**

The default model (`llama3.1:8b-instruct-q8_0`) is far too small for reliable claim validation. It was chosen solely due to hardware and funding constraints. A significantly larger model is strongly recommended. This can be changed in one of two ways:
- Edit the default value in [ollama_classifier.py:8](classification/journal_classification/ollama_classifier.py#L8)
- Set a `MODEL` (or equivalent) variable in the EC2 instance's `.env` and update [judgement_remote_processor.py:111](processing/judgement_remote_processor.py#L111) to pass it when constructing the `OllamaClassifier`

**Local execution**

The EC2-based remote architecture exists purely because sufficient local hardware was unavailable during development, and access to university lab machines could not be obtained. If a machine with adequate GPU resources is available, the remote processing step could be run entirely locally — Ollama runs on any machine with a supported GPU, and `call_judgement_json.py` can be invoked directly without any SSH layer. The SSH orchestration in `gui.py` and the legacy `auto_ssh_manager.py` would simply not be needed.

**Commit summarisation**

The `CommitDiffSummarizer` class produces shallow, regex-based summaries of code changes. These miss semantic intent and provide weak evidence for the LLM to reason against. This should be replaced with an LLM-powered summarisation step — for example, using Claude or a similar model to generate meaningful, context-aware descriptions of what each commit actually did and why it matters in the context of the student's claims.

---

## Requirements and Dependencies

This project uses the following libraries. Credit and thanks to the authors of each.

| Library | Purpose |
|---------|---------|
| [pandas](https://pandas.pydata.org/) | Data manipulation and Excel/CSV I/O |
| [NumPy](https://numpy.org/) | Numerical operations |
| [SciPy](https://scipy.org/) | Statistical analysis (distribution fitting) |
| [python-docx](https://python-docx.readthedocs.io/) | Reading DOCX journal files |
| [Apache Tika](https://tika.apache.org/) (via [tika-python](https://github.com/chrismattmann/tika-python)) | PDF text extraction — requires Java 7 or later |
| [PyGithub](https://pygithub.readthedocs.io/) | GitHub API client for commit retrieval |
| [ollama](https://github.com/ollama/ollama-python) | Local LLM inference client |
| [openai](https://github.com/openai/openai-python) | OpenAI API client (synthetic data generation) |
| [transformers](https://huggingface.co/docs/transformers/) | Hugging Face model utilities |
| [torch](https://pytorch.org/) | PyTorch deep learning framework |
| [scikit-learn](https://scikit-learn.org/) | ML utilities |
| [matplotlib](https://matplotlib.org/) | Plotting and visualisation |
| [openpyxl](https://openpyxl.readthedocs.io/) | Excel file read/write |
| [paramiko](https://www.paramiko.org/) | SSH client for remote execution |
| [requests](https://docs.python-requests.org/) | HTTP requests |
| [pytz](https://pythonhosted.org/pytz/) | Timezone handling |
| [tiktoken](https://github.com/openai/tiktoken) | Token counting for OpenAI models |
| [sentencepiece](https://github.com/google/sentencepiece) | Subword tokenisation |
| [protobuf](https://protobuf.dev/) | Protocol buffer serialisation |
| [tkcalendar](https://github.com/j4321/tkcalendar) | Date picker widget for Tkinter GUI |

**Note:** Apache Tika is a Java application. Java version 7 or later must be present for PDF parsing to function.
