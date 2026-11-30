# Seasonal Apiary Planner

An Advanced Algorithms Experiential Learning (EL) project for planning seasonal migratory beekeeping schedules across candidate apiary locations.

## Project Purpose

**Seasonal Apiary Planner** helps evaluate candidate apiary sites and plan a month-by-month relocation schedule across a 12-month cycle by balancing seasonal floral forage availability, site suitability, and inter-site relocation distance.

> **Note:** This repository is currently initialized with the project skeleton and illustrative sample datasets only. Optimization algorithms (such as Dynamic Programming and Greedy baselines) and application views will be implemented in subsequent stages.

## Folder Structure

```text
seasonal-apiary-planner/
  app.py
  optimizer.py
  suitability.py
  map_view.py
  forage_view.py
  baseline.py
  evaluation.py
  data/
    locations.csv
    flowering_calendar.csv
    travel_matrix.csv
  results/
    optimized_schedule.csv
    algorithm_comparison.csv
  assets/
  requirements.txt
  README.md
  .gitignore
```

## Sample Datasets Notice

The CSV files in `data/` are **illustrative sample datasets** created solely to support early development and testing before verified project data is collected:

- `data/locations.csv`: Contains 4 fictional candidate locations with plausible Karnataka coordinates and illustrative environmental/accessibility scores. These are **not** verified apiary locations or measured environmental values.
- `data/flowering_calendar.csv`: Contains **simulated** monthly forage scores (between `0` and `1`) across all 12 months for the 4 sample locations.
- `data/travel_matrix.csv`: Contains **sample geographical distance estimates** (in kilometres) between the 4 locations. These are symmetric, non-negative illustrative estimates and are **not** verified road distances.

## Setup & Installation

Navigate into the project directory:

```bash
cd seasonal-apiary-planner
```

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Windows (Command Prompt)

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
