# HNNOIX Innovation Academy – Inventor Registration (Prototype)

A beginner-friendly prototype web application for registering inventors across four categories (**Junior Inventor**, **College Student**, **Faculty / Researcher**, and **Industry Professional**) with dynamic programme fees stored in SQLite, a mock payment flow, and a simple admin dashboard.

> **Prototype Note:** This project is intentionally simple. It uses a mock payment simulator (no real payment gateway), no login/authentication on `/admin`, and no email/SMS sending.

## Tech Stack

- **Frontend:** Plain HTML5, CSS3, and Vanilla JavaScript
- **Backend:** Python + Flask
- **Database:** SQLite (`hnnoix.db`, created and seeded automatically on startup)

## Folder Structure

```text
hnnoix/
├── app.py                  # Flask routes and server-side validation
├── db.py                   # SQLite schema, seed data, and helper queries
├── requirements.txt        # Python dependencies (Flask)
├── README.md               # Local setup instructions
├── hnnoix.db               # SQLite database (auto-generated on first run)
├── static/
│   ├── css/
│   │   └── style.css       # Responsive layout and HNNOIX styling
│   └── js/
│       └── form.js         # Client-side validation, age & fee calculation
└── templates/
    ├── base.html           # Shared header, navigation, and footer
    ├── index.html          # Home / Category Selection (4 cards)
    ├── register.html       # Category-specific registration forms
    ├── payment.html        # Mock payment page
    ├── confirmation.html   # Confirmation summary page
    └── admin.html          # Admin list, filters, view modal, status dropdown
```

## How to Run Locally

1. **Open a terminal in the project folder (`hnnoix`)**:
   ```bash
   cd hnnoix
   ```

2. **Create and activate a Python virtual environment** (already created if `venv/` exists):
   - **Windows (PowerShell):**
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
   - **macOS / Linux:**
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install Flask**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Start the Flask app**:
   ```bash
   python app.py
   ```

5. **Open in your browser**:
   - Registration Portal: `http://127.0.0.1:5000/`
   - Simple Admin Page: `http://127.0.0.1:5000/admin`

## Seeded Data

On first startup, `db.py` creates `hnnoix.db` and seeds:
1. **`programmes` table** (fee configuration):
   - `Junior Inventor Initiative` (`junior`, `6-8`): ₹9,000, 3 months
   - `Junior Inventor Initiative` (`junior`, `9-12`): ₹12,000, 3 months
   - `Certified Inventor Fellowship` (`college`, `-`): ₹18,000, 3 months
   - `Certified Inventor Fellowship` (`faculty`, `-`): ₹24,000, 3 months
   - `Certified Inventor Fellowship` (`professional`, `-`): ₹30,000, 3 months
2. **4 sample registrations** (one per category):
   - `HNX-JR-0001` (Junior Inventor – Paid / Confirmed)
   - `HNX-CS-0001` (College Student – Paid / Under Verification)
   - `HNX-FR-0001` (Faculty / Researcher – Payment Pending / Submitted)
   - `HNX-IP-0001` (Industry Professional – Payment Failed / Submitted)
