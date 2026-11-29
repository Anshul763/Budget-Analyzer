# Budget Analyzer

A command-line personal finance management and data analysis application built in Python for the **Computational Thinking and Programming (2026CSAE100)** course at Bennett University.

---

## Project Overview

Budget Analyzer allows users to register isolated accounts, log income and expenses, set overall and category-wise monthly budgets, track savings goals, and analyze spending patterns. Beyond personal tracking, the program implements custom sorting algorithms with efficiency benchmarks, a rule-based decision tree for budget alerts, and automated visual reporting.

---

## Features

### 1. User Account Management
* **Registration & Sign-In:** Alphanumeric usernames with password validation (minimum 4 characters)[cite: 1].
* **Security:** Passwords are stored using salted SHA-256 hashing (`hashlib.sha256` with an 8-byte random hex salt)[cite: 1].
* **Isolated Storage:** Each user's financial ledger is persisted automatically to a separate JSON file inside `budget_data/`[cite: 1].
* **Profile Management:** Users can update their passwords after verifying their current credentials[cite: 1].

### 2. Income & Expense Tracking
* **Full CRUD Operations:** Add, view, edit, and delete both income and expense records[cite: 1].
* **Transaction Details:** Logs amount (formatted in `Rs.`), date (`DD-MM-YYYY` input, stored as `YYYY-MM-DD`), source (for income), category, payment method (`Cash`, `UPI`, or `Card`), and optional notes[cite: 1].
* **Aggregated Totals:** View total income or expenses grouped by month (`YYYY-MM`) and year (`YYYY`)[cite: 1].

### 3. Category Management
* **Default Categories:** Comes pre-configured with `Food`, `Travel`, `Rent`, `Bills`, `Shopping`, and `Healthcare`[cite: 1].
* **Custom Categories:** Create custom expense categories either from the Category Management menu or on the fly while logging an expense[cite: 1].

### 4. Budget Planning & Decision-Tree Alerts
* **Budget Limits:** Configure an overall monthly spending budget as well as individual monthly limits per category[cite: 1].
* **Decision-Tree Alert Engine:** Evaluates spending against limits and historical monthly averages, outputting both the alert status and the exact traversal path through the decision tree[cite: 1]:
  * `NO_BUDGET`: No budget limit configured[cite: 1].
  * `SAFE`: Spending is under 80% of the set limit[cite: 1].
  * `WARNING`: Spending has reached or exceeded the 80% warning threshold (`WARN_AT = 80.0`)[cite: 1].
  * `EXCEEDED_STABLE`: Spending exceeded the limit, but remains within 20% of historical average spending[cite: 1].
  * `EXCEEDED_RISING`: Spending exceeded the limit and is more than 20% above historical average spending[cite: 1].
* **Actionable Suggestions:** Identifies the highest-spending flexible category (excluding fixed costs like `Rent`) to recommend where to cut back[cite: 1].

### 5. Savings Goals
* Set target amounts and deadlines (`DD-MM-YYYY`) for specific goals[cite: 1].
* Log incremental contributions and view completion percentage, remaining balance, and estimated monthly savings required to meet the deadline[cite: 1].

### 6. Search & Multi-Criteria Filtering
Filter transactions across income and expenses by keyword text, transaction type (`income`/`expense`), category, minimum/maximum amount, date range (`DD-MM-YYYY`), or specific month (`YYYY-MM`)[cite: 1].

### 7. Reports, Analytics & Visual Charts
* **Summary Tables (`pandas`):** Generates monthly summaries (income, expenses, savings, savings rate %, budget usage %) and category-by-month pivot tables with total share percentages[cite: 1].
* **Automated Plain-English Insights:** Computes top spending categories, flexible vs. fixed cost leaders, month-over-month category changes, savings rate ranges, weekend vs. weekday spending share, and dominant payment methods[cite: 1].
* **Top Expenses Ranking:** Uses a custom **Merge Sort** implementation to rank the top 5 largest expenses[cite: 1].
* **Sorting Algorithm Benchmark:** Compares **Bubble Sort** (with early-exit optimization), **Insertion Sort**, **Merge Sort**, and Python's built-in `sorted()` across input sizes `n = 25, 100, 400, 1600`, tracking exact comparison counts and execution times (ms)[cite: 1].
* **PNG Charts (`matplotlib`):** Exports 4 charts to the `output/` directory[cite: 1]:
  1. `chart1_income_vs_expenses.png` — Monthly income vs. expenses bar chart with budget threshold line[cite: 1].
  2. `chart2_category_vs_limit.png` — Horizontal bar chart comparing latest month category spend against category limits[cite: 1].
  3. `chart3_category_trend.png` — Category spending trends across months[cite: 1].
  4. `chart4_sorting_comparison.png` — Log-log plot comparing comparison counts across sorting algorithms[cite: 1].

---

## Course & Experiential Learning Mapping

| Activity | Concept | Implementation in `budget_analyzer.py` |
| :--- | :--- | :--- |
| **Activity 3** | Problem Decomposition | Modular functions separating CLI menus, storage, calculations, sorting, alerts, and reporting[cite: 1]. |
| **Activity 4** | Card Sorting & Efficiency | `bubble_sort()`, `insertion_sort()`, `merge_sort()`, `top_expenses()`, and `compare_sorts()`[cite: 1]. |
| **Activity 5** | Decision Tree | `decide()` and `generate_alerts()` returning alert states alongside full decision-path traces[cite: 1]. |
| **Activity 6** | Object Modelling | `Transaction` base class inherited by `Income` and `Expense`, aggregated with `Category`, `Budget`, and `SavingsGoal` inside `Ledger`[cite: 1]. |
| **Activity 7** | Data Interpretation | `monthly_table()`, `category_table()`, `build_insights()`, and `make_charts()` powered by `pandas` and `matplotlib`[cite: 1]. |

---

## Requirements & Installation

* **Python 3.8+**
* **Required library:** `pandas`[cite: 1]
* **Optional library:** `matplotlib` (required only for generating PNG charts; all CLI features and tables work without it)[cite: 1]

Install dependencies using `pip`:

```bash
pip install pandas matplotlib
