# FindFunding

A cross-platform Python desktop application (PySide6 / Qt) and standalone web app for searching U.S. federal RFPs, contract solicitations, and grant funding opportunities by keyword.

## Run in Your Browser

Launch the live web version directly in any browser (no installation required):

**[Launch FindFunding Web App](https://farther-institute.github.io/findfunding/)**

*(Published automatically from `docs/index.html` on `main`; a standalone copy is also available in `web/index.html`.)*

## Features

- **Keyword Search**: Enter a keyword and click **Search** (or press `Enter`) to query federal funding databases in real time.
- **Grants.gov (Works Out of the Box)**: Searches federal grants and cooperative agreements across NIH, NSF, DOE, DoD, NASA, EPA, NOAA, USDA, and other agencies via the official Grants.gov REST API (`search2` & `fetchOpportunity`) with **no API key required**.
- **SAM.gov Contract Opportunities (Optional Free API Key)**: Searches federal contract RFPs, solicitations, combined synopses, and presolicitations via GSA's official SAM.gov Public Opportunities API v2.
- **Rich Opportunity Inspector**: Selecting any row displays the full synopsis, award floor/ceiling, eligibility criteria, agency contact details, and a one-click button to open the official federal listing in your browser.
- **Sort, Filter, and Export**: Sort chronologically by Posted or Close/Due date, filter listed results instantly, and export visible results to CSV.

## Desktop App Quick Start

Requires **Python 3.10+**.

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate      # On Windows: .venv\Scripts\activate

# 2. Install the application
pip install -e .

# 3. Launch the desktop app
findfunding
# or:
python -m findfunding
```

## Enabling SAM.gov Contract RFPs (Optional)

Grants.gov works immediately with zero configuration. To also include SAM.gov federal contract solicitations:

1. Sign in at [sam.gov](https://sam.gov/) with Login.gov (free).
2. Open **Profile → Account Details** and request a **Public API Key**.
3. In FindFunding, click **Settings**, paste your SAM.gov API key, and click **Save Settings** (or set the `SAM_API_KEY` environment variable before launching).

## Running Tests

```bash
pip install -e ".[dev]"
pytest
```

On headless Linux servers (without an X11/Wayland display):

```bash
QT_QPA_PLATFORM=offscreen pytest
```

## Packaging a Standalone Desktop Executable

You can bundle FindFunding into a standalone executable for Windows, macOS, or Linux using PyInstaller:

```bash
pip install -e ".[dev]"
pyinstaller --windowed --name FindFunding src/findfunding/__main__.py
```
