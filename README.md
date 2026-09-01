# Inventory & POS System

A full-stack point-of-sale and inventory management system built with **Python, FastAPI, PostgreSQL, Streamlit, and JavaScript**.

The system combines a browser-based POS, member account management, product and recipe configuration, sales reporting, and inventory tracking through a shared PostgreSQL backend.

<p align="center">
  <img src="docs/images/pos-home-screen.png"
       alt="Inventory and POS System main point-of-sale interface"
       width="900">
</p>

---

## Overview

The Inventory & POS System connects point-of-sale activity with member accounting and physical inventory.

Sales can be processed for guests or charged to member accounts. Products can be connected to recipes so that completing a sale automatically consumes the appropriate quantities of the underlying inventory.

### Features

- Guest and member POS sales
- Member tabs, balances, payments, and credit limits
- Member account management
- Product and category management
- Product pricing management
- Recipe-based inventory depletion
- Real-time product availability
- Inventory adjustments and transaction history
- Low-stock monitoring
- Sales and transaction reporting
- REST API with API-key authentication and endpoint-specific rate limiting
- Separate Streamlit management interface

---

## Point of Sale

The browser-based POS is the primary sales interface.

Products are organized by category, current availability is displayed in the POS, and an order can be processed as a guest sale or assigned to a member account.

<p align="center">
  <img src="docs/images/members-pos.png"
       alt="POS interface with member account selected"
       width="900">
</p>

### Member Accounts

Members have individual accounts with running balances and configurable credit limits.

The system supports:

- Creating and editing members
- Member tabs
- Account balances
- Credit limits
- Payments
- Transaction history
- Account status
- Safe deletion and deactivation rules

Business rules are enforced by the application. For example, a member with an outstanding balance cannot simply be deleted.

<p align="center">
  <img src="docs/images/members-management.png"
       alt="Member account management interface"
       width="900">
</p>

---

## Inventory Management

A separate **Streamlit management application** provides tools for managing the physical inventory behind the POS.

<p align="center">
  <img src="docs/images/inventory-management.png"
       alt="Streamlit inventory management dashboard"
       width="900">
</p>

Inventory is tracked using physical quantities rather than only finished-product counts.

This allows recipes to connect products sold through the POS with the ingredients required to make them.

### Example

```text
Customer purchases product
          │
          ▼
    POS records sale
          │
          ▼
 Product recipe evaluated
          │
          ▼
Required ingredients calculated
          │
          ▼
 Inventory quantities depleted
          │
          ▼
Product availability recalculated
```

This keeps sales activity and physical inventory synchronized without requiring a manual inventory adjustment after every transaction.

---

## Products, Recipes & Pricing

Finished products are managed separately from the physical inventory used to produce them.

Recipes connect those two layers.

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Product Management</strong><br><br>
      <img src="docs/images/bar-products-management.png"
           alt="Bar product management interface">
    </td>
    <td width="50%" align="center">
      <strong>Recipe Management</strong><br><br>
      <img src="docs/images/recipe-management.png"
           alt="Recipe management interface">
    </td>
  </tr>
</table>

Product pricing can be managed independently from its recipe and physical inventory configuration.

<p align="center">
  <img src="docs/images/pricing-management.png"
       alt="Product pricing management interface"
       width="900">
</p>

---

## Sales & Transaction History

The system maintains transaction history for sales and member activity rather than simply updating current totals.

<p align="center">
  <img src="docs/images/sales-reports-pos.png"
       alt="POS sales and transaction reporting interface"
       width="900">
</p>

Transaction history provides visibility into:

- Guest sales
- Member sales
- Member payments
- Payment methods
- Transaction totals
- Individual sale details
- Sales activity over time

---

## Architecture

The application separates the user interfaces, API layer, business domains, and database responsibilities.

```text
┌─────────────────────┐             ┌─────────────────────┐
│       Web POS       │             │      Streamlit      │
│   HTML / CSS / JS   │             │ Inventory Management│
└──────────┬──────────┘             └──────────┬──────────┘
           │                                   │
           │ REST API                          │
           ▼                                   │
┌─────────────────────┐                        │
│       FastAPI       │                        │
│      REST API       │                        │
├─────────────────────┤                        │
│ Members             │                        │
│ Sales               │                        │
│ Products            │                        │
│ Inventory           │                        │
│ Bar / Recipes       │                        │
└──────────┬──────────┘                        │
           │                                   │
           └────────────────┬──────────────────┘
                            ▼
                   ┌─────────────────┐
                   │   PostgreSQL    │
                   │ Shared Database │
                   └─────────────────┘
```

The browser POS communicates with PostgreSQL through the FastAPI REST API.

The Streamlit management application currently accesses the shared PostgreSQL database directly.

---

## Backend Organization

FastAPI is organized by application domain rather than keeping all endpoints and models in a single module.

```text
src/
├── api.py
├── app.py
├── auth.py
├── database.py
├── rate_limit.py
│
├── models/
│   ├── bar.py
│   ├── inventory.py
│   ├── members.py
│   ├── products.py
│   └── sales.py
│
└── routers/
    ├── bar.py
    ├── inventory.py
    ├── members.py
    ├── products.py
    └── sales.py
```

`api.py` serves as the FastAPI application entry point while domain-specific endpoints and request models are maintained in their respective modules.

---

## Tech Stack

| Area | Technology |
|---|---|
| Backend | Python 3.12 |
| REST API | FastAPI |
| Data Validation | Pydantic |
| Database | PostgreSQL |
| Database Access | psycopg |
| Inventory UI | Streamlit |
| POS Frontend | HTML / CSS / JavaScript |
| Dependency Management | Poetry |
| API Documentation | OpenAPI / Swagger |
| Version Control | Git / GitHub |

---

# Running Locally

## Requirements

Before running the application, install:

- Python 3.12
- Poetry
- PostgreSQL
- Git

Clone the repository:

```bash
git clone https://github.com/allenpotts13/inventory-pos-system.git
cd inventory-pos-system
```

Install the project dependencies:

```bash
poetry install
```

---

## Environment Configuration

Create a local environment file from the included example.

### Windows PowerShell

```powershell
Copy-Item .env.example .env
```

### macOS / Linux

```bash
cp .env.example .env
```

Update `.env` with the appropriate PostgreSQL connection information and API credentials.

> Environment files and Streamlit secrets are intentionally excluded from version control.

---

# Database Setup

Create an empty PostgreSQL database before starting the applications.

The SQL scripts in the `sql/` directory must be executed in the correct order because later scripts depend on database objects created by earlier scripts.

```text
sql/
├── schema.sql
├── triggers.sql
├── views.sql
└── seed_demo.sql
```

## Execution Order

```text
1. schema.sql
2. triggers.sql
3. views.sql
4. seed_demo.sql
```

### What Each Script Does

| Script | Purpose |
|---|---|
| `schema.sql` | Creates the database schema, tables, types, constraints, and indexes |
| `triggers.sql` | Creates database triggers used for automatic application behavior |
| `views.sql` | Creates views used by the POS, inventory system, and reporting |
| `seed_demo.sql` | Adds optional demonstration data for testing the application |

The demo seed script is optional if you want to begin with an empty application database.

### Example Using `psql`

```bash
psql -U postgres -d inventory_pos -f sql/schema.sql
psql -U postgres -d inventory_pos -f sql/triggers.sql
psql -U postgres -d inventory_pos -f sql/views.sql
psql -U postgres -d inventory_pos -f sql/seed_demo.sql
```

Replace `postgres` and `inventory_pos` with your PostgreSQL username and database name.

---

# Starting the System

The application consists of **three locally running components**.

For development, open three terminal windows from the project root.

## 1. Start the FastAPI Backend

```bash
poetry run uvicorn src.api:app --reload
```

The API will be available at:

```text
http://127.0.0.1:8000
```

Interactive Swagger documentation:

```text
http://127.0.0.1:8000/docs
```

---

## 2. Start the Inventory Management App

In a second terminal:

```bash
poetry run streamlit run src/app.py
```

Streamlit will display the local application address when the server starts.

---

## 3. Start the Web POS

In a third terminal:

```bash
poetry run python -m http.server 5500
```

When started from the repository root, open:

```text
http://127.0.0.1:5500/web_pos/
```

The Web POS communicates with the FastAPI backend running on port `8000`.

### Development Layout

```text
Terminal 1
└── poetry run uvicorn src.api:app --reload
        │
        └── FastAPI / REST API
            http://127.0.0.1:8000


Terminal 2
└── poetry run streamlit run src/app.py
        │
        └── Inventory Management


Terminal 3
└── poetry run python -m http.server 5500
        │
        └── Web POS
            http://127.0.0.1:5500/web_pos/
```

---

# API

FastAPI automatically provides interactive OpenAPI documentation while the backend is running.

```text
http://127.0.0.1:8000/docs
```

The API is divided into application domains including:

```text
/members
/sales
/products
/stock
/inventory
/bar
```

Example endpoints include:

```http
GET /products
GET /stock
GET /inventory/items

GET /members
GET /members/{member_id}

GET /bar/products
GET /bar/sales/recent

POST /sales
POST /sales/member
POST /bar/sales
```

Protected API routes use API-key authentication.

---

# Security

The application includes several safeguards for protecting API access and sensitive configuration:

- **API-key authentication** protects FastAPI endpoints from unauthenticated access.
- **Environment-based secrets** keep database credentials, API keys, and application passwords out of source code.
- **Constant-time credential comparison** is used when validating authentication values.
- **Endpoint-specific rate limiting** helps protect the API from excessive requests and basic abuse.
- **Configurable CORS policies** allow browser access to be restricted to approved origins.
- **Pydantic validation** validates incoming API request data.
- **Parameterized SQL queries** are used for database operations rather than constructing queries from raw user input.

## Rate Limiting

Rate-limit policies are centralized in `src/rate_limit.py` and applied based on the type of API operation.

| Operation | Limit |
|---|---:|
| Read operations | 120 requests/minute |
| Write operations | 30 requests/minute |
| Sales and payment transactions | 20 requests/minute |
| Delete operations | 10 requests/minute |

Clients that exceed an endpoint's configured limit receive an HTTP `429 Too Many Requests` response.

Sensitive configuration is supplied through environment variables. The repository includes `.env.example` with placeholder values for local setup, while actual environment files and Streamlit secrets are excluded from version control.

---

# Project Status

The core application workflow is currently functional.

- [x] Guest POS sales
- [x] Member POS sales
- [x] Member account management
- [x] Member balances and credit limits
- [x] Member payments
- [x] Product management
- [x] Product pricing
- [x] Recipe management
- [x] Recipe-based inventory depletion
- [x] Inventory adjustments
- [x] Low-stock monitoring
- [x] Sales and transaction history
- [x] FastAPI REST API
- [x] API authentication and rate limiting
- [x] Streamlit inventory management
- [x] PostgreSQL persistence
- [ ] Automated test suite
- [ ] Production deployment
- [ ] Expanded reporting and analytics

---

<details>
<summary><strong>Additional Screenshot — Integration Status</strong></summary>

<br>

<p align="center">
  <img src="docs/images/pos-integration-status.png"
       alt="POS integration status"
       width="900">
</p>

</details>

---

# Why I Built It

This project explores how the individual pieces of a real operational application work together rather than treating the POS, inventory system, API, and database as isolated components.

A completed sale can affect multiple parts of the system:

```text
Sale
 ├── Transaction History
 ├── Member Account
 │    └── Balance / Credit
 │
 └── Product
      └── Recipe
           └── Inventory
                └── Updated Availability
```

Building the system provided hands-on experience with relational data modeling, REST API design, business rules, transaction processing, inventory logic, frontend development, and application architecture.

---

## Author

**Allen Potts**

Built as a hands-on software and data engineering project using Python, PostgreSQL, FastAPI, Streamlit, and JavaScript.