# NEXUS AI · V5

NEXUS is a local project studio built with Python, Streamlit and Ollama. Describe a small website, web app, command-line tool or Python function. NEXUS generates the files, runs checks and packages the result as a ZIP. You can review changes, edit the code and rerun tests before exporting.

## Set up on Windows

Install Python 3.11, Git, Ollama, Node.js and Docker Desktop with Linux containers. Start Ollama and Docker Desktop, then open PowerShell.

```powershell
git clone https://github.com/rakesh-clutch/NEXUS-AI.git
cd NEXUS-AI
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen2.5-coder:3b
docker pull python:3.11-slim
.\Start_NEXUS_V5.cmd --check
.\venv\Scripts\python.exe -m unittest test_nexus5
.\Start_NEXUS_V5.cmd
```

The launcher opens [the dashboard](http://127.0.0.1:8503) in Chrome if installed. Keep the terminal open. To stop the dashboard, press Ctrl+C after pausing or finishing your build.

The health check reports `False` before the dashboard starts. The offline tests use temporary databases and test doubles. They do not call Ollama or Docker. Node.js is required for the JavaScript checks.

## Try a first build

In **Studio**, choose **Python function**, select **Fast** and enter the following request.

> Write a function called minutes_to_seconds(minutes) that returns the number of seconds in a non-negative integer number of minutes. Raise ValueError for negative values.

Select **Start project**. Review the generated code and tests. Check that 0 returns 0, 2 returns 120 and −1 raises an error.

## Project types

- Website in Fast mode builds a searchable collection with Home, Explore and About pages. Qwen supplies the text and selects a theme. Full mode writes a custom single-page HTML, CSS and JavaScript app. Each page must link styles.css as a stylesheet and reference app.js in a script tag. Node.js on PATH is required for syntax checking. Checked means the static checks passed. Review the files and test behavior separately. The preview renders a limited layout without active scripts or forms.
- Web app generates a Python module plus a local form, JSON API, CLI and tests. After reviewing the extracted code, use python server.py in an isolated environment and visit http://127.0.0.1:8765 on that same machine. This is a local demo server.
- Python CLI creates a command-line interface for your functions. Run python cli.py to see the available operations. In Web app and Python CLI modes ask for named parameters, simple JSON input and JSON-compatible results. The **Try it** button runs a single operation inside a fresh Docker container.
- Python function creates main.py and test_main.py with documentation.

## Python build modes

- Fast uses Qwen for implementation and tests. The plan, checks summary and guide are templates. Validation retries and repair may add extra requests.
- Full uses Qwen for planning, implementation, tests, review and documentation. The model works through the stages sequentially.
- The optional adviser discussion asks two or three roles and an architect for suggestions. Select features before approving the build. These roles all use the selected local model.
- The Windows notification switch requests one system alert at completion, approval or error. Audibility depends on Windows sound settings.
- Pause stops at a model chunk or stage boundary. Resume restarts the unfinished stage. Use History to reopen a project after closing the browser. Starting a revision preserves the parent project.

## Understanding a result

- Passed means the Docker test suite returned success on these exact source and test files. Model-written tests may miss requirements. Inspect both files and try extra cases in Edit and retest.
- Review means there is conflicting evidence or a repair failed. Check Test results for the logs and proposed changes. A second draft can be generated from the brief and public function signatures without seeing the tests. Shared assertion failures are sent to review. Otherwise a model diagnosis may allow a repair, with up to two candidate implementations in total. Only a candidate passing the unchanged tests can replace the original automatically.
- Draft means isolated execution was turned off. Error means a stage stopped before completion. Resolve the message and choose Resume project.
- Download project ZIP packages the plan, source, tests, review, guide and test results. Draft downloads are labeled. Read generated code before using it outside the container.

## Local storage and limits

Projects, saved chat facts, source and logs are stored as plain text in nexus_v5.sqlite3. Chat turns are kept in the browser session on the server. Avoid credentials and private records.

The verifier uses python:3.11-slim with networking disabled, no host mounts, a read-only root, temporary storage, a non-root user, a 35-second timeout, a 192 MB memory cap and one CPU. The limits apply to the test container. Ollama runs separately and can use substantial CPU.
