"""
Budget Analyzer - Milestone 2 (Python Project, CSAE100)

How the code maps to the Experiential Learning activities
---------------------------------------------------------
Activity 3  Problem Decomposition : the program is split into small functions /
            modules (recording, categories, monthly calculation, budget
            comparison, summary, analysis, alerts). See the section banners.
Activity 4  Card Sorting          : bubble_sort, insertion_sort and merge_sort
            (each counts its comparisons) + compare_sorts() for efficiency.
Activity 5  Decision Tree         : decide() is the budget-alert decision tree.
            It returns the outcome AND the path taken through the tree.
Activity 6  Object Modelling      : Transaction -> Income / Expense, Category,
            Budget, SavingsGoal, Ledger (aggregates all of them).
Activity 7  Data Interpretation   : monthly_table(), category_table(),
            build_insights() and make_charts() (pandas + matplotlib).

Run:
    python budget_analyzer.py            interactive app (register / sign in)
    python budget_analyzer.py --sample   interactive app with a demo account
                                         (user: demo, password: demo123)
    python budget_analyzer.py --demo     print the full analysis on SAMPLE data
                                         and save charts + sample CSV
"""

import argparse
import csv
import hashlib
import json
import os
import random
import time
from collections import defaultdict
from datetime import date, datetime

import pandas as pd

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:          # charts are optional; everything else still works
    plt = None

DATA_DIR = "budget_data"
DEFAULT_CATEGORIES = ["Food", "Travel", "Rent", "Bills", "Shopping", "Healthcare"]
PAYMENT_METHODS = ["Cash", "UPI", "Card"]
WARN_AT = 80.0               # % of a limit at which a warning is shown


# ======================================================================
# Small helpers
# ======================================================================
def parse_date(text):
    """DD-MM-YYYY (what the user types) -> YYYY-MM-DD (how we store it)."""
    return datetime.strptime(text.strip(), "%d-%m-%Y").strftime("%Y-%m-%d")


def show_date(iso):
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")


def rs(value):
    return f"Rs.{value:,.2f}"


# ======================================================================
# ACTIVITY 6 - OBJECT MODEL
# ======================================================================
class Transaction:
    """Base class: anything that has an amount, a date and a note."""
    kind = "transaction"

    def __init__(self, amount, day, note=""):
        if amount <= 0:
            raise ValueError("Amount must be greater than zero.")
        self.amount = float(amount)
        self.date = day                      # stored as YYYY-MM-DD
        self.note = note

    @property
    def month(self):
        return self.date[:7]

    @property
    def year(self):
        return self.date[:4]

    def to_dict(self):
        return {"kind": self.kind, "amount": self.amount,
                "date": self.date, "note": self.note}


class Income(Transaction):
    kind = "income"

    def __init__(self, amount, day, source="Other", note=""):
        super().__init__(amount, day, note)
        self.source = source

    def to_dict(self):
        d = super().to_dict()
        d["source"] = self.source
        return d

    def describe(self):
        return f"{rs(self.amount)} | {show_date(self.date)} | {self.source}"


class Expense(Transaction):
    kind = "expense"

    def __init__(self, amount, day, category, method="Cash", note=""):
        super().__init__(amount, day, note)
        self.category = category
        self.method = method

    def to_dict(self):
        d = super().to_dict()
        d.update({"category": self.category, "method": self.method})
        return d

    def describe(self):
        return (f"{rs(self.amount)} | {show_date(self.date)} | {self.category} | "
                f"{self.method} | {self.note}")


def record_from_dict(d):
    if d["kind"] == "income":
        return Income(d["amount"], d["date"], d.get("source", "Other"), d.get("note", ""))
    return Expense(d["amount"], d["date"], d["category"], d.get("method", "Cash"), d.get("note", ""))


class Category:
    def __init__(self, name, custom=False):
        self.name = name
        self.custom = custom

    def to_dict(self):
        return {"name": self.name, "custom": self.custom}


class Budget:
    """An overall monthly budget plus optional per-category limits."""

    def __init__(self, monthly=0.0, limits=None):
        self.monthly = float(monthly)
        self.limits = dict(limits or {})

    def remaining(self, spent):
        return self.monthly - spent

    def usage(self, spent):
        """Budget usage in %, or None if no budget has been set."""
        return spent / self.monthly * 100 if self.monthly > 0 else None

    def to_dict(self):
        return {"monthly": self.monthly, "limits": self.limits}


class SavingsGoal:
    def __init__(self, name, target, deadline, saved=0.0):
        self.name = name
        self.target = float(target)
        self.deadline = deadline             # YYYY-MM-DD
        self.saved = float(saved)

    def add_saving(self, amount):
        if amount <= 0:
            raise ValueError("Amount must be greater than zero.")
        self.saved += amount

    def remaining(self):
        return max(0.0, self.target - self.saved)

    def progress(self):
        return self.saved / self.target * 100 if self.target else 0.0

    def monthly_needed(self, today=None):
        today = today or date.today()
        days = (datetime.strptime(self.deadline, "%Y-%m-%d").date() - today).days
        if days <= 0:
            return self.remaining()
        return self.remaining() / max(1.0, days / 30)

    def to_dict(self):
        return {"name": self.name, "target": self.target,
                "deadline": self.deadline, "saved": self.saved}


class Ledger:
    """One user's complete financial record (aggregates all the objects above)."""

    def __init__(self):
        self.categories = [Category(n) for n in DEFAULT_CATEGORIES]
        self.incomes, self.expenses, self.goals = [], [], []
        self.budget = Budget()

    # ---- categories -------------------------------------------------
    def category_names(self):
        return [c.name for c in self.categories]

    def add_category(self, name):
        name = name.strip().title()
        if not name:
            raise ValueError("Category name cannot be empty.")
        if name in self.category_names():
            raise ValueError(f"Category '{name}' already exists.")
        self.categories.append(Category(name, custom=True))
        return name

    # ---- recording (add / edit / delete) ----------------------------
    def add_income(self, amount, day, source="Other", note=""):
        rec = Income(amount, day, source, note)
        self.incomes.append(rec)
        return rec

    def add_expense(self, amount, day, category, method="Cash", note=""):
        if category not in self.category_names():
            raise ValueError(f"Unknown category: {category}")
        rec = Expense(amount, day, category, method, note)
        self.expenses.append(rec)
        return rec

    def edit_record(self, record, **changes):
        if "amount" in changes and changes["amount"] <= 0:
            raise ValueError("Amount must be greater than zero.")
        if "category" in changes and changes["category"] not in self.category_names():
            raise ValueError(f"Unknown category: {changes['category']}")
        for field, value in changes.items():
            setattr(record, field, value)

    def delete_record(self, record):
        (self.incomes if record.kind == "income" else self.expenses).remove(record)

    # ---- monthly calculations ---------------------------------------
    def months(self):
        return sorted({r.month for r in self.incomes + self.expenses})

    def total_income(self, month):
        return sum(r.amount for r in self.incomes if r.month == month)

    def total_expenses(self, month):
        return sum(r.amount for r in self.expenses if r.month == month)

    def category_breakdown(self, month):
        out = defaultdict(float)
        for e in self.expenses:
            if e.month == month:
                out[e.category] += e.amount
        return dict(out)

    def monthly_summary(self, month):
        inc, exp = self.total_income(month), self.total_expenses(month)
        return {"month": month, "income": inc, "expenses": exp,
                "savings": inc - exp, "budget_usage": self.budget.usage(exp)}

    # ---- search & filters -------------------------------------------
    def search(self, text=None, kind=None, category=None, min_amount=None,
               max_amount=None, start=None, end=None, month=None):
        results = []
        for r in self.incomes + self.expenses:
            if kind and r.kind != kind:
                continue
            if category and (r.kind != "expense" or r.category != category):
                continue
            if min_amount is not None and r.amount < min_amount:
                continue
            if max_amount is not None and r.amount > max_amount:
                continue
            if start and r.date < start:
                continue
            if end and r.date > end:
                continue
            if month and r.month != month:
                continue
            if text:
                blob = " ".join(str(v) for v in r.to_dict().values()).lower()
                if text.lower() not in blob:
                    continue
            results.append(r)
        return sorted(results, key=lambda r: r.date)

    # ---- saving / loading -------------------------------------------
    def to_dict(self):
        return {"categories": [c.to_dict() for c in self.categories],
                "incomes": [r.to_dict() for r in self.incomes],
                "expenses": [r.to_dict() for r in self.expenses],
                "budget": self.budget.to_dict(),
                "goals": [g.to_dict() for g in self.goals]}

    @classmethod
    def from_dict(cls, data):
        led = cls()
        led.categories = [Category(c["name"], c.get("custom", False)) for c in data["categories"]]
        led.incomes = [record_from_dict(d) for d in data["incomes"]]
        led.expenses = [record_from_dict(d) for d in data["expenses"]]
        led.budget = Budget(data["budget"]["monthly"], data["budget"]["limits"])
        led.goals = [SavingsGoal(**g) for g in data["goals"]]
        return led

    def save(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path):
        if not os.path.exists(path):
            return cls()
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


def export_csv(ledger, path):
    """Write every transaction to a CSV file (used for the sample data set)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["type", "date", "amount", "category_or_source", "payment_method", "note"])
        for r in sorted(ledger.incomes + ledger.expenses, key=lambda r: r.date):
            if r.kind == "income":
                w.writerow(["income", r.date, r.amount, r.source, "", r.note])
            else:
                w.writerow(["expense", r.date, r.amount, r.category, r.method, r.note])


# ======================================================================
# ACTIVITY 4 - CARD SORTING AND EFFICIENCY COMPARISON
# Each sort returns (sorted_list, number_of_comparisons).
# ======================================================================
def bubble_sort(items, key=lambda x: x):
    a, comps = list(items), 0
    for i in range(len(a) - 1):
        swapped = False
        for j in range(len(a) - 1 - i):
            comps += 1
            if key(a[j]) > key(a[j + 1]):
                a[j], a[j + 1] = a[j + 1], a[j]
                swapped = True
        if not swapped:                      # already sorted -> stop early
            break
    return a, comps


def insertion_sort(items, key=lambda x: x):
    a, comps = list(items), 0
    for i in range(1, len(a)):
        current, j = a[i], i - 1
        while j >= 0:
            comps += 1
            if key(a[j]) > key(current):
                a[j + 1] = a[j]
                j -= 1
            else:
                break
        a[j + 1] = current
    return a, comps


def merge_sort(items, key=lambda x: x):
    comps = [0]

    def split_and_merge(lst):
        if len(lst) <= 1:
            return lst
        mid = len(lst) // 2
        left, right = split_and_merge(lst[:mid]), split_and_merge(lst[mid:])
        merged, i, j = [], 0, 0
        while i < len(left) and j < len(right):
            comps[0] += 1
            if key(left[i]) <= key(right[j]):
                merged.append(left[i]); i += 1
            else:
                merged.append(right[j]); j += 1
        merged.extend(left[i:])
        merged.extend(right[j:])
        return merged

    return split_and_merge(list(items)), comps[0]


def top_expenses(ledger, n=5, month=None):
    """Largest expenses first, ranked with our own merge sort."""
    items = ledger.expenses if month is None else [e for e in ledger.expenses if e.month == month]
    ordered, _ = merge_sort(items, key=lambda e: e.amount)
    return ordered[::-1][:n]


def compare_sorts(sizes=(25, 100, 400, 1600), seed=1):
    """Run every sort on random 'expense amounts' of growing size."""
    rng = random.Random(seed)
    algorithms = (("Bubble sort", bubble_sort), ("Insertion sort", insertion_sort),
                  ("Merge sort", merge_sort))
    rows = []
    for n in sizes:
        data = [round(rng.uniform(20, 2000), 2) for _ in range(n)]
        for name, fn in algorithms:
            start = time.perf_counter()
            result, comps = fn(data)
            ms = (time.perf_counter() - start) * 1000
            assert result == sorted(data), f"{name} produced a wrong order"
            rows.append({"n": n, "Algorithm": name, "Comparisons": comps,
                         "Time (ms)": round(ms, 3)})
        start = time.perf_counter()
        sorted(data)
        rows.append({"n": n, "Algorithm": "Built-in sorted()", "Comparisons": None,
                     "Time (ms)": round((time.perf_counter() - start) * 1000, 3)})
    return pd.DataFrame(rows)


# ======================================================================
# ACTIVITY 5 - DECISION TREE (budget alerts)
#
#   Budget set?
#   |- NO  -> NO_BUDGET
#   |- YES -> Spent > limit?
#             |- YES -> Spending >20% above usual?
#             |         |- YES -> EXCEEDED_RISING
#             |         |- NO  -> EXCEEDED_STABLE
#             |- NO  -> Usage >= 80% of limit?
#                       |- YES -> WARNING
#                       |- NO  -> SAFE
# ======================================================================
def decide(name, spent, limit, prev_avg):
    """Return (outcome, message, path_through_the_tree)."""
    path = []
    if not limit or limit <= 0:
        path.append("Budget set? NO")
        return "NO_BUDGET", f"{name}: no budget set. Set a limit to track it.", path
    path.append("Budget set? YES")
    usage = spent / limit * 100
    if spent > limit:
        path.append(f"Spent > limit? YES ({usage:.0f}% used)")
        if prev_avg > 0 and spent > prev_avg * 1.2:
            pct = (spent / prev_avg - 1) * 100
            path.append(f"Spending >20% above usual? YES ({pct:.0f}% above)")
            return ("EXCEEDED_RISING",
                    f"{name}: EXCEEDED by {rs(spent - limit)} and {pct:.0f}% above your usual "
                    f"spend. Review recent purchases and cut back.", path)
        path.append("Spending >20% above usual? NO")
        return ("EXCEEDED_STABLE",
                f"{name}: EXCEEDED by {rs(spent - limit)}, in line with past months. "
                f"Raise the limit or trim this category permanently.", path)
    path.append(f"Spent > limit? NO ({usage:.0f}% used)")
    if usage >= WARN_AT:
        path.append(f"Usage >= {WARN_AT:.0f}%? YES")
        return ("WARNING",
                f"{name}: {usage:.0f}% of the limit used, {rs(limit - spent)} left. Slow down.", path)
    path.append(f"Usage >= {WARN_AT:.0f}%? NO")
    return "SAFE", f"{name}: on track ({usage:.0f}% used).", path


def generate_alerts(ledger, month):
    """Run the decision tree for the overall budget and every category limit."""
    prior = [m for m in ledger.months() if m < month]
    totals = [ledger.total_expenses(m) for m in prior]
    overall_avg = sum(totals) / len(totals) if totals else 0
    alerts = [("Overall", *decide("Overall", ledger.total_expenses(month),
                                  ledger.budget.monthly, overall_avg))]
    current = ledger.category_breakdown(month)
    for cat, limit in ledger.budget.limits.items():
        past = [ledger.category_breakdown(m).get(cat, 0) for m in prior]
        avg = sum(past) / len(past) if past else 0
        alerts.append((cat, *decide(cat, current.get(cat, 0), limit, avg)))
    return alerts


# ======================================================================
# ACTIVITY 7 - DATA INTERPRETATION (pandas + matplotlib)
# ======================================================================
def expense_frame(ledger):
    df = pd.DataFrame([e.to_dict() for e in ledger.expenses])
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.strftime("%Y-%m")
    return df


def monthly_table(ledger):
    rows = []
    for m in ledger.months():
        s = ledger.monthly_summary(m)
        rows.append({
            "Month": m, "Income": s["income"], "Expenses": s["expenses"],
            "Savings": s["savings"],
            "Savings %": s["savings"] / s["income"] * 100 if s["income"] else float("nan"),
            "Budget used %": s["budget_usage"] if s["budget_usage"] is not None else float("nan")})
    return pd.DataFrame(rows).set_index("Month") if rows else pd.DataFrame()


def category_table(ledger):
    df = expense_frame(ledger)
    if df.empty:
        return pd.DataFrame()
    t = df.pivot_table(index="category", columns="month", values="amount",
                       aggfunc="sum", fill_value=0)
    t["Total"] = t.sum(axis=1)
    t["Share %"] = t["Total"] / t["Total"].sum() * 100
    return t.sort_values("Total", ascending=False)


def _pct_text(new, old):
    return "new spending" if old == 0 else f"{(new / old - 1) * 100:+.0f}%"


def build_insights(ledger):
    """Plain-English findings, all computed from the data (nothing hard-coded)."""
    df, mt, ct = expense_frame(ledger), monthly_table(ledger), category_table(ledger)
    if df.empty or mt.empty:
        return ["Not enough data yet. Add some income and expenses first."]
    out = []
    month_cols = [c for c in ct.columns if c not in ("Total", "Share %")]

    top = ct.index[0]
    out.append(f"Highest-spending category overall: {top} ({rs(ct.loc[top, 'Total'])}, "
               f"{ct.loc[top, 'Share %']:.1f}% of all spending).")
    non_rent = ct.drop(index="Rent", errors="ignore")
    if top == "Rent" and not non_rent.empty:
        nxt = non_rent.index[0]
        out.append(f"Excluding Rent (a fixed cost), the biggest flexible category is {nxt} "
                   f"({non_rent.loc[nxt, 'Share %']:.1f}% of all spending).")

    hi, lo = mt["Expenses"].idxmax(), mt["Expenses"].idxmin()
    out.append(f"Spending was highest in {hi} ({rs(mt.loc[hi, 'Expenses'])}) and lowest in {lo} "
               f"({rs(mt.loc[lo, 'Expenses'])}), a gap of {rs(mt.loc[hi, 'Expenses'] - mt.loc[lo, 'Expenses'])}.")

    if len(month_cols) >= 2:
        a, b = month_cols[-2], month_cols[-1]
        change = ct[b] - ct[a]
        up, down = change.idxmax(), change.idxmin()
        out.append(f"{a} -> {b}: {up} rose the most ({rs(change[up])}, {_pct_text(ct.loc[up, b], ct.loc[up, a])}).")
        if change[down] < 0:
            out.append(f"{a} -> {b}: {down} fell the most ({rs(change[down])}, {_pct_text(ct.loc[down, b], ct.loc[down, a])}).")

    best, worst = mt["Savings %"].idxmax(), mt["Savings %"].idxmin()
    out.append(f"Savings rate ranged from {mt.loc[worst, 'Savings %']:.1f}% ({worst}) to "
               f"{mt.loc[best, 'Savings %']:.1f}% ({best}).")

    weekend = df[df["date"].dt.dayofweek >= 5]["amount"].sum() / df["amount"].sum() * 100
    out.append(f"Weekends (2 of 7 days = 28.6% of days) account for {weekend:.1f}% of spending.")

    methods = df.groupby("method")["amount"].sum().sort_values(ascending=False)
    out.append(f"Most-used payment method by value: {methods.index[0]} "
               f"({methods.iloc[0] / methods.sum() * 100:.1f}% of spending).")

    if ledger.budget.monthly > 0:
        over = [m for m in mt.index if mt.loc[m, "Expenses"] > ledger.budget.monthly]
        out.append(("Months over the " + rs(ledger.budget.monthly) + " budget: " + ", ".join(over) + ".")
                   if over else "No month exceeded the overall budget.")
    return out


def make_charts(ledger, outdir):
    """Save the charts as PNG files and return their paths."""
    if plt is None:
        print("matplotlib is not installed - skipping charts (pip install matplotlib).")
        return []
    os.makedirs(outdir, exist_ok=True)
    mt, ct = monthly_table(ledger), category_table(ledger)
    if mt.empty or ct.empty:
        return []
    files = []

    def save(fig, name):
        path = os.path.join(outdir, name)
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        files.append(path)

    # 1. Income vs expenses per month
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x, w = list(range(len(mt))), 0.38
    ax.bar([i - w / 2 for i in x], mt["Income"], w, label="Income")
    ax.bar([i + w / 2 for i in x], mt["Expenses"], w, label="Expenses")
    if ledger.budget.monthly > 0:
        ax.axhline(ledger.budget.monthly, linestyle="--", color="red", label="Monthly budget")
    ax.set_xticks(x)
    ax.set_xticklabels(mt.index)
    ax.set_ylabel("Rs.")
    ax.set_title("Income vs Expenses by Month")
    ax.legend()
    save(fig, "chart1_income_vs_expenses.png")

    # 2. Latest month: spending per category vs its limit
    month_cols = [c for c in ct.columns if c not in ("Total", "Share %")]
    latest = month_cols[-1]
    cur = ct[latest].sort_values()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(cur.index, cur.values)
    for i, cat in enumerate(cur.index):
        limit = ledger.budget.limits.get(cat)
        if limit:
            ax.plot([limit, limit], [i - 0.4, i + 0.4], color="red", linewidth=2,
                    label="Category limit" if i == 0 else None)
    ax.set_xlabel("Rs.")
    ax.set_title(f"Spending by Category vs Limit - {latest}")
    if ledger.budget.limits:
        handles, labels = ax.get_legend_handles_labels()
        if not labels:
            ax.plot([], [], color="red", linewidth=2, label="Category limit")
        ax.legend()
    save(fig, "chart2_category_vs_limit.png")

    # 3. Category spending by month
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ct[month_cols].plot(kind="bar", ax=ax)
    ax.set_ylabel("Rs.")
    ax.set_xlabel("")
    ax.set_title("Category Spending by Month")
    ax.tick_params(axis="x", rotation=30)
    save(fig, "chart3_category_trend.png")

    # 4. Sorting efficiency (Activity 4)
    sc = compare_sorts()
    sc = sc[sc["Comparisons"].notna()]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for name, grp in sc.groupby("Algorithm"):
        ax.plot(grp["n"], grp["Comparisons"], marker="o", label=name)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Number of expense records (n)")
    ax.set_ylabel("Comparisons")
    ax.set_title("Sorting Efficiency: Comparisons vs Input Size")
    ax.legend()
    save(fig, "chart4_sorting_comparison.png")
    return files


# ======================================================================
# Sample data (clearly synthetic - generated by a fixed random seed)
# ======================================================================
def build_sample_ledger(seed=2026):
    rng = random.Random(seed)
    L = Ledger()
    L.add_category("Subscriptions")
    L.budget = Budget(16000, {"Food": 4500, "Travel": 1500, "Shopping": 2000, "Bills": 1800,
                              "Healthcare": 1000, "Subscriptions": 450})
    for idx, (y, m) in enumerate([(2026, 7), (2026, 8), (2026, 9), (2026, 10)]):
        def d(day):
            return date(y, m, day).isoformat()

        L.add_income(15000, d(1), "Allowance", "Monthly allowance")
        if m in (8, 10):
            L.add_income(rng.choice([2500, 3000, 3500]), d(rng.randint(10, 20)), "Freelance", "Project payment")

        L.add_expense(5500, d(3), "Rent", "UPI", "Monthly rent share")
        L.add_expense(299, d(5), "Bills", "UPI", "Mobile recharge")
        L.add_expense(rng.randint(500, 700), d(8), "Bills", "UPI", "Internet")
        L.add_expense(rng.randint(400, 900), d(15), "Bills", "UPI", "Electricity")
        L.add_expense(119, d(6), "Subscriptions", "Card", "Music app")
        L.add_expense(199, d(7), "Subscriptions", "Card", "Video streaming")

        for _ in range(24 + idx * 2):                       # food spending creeps up
            L.add_expense(rng.randint(70, 260) + idx * 8, d(rng.randint(1, 28)), "Food",
                          rng.choice(["UPI", "UPI", "Cash", "Card"]), "Meal / snacks")
        for _ in range(8):
            L.add_expense(rng.randint(30, 350), d(rng.randint(1, 28)), "Travel",
                          rng.choice(["UPI", "Cash"]), "Metro / cab")
        shopping_count, shopping_range = (4, (600, 1800)) if m == 10 else (2, (300, 1200))
        for _ in range(shopping_count):                     # October: festive-season spike
            L.add_expense(rng.randint(*shopping_range), d(rng.randint(1, 28)), "Shopping",
                          rng.choice(["UPI", "Card"]), "Clothes / accessories")
        if m in (8, 10):
            L.add_expense(rng.randint(200, 700), d(rng.randint(1, 28)), "Healthcare", "UPI", "Medicines")

    L.goals = [SavingsGoal("Emergency Fund", 20000, "2026-12-31", 6500),
               SavingsGoal("Laptop", 60000, "2027-06-30", 12000)]
    return L


# ======================================================================
# Printing helpers + full report (used by --demo and the Reports menu)
# ======================================================================
def print_alerts(ledger, month):
    print(f"\n--- Budget alerts for {month} (decision-tree outcomes) ---")
    for scope, outcome, message, path in generate_alerts(ledger, month):
        print(f"[{outcome}] {message}")
        print("    path: " + "  ->  ".join(path))
    flexible = category_table(ledger).drop(index="Rent", errors="ignore")   # rent is a fixed cost
    if not flexible.empty:
        print(f"\nSuggestion: {flexible.index[0]} is your biggest flexible category "
              f"({flexible.iloc[0]['Share %']:.1f}% of spending) - the best place to look for savings.")


def print_sort_comparison():
    df = compare_sorts()
    df["Comparisons"] = df["Comparisons"].map(lambda v: "-" if pd.isna(v) else f"{int(v):,}")
    print(df.to_string(index=False))
    print("(Comparison counts are exact and repeatable; times vary slightly per run.)")


def print_full_report(ledger, outdir="output"):
    mt, ct = monthly_table(ledger), category_table(ledger)
    if mt.empty:
        print("No data yet.")
        return
    print("\n=== 1. MONTHLY SUMMARY (Rs.) ===")
    print(mt.round(1).to_string())
    print("\n=== 2. SPENDING BY CATEGORY AND MONTH (Rs.) ===")
    print(ct.round(1).to_string())
    print("\n=== 3. KEY INSIGHTS ===")
    for i, line in enumerate(build_insights(ledger), 1):
        print(f"{i}. {line}")
    print_alerts(ledger, ledger.months()[-1])
    print("\n=== 4. TOP 5 EXPENSES (ranked with merge sort) ===")
    for i, e in enumerate(top_expenses(ledger, 5), 1):
        print(f"{i}. {e.describe()}")
    print("\n=== 5. SORTING EFFICIENCY COMPARISON ===")
    print_sort_comparison()
    files = make_charts(ledger, outdir)
    if files:
        print("\nCharts saved:")
        for f in files:
            print("  " + f)


# ======================================================================
# User accounts
# ======================================================================
def users_path():
    return os.path.join(DATA_DIR, "users.json")


def load_users():
    if os.path.exists(users_path()):
        with open(users_path(), encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_users(users):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(users_path(), "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)


def hash_password(password, salt):
    return hashlib.sha256((salt + password).encode()).hexdigest()


def make_user_record(password):
    salt = os.urandom(8).hex()
    return {"salt": salt, "hash": hash_password(password, salt)}


def check_password(users, username, password):
    rec = users.get(username)
    return bool(rec) and hash_password(password, rec["salt"]) == rec["hash"]


def ledger_path(username):
    return os.path.join(DATA_DIR, f"{username}.json")


# ======================================================================
# Input helpers
# ======================================================================
def ask(prompt):
    return input(prompt).strip()


def ask_amount(prompt="Enter amount: "):
    while True:
        try:
            value = float(ask(prompt))
            if value > 0:
                return value
            print("Amount must be greater than zero.")
        except ValueError:
            print("Please enter a number.")


def ask_date(prompt="Enter date (DD-MM-YYYY, blank = today): "):
    while True:
        text = ask(prompt)
        if not text:
            return date.today().isoformat()
        try:
            return parse_date(text)
        except ValueError:
            print("Invalid date. Use DD-MM-YYYY.")


def ask_pick(title, options):
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        text = ask(f"{title} (number): ")
        if text.isdigit() and 1 <= int(text) <= len(options):
            return options[int(text) - 1]
        print("Invalid choice.")


def ask_month(ledger):
    months = ledger.months()
    default = months[-1] if months else date.today().strftime("%Y-%m")
    while True:
        text = ask(f"Month (YYYY-MM, blank = {default}): ") or default
        try:
            datetime.strptime(text, "%Y-%m")
            return text
        except ValueError:
            print("Invalid month. Use YYYY-MM, e.g. 2026-10.")


def ask_changes(fields):
    """fields = [(attribute, label, value_shown, cast), ...]. A blank answer keeps the old value."""
    changes = {}
    for attr, label, shown, cast in fields:
        text = ask(f"{label} [{shown}] (blank = keep): ")
        if text:
            changes[attr] = cast(text)
    return changes


def list_records(records):
    if not records:
        print("  (none)")
    for i, r in enumerate(records, 1):
        print(f"  {i}. {r.describe()}")


def pick_record(records):
    list_records(records)
    if not records:
        return None
    text = ask("Record number (blank to cancel): ")
    if text.isdigit() and 1 <= int(text) <= len(records):
        return records[int(text) - 1]
    return None


def print_totals(records, label):
    by_month, by_year = defaultdict(float), defaultdict(float)
    for r in records:
        by_month[r.month] += r.amount
        by_year[r.year] += r.amount
    print(f"\n{label} by month:")
    for k in sorted(by_month):
        print(f"  {k}: {rs(by_month[k])}")
    print(f"{label} by year:")
    for k in sorted(by_year):
        print(f"  {k}: {rs(by_year[k])}")


# ======================================================================
# Menus (ACTIVITY 3 - each menu is its own small function)
# ======================================================================
def income_menu(L):
    while True:
        print("\n--- Income Management ---\n1. Add income\n2. View income\n3. Edit income\n"
              "4. Delete income\n5. Totals by month / year\n6. Back")
        c = ask("Choice: ")
        try:
            if c == "1":
                amount, day = ask_amount(), ask_date()
                L.add_income(amount, day, ask("Source: ") or "Other", ask("Note (optional): "))
                print("Income added.")
            elif c == "2":
                list_records(L.incomes)
            elif c == "3":
                r = pick_record(L.incomes)
                if r:
                    L.edit_record(r, **ask_changes([
                        ("amount", "Amount", r.amount, float),
                        ("date", "Date DD-MM-YYYY", show_date(r.date), parse_date),
                        ("source", "Source", r.source, str)]))
                    print("Income updated.")
            elif c == "4":
                r = pick_record(L.incomes)
                if r:
                    L.delete_record(r)
                    print("Income deleted.")
            elif c == "5":
                print_totals(L.incomes, "Income")
            elif c == "6":
                return
            else:
                print("Invalid choice!")
        except ValueError as err:
            print("Error:", err)


def expense_menu(L):
    while True:
        print("\n--- Expense Management ---\n1. Add expense\n2. View expenses\n3. Edit expense\n"
              "4. Delete expense\n5. Totals by month / year\n6. Back")
        c = ask("Choice: ")
        try:
            if c == "1":
                amount, day = ask_amount(), ask_date()
                print("Categories:")
                cat = ask_pick("Category", L.category_names() + ["+ Create new category"])
                if cat.startswith("+"):
                    cat = L.add_category(ask("New category name: "))
                method = ask_pick("Payment method", PAYMENT_METHODS)
                L.add_expense(amount, day, cat, method, ask("Note (optional): "))
                print("Expense added successfully!")
            elif c == "2":
                list_records(L.expenses)
            elif c == "3":
                r = pick_record(L.expenses)
                if r:
                    L.edit_record(r, **ask_changes([
                        ("amount", "Amount", r.amount, float),
                        ("date", "Date DD-MM-YYYY", show_date(r.date), parse_date),
                        ("category", "Category", r.category, str.title),
                        ("method", "Payment method", r.method, str),
                        ("note", "Note", r.note, str)]))
                    print("Expense updated.")
            elif c == "4":
                r = pick_record(L.expenses)
                if r:
                    L.delete_record(r)
                    print("Expense deleted.")
            elif c == "5":
                print_totals(L.expenses, "Expenses")
            elif c == "6":
                return
            else:
                print("Invalid choice!")
        except ValueError as err:
            print("Error:", err)


def category_menu(L):
    while True:
        print("\n--- Category Management ---\n1. View categories\n2. Add custom category\n3. Back")
        c = ask("Choice: ")
        if c == "1":
            for cat in L.categories:
                print("  -", cat.name, "(custom)" if cat.custom else "")
        elif c == "2":
            try:
                print("Added:", L.add_category(ask("Category name: ")))
            except ValueError as err:
                print("Error:", err)
        elif c == "3":
            return
        else:
            print("Invalid choice!")


def show_budget_status(L, month):
    spent, b = L.total_expenses(month), L.budget
    if b.monthly > 0:
        print(f"\nOverall budget {rs(b.monthly)} | spent {rs(spent)} | "
              f"remaining {rs(b.remaining(spent))} ({b.usage(spent):.1f}% used)")
    else:
        print("\nNo overall monthly budget set.")
    breakdown = L.category_breakdown(month)
    for cat, limit in b.limits.items():
        s = breakdown.get(cat, 0)
        print(f"  {cat:<14} spent {rs(s):>14} of {rs(limit):>14}  (remaining {rs(limit - s)})")
    print_alerts(L, month)


def budget_menu(L):
    while True:
        print("\n--- Budget Planning ---\n1. Set overall monthly budget\n2. Set category budget\n"
              "3. Show remaining budget and warnings\n4. Back")
        c = ask("Choice: ")
        if c == "1":
            L.budget.monthly = ask_amount("Monthly budget: ")
            print("Budget saved.")
        elif c == "2":
            cat = ask_pick("Category", L.category_names())
            L.budget.limits[cat] = ask_amount(f"Monthly limit for {cat}: ")
            print("Category budget saved.")
        elif c == "3":
            show_budget_status(L, ask_month(L))
        elif c == "4":
            return
        else:
            print("Invalid choice!")


def goals_menu(L):
    while True:
        print("\n--- Savings Goals ---\n1. Add goal\n2. Add savings to a goal\n"
              "3. View progress\n4. Back")
        c = ask("Choice: ")
        try:
            if c == "1":
                L.goals.append(SavingsGoal(ask("Goal name: "), ask_amount("Target amount: "),
                                           ask_date("Deadline (DD-MM-YYYY): ")))
                print("Goal added.")
            elif c == "2":
                if not L.goals:
                    print("No goals yet.")
                    continue
                goal = ask_pick("Goal", [g.name for g in L.goals])
                next(g for g in L.goals if g.name == goal).add_saving(ask_amount("Amount saved: "))
                print("Progress updated.")
            elif c == "3":
                if not L.goals:
                    print("No goals yet.")
                for g in L.goals:
                    print(f"  {g.name}: {rs(g.saved)} / {rs(g.target)} ({g.progress():.1f}%), "
                          f"remaining {rs(g.remaining())}, deadline {show_date(g.deadline)}, "
                          f"needs about {rs(g.monthly_needed())} per month")
            elif c == "4":
                return
            else:
                print("Invalid choice!")
        except ValueError as err:
            print("Error:", err)


def search_menu(L):
    print("\n--- Search & Filters (blank = skip a filter) ---")
    try:
        text = ask("Text in note/source/category: ") or None
        kind = ask("Type (income/expense): ").lower() or None
        category = ask("Category: ").title() or None
        lo = ask("Minimum amount: ")
        hi = ask("Maximum amount: ")
        start = ask("From date DD-MM-YYYY: ")
        end = ask("To date DD-MM-YYYY: ")
        month = ask("Month YYYY-MM: ") or None
        found = L.search(text, kind, category,
                         float(lo) if lo else None, float(hi) if hi else None,
                         parse_date(start) if start else None, parse_date(end) if end else None, month)
    except ValueError:
        print("Invalid filter value.")
        return
    print(f"\n{len(found)} matching transaction(s):")
    for r in found:
        print(f"  [{r.kind}] {r.describe()}")


def summary_view(L):
    month = ask_month(L)
    s = L.monthly_summary(month)
    print(f"\n--- Monthly Summary: {month} ---")
    print(f"Total income  : {rs(s['income'])}")
    print(f"Total expenses: {rs(s['expenses'])}")
    print(f"Savings       : {rs(s['savings'])}")
    print("Budget usage  : " + (f"{s['budget_usage']:.1f}%" if s["budget_usage"] is not None else "no budget set"))
    print("Spending by category:")
    for cat, amt in sorted(L.category_breakdown(month).items(), key=lambda kv: -kv[1]):
        print(f"  {cat:<14} {rs(amt)}")


def reports_menu(L):
    while True:
        print("\n--- Reports & Analysis ---\n1. Highest spending category (month)\n"
              "2. Compare months\n3. Save charts\n4. Full analysis report\n"
              "5. Top expenses (merge sort)\n6. Sorting efficiency comparison\n7. Back")
        c = ask("Choice: ")
        if c == "7":
            return
        if c in "12345" and not L.expenses:
            print("Add some expenses first.")
            continue
        if c == "1":
            month = ask_month(L)
            breakdown = L.category_breakdown(month)
            if breakdown:
                top = max(breakdown, key=breakdown.get)
                print(f"Highest spending category in {month}: {top} ({rs(breakdown[top])})")
            else:
                print("No expenses in that month.")
        elif c == "2":
            print(monthly_table(L).round(1).to_string())
            print()
            print(category_table(L).round(1).to_string())
        elif c == "3":
            print("Saved:", *make_charts(L, "output"), sep="\n  ")
        elif c == "4":
            print_full_report(L)
        elif c == "5":
            for i, e in enumerate(top_expenses(L, 5), 1):
                print(f"{i}. {e.describe()}")
        elif c == "6":
            print_sort_comparison()
        else:
            print("Invalid choice!")


def run_session(username, ledger):
    path = ledger_path(username)
    menus = {"1": income_menu, "2": expense_menu, "3": category_menu, "4": budget_menu,
             "5": goals_menu, "6": search_menu}
    try:
        while True:
            print(f"\n--- Budget Analyzer ({username}) ---\n1. Income Management\n"
                  "2. Expense Management\n3. Category Management\n4. Budget Planning\n"
                  "5. Savings Goals\n6. Search & Filters\n7. Monthly Summary\n"
                  "8. Reports & Analysis\n9. Budget Alerts & Suggestions\n10. Logout")
            c = ask("Enter your choice: ")
            if c in menus:
                menus[c](ledger)
            elif c == "7":
                summary_view(ledger)
            elif c == "8":
                reports_menu(ledger)
            elif c == "9":
                if ledger.expenses:
                    print_alerts(ledger, ask_month(ledger))
                else:
                    print("Add some expenses first.")
            elif c == "10":
                break
            else:
                print("Invalid choice!")
            ledger.save(path)
    finally:
        ledger.save(path)
        print("Records saved. Logged out.")


def account_menu():
    users = load_users()
    while True:
        print("\n--- Budget Analyzer ---\n1. Register\n2. Sign in\n3. Manage profile\n4. Exit")
        c = ask("Choice: ")
        if c == "1":
            name = ask("Choose a username: ").lower()
            if not name.isalnum() or name in users:
                print("Username must be letters/digits only and not already taken.")
                continue
            pw = ask("Choose a password (min 4 characters): ")
            if len(pw) < 4:
                print("Password too short.")
                continue
            users[name] = make_user_record(pw)
            save_users(users)
            print("Registered. You can now sign in.")
        elif c == "2":
            name = ask("Username: ").lower()
            if check_password(users, name, ask("Password: ")):
                run_session(name, Ledger.load(ledger_path(name)))
            else:
                print("Wrong username or password.")
        elif c == "3":
            name = ask("Username: ").lower()
            if check_password(users, name, ask("Current password: ")):
                new = ask("New password (min 4 characters): ")
                if len(new) >= 4:
                    users[name] = make_user_record(new)
                    save_users(users)
                    print("Password changed.")
                else:
                    print("Password too short.")
            else:
                print("Wrong username or password.")
        elif c == "4":
            print("Thank you for using Budget Analyzer!")
            return
        else:
            print("Invalid choice!")


def main():
    parser = argparse.ArgumentParser(description="Budget Analyzer - Milestone 2")
    parser.add_argument("--demo", action="store_true", help="print full analysis of the SAMPLE data set")
    parser.add_argument("--sample", action="store_true", help="start interactive app with demo account")
    parser.add_argument("--outdir", default="output", help="folder for charts / sample CSV")
    args = parser.parse_args()

    try:
        if args.demo:
            ledger = build_sample_ledger()
            export_csv(ledger, os.path.join(args.outdir, "sample_transactions.csv"))
            print("NOTE: all figures below come from SYNTHETIC SAMPLE DATA (fixed random seed).")
            print_full_report(ledger, args.outdir)
        elif args.sample:
            users = load_users()
            users["demo"] = make_user_record("demo123")
            save_users(users)
            build_sample_ledger().save(ledger_path("demo"))
            print("Demo account ready (sample data). Signing in as 'demo'.")
            run_session("demo", Ledger.load(ledger_path("demo")))
        else:
            account_menu()
    except (EOFError, KeyboardInterrupt):
        print("\nGoodbye!")


if __name__ == "__main__":
    main()
