# drone-rating-model

[![Python v3.12](https://img.shields.io/badge/python-v3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/) [![Tests](https://img.shields.io/badge/tests-20%20passed-brightgreen.svg)]()

[**About the Project**](#about-the-project) | [**Pricing Logic**](#pricing-logic) | [**Getting Started**](#getting-started-) | [**Usage**](#usage) | [**Design Decisions**](#design-decisions)

# About the Project

Python implementation of a UAV exposure rating model for drone insurance pricing. Calculates hull and third-party liability (TPL) premiums for a fleet of drones and their detachable cameras, replicating the spreadsheet-based rating logic from `hx_Interview_Model.xlsm`.

# Project Structure

```
├── modelling_case_study.py    # Main rating engine
├── tests/
│   ├── __init__.py
│   └── test_model.py          # 20 tests validated against spreadsheet
├── .gitignore
└── README.md
```

# Built With

[![Python v3.12](https://img.shields.io/badge/python-v3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/) Standard library only (`math`, `json`) — no third-party packages.

# Pricing Logic

| Coverage | Method | Key Inputs |
|---|---|---|
| **Hull** | Value × base rate × weight adjustment | Drone value, max take-off weight |
| **TPL** | Value × base rate × Riebesell ILF | Drone value, liability limit, excess |
| **Camera Hull** | Value × max drone hull rate | Camera value, drone fleet rates |

The **Riebesell ILF** (Increased Limit Factor) prices specific layers of liability cover using the curve:

```
ILF(x) = (x / base_limit) ^ log₂(1 + z)
Layer ILF = ILF(limit + excess) − ILF(excess)
```

# Extensions

1. **Flight Limit** — When a fleet warrants a maximum of _n_ drones airborne simultaneously, the _n_ most expensive drones pay full premium; the rest pay a flat £150 ground-risk charge.
2. **Camera Surplus** — When cameras outnumber camera-capable drones, the most valuable cameras pay full rate; the rest pay a flat £50 storage charge.

# Getting Started 

# Installation

To clone the repo:

`git clone https://github.com/YOUR_USERNAME/drone-rating-model`

No dependencies to install — standard library only.

# Running

```bash
python modelling_case_study.py
```

# Testing

```bash
python tests/test_model.py
```

# Usage

# Sample Output

```
  PREMIUM REPORT: Drones R Us
  Underwriter: Michael
  Broker: AON (30% brokerage)
  Max drones in air: 2

  DRONE PREMIUMS
  Serial          Value Weight        Hull Rate       Hull        TPL      Total
  AAA-111      £ 10,000 0 - 5kg          6.000% £   150.00 £     0.00 £   150.00
  BBB-222      £ 12,000 10 - 20kg        9.600% £ 1,152.00 £   126.49 £ 1,278.49
  AAA-123      £ 15,000 5 - 10kg         7.200% £ 1,080.00 £    91.62 £ 1,171.62

  CAMERA PREMIUMS
  Serial          Value       Rate    Premium
  ZZZ-999      £  5,000     7.200% £   360.00
  YYY-888      £  2,500     7.200% £   180.00
  XXX-777      £  1,500     7.200% £    50.00
  WWW-666      £  2,000     7.200% £    50.00

  PREMIUM SUMMARY
                          Net        Gross
  Drone - Hull         £ 2,382.00  £ 3,402.86
  Drone - TPL          £   218.11  £   311.59
  Camera - Hull        £   640.00  £   914.29
  TOTAL                £ 3,240.11  £ 4,628.74
```

# Design Decisions

**Data structure** — All intermediate values (base rates, weight adjustments, ILFs) are stored directly in the input data structure using `dict.update()`, so the full calculation chain is visible when the object is printed.

**Calculation order** — The pipeline respects dependencies: drone hull premiums first, then TPL, then cameras (which depend on max drone hull rate), then extensions, then summary.

**Function design** — Rating functions are pure and independently testable. Each function documents which spreadsheet cells it replicates.

**Riebesell implementation** — The ILF exponent is `log₂(1 + z)`, translated directly from the VBA macro in Module1 of the spreadsheet (`Application.Log(1 + riebesell_z, 2)`).

# Assumptions

- Weight categories must match the Parameters sheet exactly (string matching)
- Drones with value = 0 are treated as inactive (calculated fields set to `None`)
- Extension 1 sorts by total premium (hull + TPL) to determine which drones are grounded
- Extension 2 sorts by camera value to determine which cameras are spare
- Gross premium = net / (1 − brokerage), where brokerage is a percentage of gross