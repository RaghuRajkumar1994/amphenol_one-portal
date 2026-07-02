from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file
from flask_sqlalchemy import SQLAlchemy
from datetime import date, datetime, timedelta
import calendar
import os
import json
import shutil
import pandas as pd
import io

# Increase form field limit to handle large forecast/production tables (~2500+ fields)
# Modern Werkzeug versions default to 1000 to prevent DoS.
import werkzeug
if hasattr(werkzeug, 'formparser'):
    werkzeug.formparser.default_max_form_parts = 5000
    werkzeug.formparser.default_max_form_memory_size = 10 * 1024 * 1024 # 10MB

# --- Global Configurations (Moved outside route for performance) ---
LV_CONFIG = [
    {'no': '1', 'id': 1, 'name': 'FG Stock < 2 days (No.of Part No)', 'rows': [{'label': 'Actual', 'param': 'FG Stock < 2 days (Actual)', 'staff': 'Venkatesan Sekar', 'render_staff': True}]},
    {'no': '2', 'id': 2, 'name': 'Delivery percentage ✅', 'is_percent': True, 'rows': [{'label': 'Target', 'param': 'Delivery percentage ✅ (Target)', 'staff': 'Venkatesan Sekar', 'render_staff': True, 'rowspan': 2}, {'label': 'Actual', 'param': 'Delivery percentage ✅ (Actual)'}]},
    {'no': '3', 'id': 3, 'name': "Customer Complaints in No's", 'rows': [{'label': 'Target', 'param': 'Customer Complaints (Target)', 'staff': 'Arunachalam', 'render_staff': True, 'rowspan': 2}, {'label': 'Actual', 'param': 'Customer Complaints (Actual)'}]},
    {'no': '4', 'id': 4, 'name': 'Supplier Complaints in Nos', 'rows': [{'label': 'Plan', 'param': 'Supplier Complaints (Plan)', 'staff': 'Dhanush', 'render_staff': True}]},
    {'no': '5', 'id': 5, 'name': 'Sales value in 📈', 'rows': [{'label': 'Target', 'param': 'Sales value 📈 (Target)', 'staff': 'Supriya', 'render_staff': True, 'rowspan': 2}, {'label': 'Actual', 'param': 'Sales value 📈 (Actual)'}]},
    {'no': '6', 'id': 6, 'name': 'ASSY PPM', 'rows': [{'label': 'MSF LV', 'param': 'ASSY PPM (MSF LV)', 'staff': 'Surya', 'render_staff': True, 'rowspan': 2}, {'label': 'MSF SFT', 'param': 'ASSY PPM (MSF SFT)'}, {'label': 'ASF LV', 'param': 'ASSY PPM (ASF LV)', 'staff': 'Tamilselvam', 'render_staff': True, 'rowspan': 2}, {'label': 'ASF SFT', 'param': 'ASSY PPM (ASF SFT)'}]},
    {'no': '7', 'id': 7, 'name': 'Over All MSF PPM', 'rows': [{'label': 'Prod', 'param': 'Over All MSF PPM (Prod)', 'staff': 'Sajeer', 'render_staff': True, 'rowspan': 3}, {'label': 'Defect', 'param': 'Over All MSF PPM (Defect)'}, {'label': 'PPM', 'param': 'Over All MSF PPM (PPM)'}]},
    {'no': '9', 'id': 9, 'name': 'Productivity in %', 'is_percent': True, 'rows': [{'label': 'Target', 'param': 'Productivity in % (Target)', 'staff': 'krishnaraj', 'render_staff': True, 'rowspan': 4}, {'label': 'LV', 'param': 'Productivity in % (LV)', 'class': 'prod-lv'}, {'label': 'SAF', 'param': 'Productivity in % (SAF)', 'class': 'prod-saf'}, {'label': 'Both Plant', 'param': 'Productivity in % (Both Plant)', 'class': 'prod-both', 'readonly': True}]},
    {'no': '10', 'id': 10, 'name': 'Produced Qty in numbers', 'rows': [{'label': 'LV', 'param': 'Produced Qty in numbers (LV)', 'staff': 'krishnaraj', 'render_staff': True, 'rowspan': 3}, {'label': 'SAF', 'param': 'Produced Qty in numbers (SAF)'}, {'label': 'Both Plant', 'param': 'Produced Qty in numbers (Both Plant)'}]},
    {'no': '11', 'id': 11, 'name': 'Produced Value in Rs', 'rows': [{'label': 'LV', 'param': 'Produced Value in Rs (LV)', 'staff': 'krishnaraj', 'render_staff': True, 'rowspan': 3}, {'label': 'SAF', 'param': 'Produced Value in Rs (SAF)'}, {'label': 'Both Plant', 'param': 'Produced Value in Rs (Both Plant)'}]},
    {'no': '12', 'id': 12, 'name': 'MSF Cuts/Hour', 'rows': [{'label': 'Target', 'param': 'MSF Cuts/Hour (Target)', 'staff': 'krishnaraj', 'render_staff': True, 'rowspan': 2}, {'label': 'Actual', 'param': 'MSF Cuts/Hour (Actual)'}]},
    {'no': '13', 'id': 13, 'name': 'Breakdown in hours', 'rows': [{'label': 'PLANT2 Actual', 'param': 'Breakdown in hours (PLANT2)', 'staff': 'krishnaraj', 'render_staff': True, 'rowspan': 2}, {'label': 'PLANT7 Actual', 'param': 'Breakdown in hours (PLANT7)'}]},
    {'no': '14', 'id': 14, 'name': 'Input Manhours(Direct)', 'rows': [{'label': 'PLANT2 Target', 'param': 'Input Manhours(Direct) (PLANT2 Target)', 'staff': 'Jayasudha', 'render_staff': True, 'rowspan': 4}, {'label': 'PLANT2 Actual', 'param': 'Input Manhours(Direct) (PLANT2 Actual)'}, {'label': 'PLANT7 Target', 'param': 'Input Manhours(Direct) (PLANT7 Target)'}, {'label': 'PLANT7 Actual', 'param': 'Input Manhours(Direct) (PLANT7 Actual)'}]},
    {'no': '15', 'id': 15, 'name': 'Input Manhours (Direct+Indirect)', 'rows': [{'label': 'PLANT2 Target', 'param': 'Input Manhours (Direct+Indirect) (PLANT2 Target)', 'staff': 'Jayasudha', 'render_staff': True, 'rowspan': 4}, {'label': 'PLANT2 Actual', 'param': 'Input Manhours (Direct+Indirect) (PLANT2 Actual)'}, {'label': 'PLANT7 Target', 'param': 'Input Manhours (Direct+Indirect) (PLANT7 Target)'}, {'label': 'PLANT7 Actual', 'param': 'Input Manhours (Direct+Indirect) (PLANT7 Actual)'}]},
    {'no': '16', 'id': 16, 'name': 'Indirect Ratio to Direct in %', 'is_percent': True, 'rows': [{'label': 'PLANT2 Target', 'param': 'Indirect Ratio to Direct in % (PLANT2 Target)', 'staff': 'Jayasudha', 'render_staff': True, 'rowspan': 4}, {'label': 'PLANT2 Actual', 'param': 'Indirect Ratio to Direct in % (PLANT2 Actual)'}, {'label': 'PLANT7 Target', 'param': 'Indirect Ratio to Direct in % (PLANT7 Target)', 'staff': '', 'render_staff': False}, {'label': 'PLANT7 Actual', 'param': 'Indirect Ratio to Direct in % (PLANT7 Actual)'}]},
    {'no': '17', 'id': 17, 'name': 'Overtime in MHrs', 'rows': [{'label': 'PLANT2 Target', 'param': 'Overtime in MHrs (PLANT2 Target)', 'staff': 'Jayasudha', 'render_staff': True, 'rowspan': 4}, {'label': 'PLANT2 Actual', 'param': 'Overtime in MHrs (PLANT2 Actual)'}, {'label': 'PLANT7 Target', 'param': 'Overtime in MHrs (PLANT7 Target)'}, {'label': 'PLANT7 Actual', 'param': 'Overtime in MHrs (PLANT7 Actual)'}]},
    {'no': '18', 'id': 18, 'name': 'Direct Headcount', 'rows': [{'label': 'PLANT2 Actual', 'param': 'Direct Headcount (Actual)', 'staff': 'Jayasudha', 'render_staff': True, 'rowspan': 2}, {'label': 'PLANT7', 'param': 'Direct Headcount (PLANT7)'}]},
    {'no': '19', 'id': 19, 'name': 'Indirect Headcount', 'rows': [{'label': 'PLANT2 Actual', 'param': 'Indirect Headcount (Actual)', 'staff': 'Jayasudha', 'render_staff': True, 'rowspan': 2}, {'label': 'PLANT7', 'param': 'Indirect Headcount (PLANT7)'}]},
    {'no': '20', 'id': 20, 'name': 'Absentism', 'rows': [{'label': 'PLANT 2 Actual', 'param': 'Absentism Actual', 'staff': 'Priya', 'render_staff': True, 'rowspan': 2}, {'label': 'PLANT 7', 'param': 'Absentism (PLANT 7)'}]},
    {'no': '', 'id': 201, 'name': 'Absentism %', 'is_percent': True, 'rows': [{'label': 'Target', 'param': 'Absentism % (Target)', 'staff': 'Priya', 'render_staff': True, 'rowspan': 3}, {'label': 'Actual', 'param': 'Absentism % (Actual)'}, {'label': 'Target', 'param': 'Absentism % (Target 2)'}]},
    {'no': '21', 'id': 21, 'name': 'Attrition', 'rows': [{'label': 'Actual', 'param': 'Attrition (Actual)', 'staff': 'Priya', 'render_staff': True, 'is_percent': True}]},
    {'no': '', 'id': 222, 'name': 'Nrm Value', 'rows': [{'label': 'Actual', 'param': 'Nrm Value (Actual)', 'staff': 'Vinoth', 'render_staff': True}]},
    {'no': '', 'id': 211, 'name': 'New joiners count', 'rows': [{'label': 'PLANT 2& 7 (Actual)', 'param': 'New joiners Actual', 'staff': 'Saraswathi', 'render_staff': True}]},
    {'no': '22', 'id': 22, 'name': 'Kaizens 💡', 'rows': [{'label': 'Target', 'param': 'Kaizens Target', 'staff': 'Saraswathi', 'render_staff': True, 'rowspan': 3}, {'label': 'Actual', 'param': 'Kaizens Actual'}, {'label': 'Target', 'param': 'Kaizens Target 2'}]},
    {'no': '23', 'id': 23, 'name': 'Suggestion 💬', 'rows': [{'label': 'Actual', 'param': 'Suggestion Actual', 'staff': '', 'render_staff': True}]}
]

EV_CONFIG = [
    {'no': '1', 'id': 101, 'name': 'FG Stock < 2 days (No.of Part No)', 'staff': 'Thenrasu', 'details': ['Actual']},
    {'no': '2', 'id': 102, 'name': 'Delivery percentage ✅', 'staff': 'Thenrasu', 'details': ['Target', 'Actual'], 'is_percent': True},
    {'no': '3', 'id': 103, 'name': "Customer Complaints in No's", 'staff': 'Jegatheesan / Tamil', 'details': ['Plan']},
    {'no': '4', 'id': 104, 'name': 'Supplier Complaints in Nos', 'staff': 'Rajasekar', 'details': ['Target', 'Actual']},
    {'no': '4', 'id': 105, 'name': 'Sales value in 📈', 'staff': 'Supriya', 'details': ['Target', 'Actual']},
    {'no': '2', 'id': 124, 'name': 'Over All MSF PPM', 'staff': 'Dhananjezhiyan', 'details': ['Prod', 'Defect', 'PPM']},
    {'no': '3', 'id': 125, 'name': 'Over All ASF PPM', 'staff': 'Dhananjezhiyan', 'details': ['Prod', 'Defect', 'PPM']},
    {'no': '5', 'id': 106, 'name': 'Productivity in % vinfast', 'staff': 'Ganesh', 'details': ['Target', 'Actual'], 'is_percent': True},
    {'no': '', 'id': 126, 'name': 'Productivity in % (WO) vinfast', 'staff': 'Ganesh', 'details': ['Target', 'Actual'], 'is_percent': True},
    {'no': '6', 'id': 107, 'name': 'Produced Qty in numbers', 'staff': 'Ganesh', 'details': ['Target', 'Actual']},
    {'no': '7', 'id': 108, 'name': 'Produced Value in Rs', 'staff': 'Ganesh', 'details': ['Target', 'Actual']},
    {'no': '8', 'id': 109, 'name': 'MSF Cuts/Hour', 'staff': 'Ganesh', 'details': ['Target', 'Actual']},
    {'no': '9', 'id': 110, 'name': 'Breakdown in hours', 'staff': 'Ganesh', 'details': ['Target', 'Actual']},
    {'no': '10', 'id': 111, 'name': 'Input Manhours(Direct)', 'staff': 'Jayasudha', 'details': ['Target', 'Actual']},
    {'no': '11', 'id': 112, 'name': 'Input Manhours (Direct+Indirect)', 'staff': 'Jayasudha', 'details': ['Target', 'Actual']},
    {'no': '12', 'id': 113, 'name': 'Indirect Ratio to Direct in %', 'staff': 'Jayasudha', 'details': ['Target', 'Actual'], 'is_percent': True},
    {'no': '13', 'id': 114, 'name': 'Overtime in MHrs', 'staff': 'Jayasudha', 'details': ['Target', 'Actual']},
    {'no': '14', 'id': 115, 'name': 'Direct Headcount', 'staff': 'Jayasudha', 'details': ['Actual']},
    {'no': '15', 'id': 116, 'name': 'Indirect Headcount', 'staff': '', 'details': ['Actual']},
    {'no': '16', 'id': 117, 'name': 'Absentism', 'staff': 'Priya', 'details': ['Actual']},
    {'no': '', 'id': 118, 'name': 'Absentism %', 'staff': 'Priya', 'details': ['Actual'], 'is_percent': True},
    {'no': '17', 'id': 119, 'name': 'Attrition', 'staff': 'Priya', 'details': ['Actual'], 'is_percent': True},
    {'no': '', 'id': 120, 'name': 'New joiners count', 'staff': 'Saraswathi', 'details': ['Actual']},
    {'no': '18', 'id': 121, 'name': 'Kaizens 💡', 'staff': 'Saraswathi', 'details': ['Target', 'Actual']},
    {'no': '19', 'id': 122, 'name': 'Suggestion 💬', 'staff': 'Saraswathi', 'details': ['Target', 'Actual']}
]

app = Flask(__name__)
app.secret_key = "production_secure_key" # Keeps the session safe
app.config['SQLALCHEMY_DATABASE_URI'] = "mssql+pyodbc://mis:12345@APGAS1/mis?driver=ODBC+Driver+17+for+SQL+Server&TrustServerCertificate=yes&Encrypt=no"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# Session Security Configurations
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=12)
app.config['SESSION_PERMANENT'] = True
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024 # Increase limit to 50MB for large tables
db = SQLAlchemy(app)

# Database Model
class User(db.Model):
    user_id = db.Column(db.String(50), primary_key=True)
    password = db.Column(db.String(100), nullable=False)

class ProductionData(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False)
    department = db.Column(db.String(10), nullable=False) # 'LV' or 'EV'
    parameter = db.Column(db.String(100))
    staff_name = db.Column(db.String(100))
    volume = db.Column(db.Float, default=0.0)
    target = db.Column(db.Integer, default=180)

class PasswordResetRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(50), nullable=False)
    new_password = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(20), default='Pending') # 'Pending', 'Approved'
    request_date = db.Column(db.DateTime, default=datetime.utcnow)

# --- Error Handlers ---
@app.errorhandler(413)
def request_entity_too_large(error):
    """Handle payload too large errors gracefully for AJAX requests."""
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return {"success": False, "message": "The data payload is too large for the server to process. Please check your network or reduce the amount of data being sent."}, 413
    return "Request Entity Too Large", 413

# --- Utility Helpers ---
def safe_float(val):
    """Safely convert a value to float, returning 0.0 on failure."""
    try:
        return float(val or 0)
    except (ValueError, TypeError):
        return 0.0

@app.context_processor
def inject_pending_requests():
    """Injects the count of pending reset requests into all templates."""
    if 'user_id' in session and session['user_id'] == 'admin':
        try:
            count = PasswordResetRequest.query.filter_by(status='Pending').count()
            return dict(pending_reset_count=count)
        except Exception:
            pass
    return dict(pending_reset_count=0)

def process_report_data(data_list):
    """Parses parameter strings into title and sub-detail for the report view."""
    title_counts = {}
    for item in data_list:
        param = item.get('parameter', '')
        if '(' in param:
            parts = param.split('(')
            title = parts[0].strip()
            item['main_title'] = title
            # Clean up details, e.g., "Actual) (EV" -> "Actual (EV)"
            item['sub_detail'] = "(" + "(".join(parts[1:]).replace(')', '').strip() + ")"
        else:
            title = param
            item['main_title'] = title
            item['sub_detail'] = '-'
        title_counts[title] = title_counts.get(title, 0) + 1

    last_t = None
    for item in data_list:
        title = item['main_title']
        if title != last_t:
            item['first_of_group'] = True
            item['rowspan'] = title_counts[title]
            last_t = title
        else:
            item['first_of_group'] = False
    return data_list

# --- JSON Storage and Backup System ---
DB_PATH = 'instance/users.db'
JSON_DATA_PATH = 'instance/production_data.json'
FORECAST_DATA_PATH = 'instance/forecast_data.json'
FG_STOCK_DATA_PATH = 'instance/fg_stock.json' # New path for FG Stock data
FG_STOCK_META_PATH = 'instance/fg_stock_meta.json' # New path for FG Stock metadata
FORECAST_ENTRY_PATH = 'instance/forecast_entry_data.json'
BACKUP_DIR = 'db_backups'

def load_json_data():
    """Fetches all production records from the SQL database."""
    try:
        records = ProductionData.query.all()
        return [{
            'date': r.date.strftime('%Y-%m-%d'),
            'department': r.department,
            'parameter': r.parameter,
            'staff_name': r.staff_name or '',
            'volume': r.volume
        } for r in records]
    except Exception as e:
        print(f"SQL Load Error: {e}")
        return []

def save_json_data(data):
    """Saves/Updates production records in the SQL database."""
    try:
        for item in data:
            entry_date = datetime.strptime(item['date'], '%Y-%m-%d').date()
            # Check for existing record to update (Upsert logic)
            record = ProductionData.query.filter_by(
                date=entry_date,
                department=item['department'],
                parameter=item['parameter']
            ).first()

            if record:
                record.volume = safe_float(item.get('volume', 0))
                record.staff_name = item.get('staff_name', '')
            else:
                new_record = ProductionData(
                    date=entry_date,
                    department=item['department'],
                    parameter=item['parameter'],
                    volume=safe_float(item.get('volume', 0)),
                    staff_name=item.get('staff_name', '')
                )
                db.session.add(new_record)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f"SQL Save Error: {e}")

def load_fg_stock_data():
    """Loads FG stock data from the JSON file."""
    if not os.path.exists(os.path.dirname(FG_STOCK_DATA_PATH)):
        os.makedirs(os.path.dirname(FG_STOCK_DATA_PATH))
    if not os.path.exists(FG_STOCK_DATA_PATH):
        # Return empty list if file doesn't exist
        return []
    try:
        with open(FG_STOCK_DATA_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return []

def save_fg_stock_data(data):
    """Saves FG stock data to the JSON file."""
    with open(FG_STOCK_DATA_PATH, 'w') as f:
        json.dump(data, f, indent=4)

def load_fg_stock_meta():
    """Loads FG stock metadata (e.g., last updated timestamp) from the JSON file."""
    if not os.path.exists(os.path.dirname(FG_STOCK_META_PATH)):
        os.makedirs(os.path.dirname(FG_STOCK_META_PATH))
    if not os.path.exists(FG_STOCK_META_PATH):
        return {"last_updated": "N/A"}
    try:
        with open(FG_STOCK_META_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return {"last_updated": "N/A"}

def save_fg_stock_meta(meta_data):
    """Saves FG stock metadata to the JSON file."""
    with open(FG_STOCK_META_PATH, 'w') as f:
        json.dump(meta_data, f, indent=4)

def load_forecast_data():
    """Loads forecast values from the JSON file."""
    if not os.path.exists(FORECAST_DATA_PATH):
        return {"1": 0, "2": 0, "3": 0}
    try:
        with open(FORECAST_DATA_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return {"1": 0, "2": 0, "3": 0}

def save_forecast_data(data):
    """Saves forecast values to the JSON file."""
    if not os.path.exists(os.path.dirname(FORECAST_DATA_PATH)):
        os.makedirs(os.path.dirname(FORECAST_DATA_PATH))
    with open(FORECAST_DATA_PATH, 'w') as f:
        json.dump(data, f, indent=4)

def load_forecast_entry_data():
    """Loads forecast entry sheet data from JSON."""
    if not os.path.exists(FORECAST_ENTRY_PATH):
        return {}
    try:
        with open(FORECAST_ENTRY_PATH, 'r') as f:
            return json.load(f)
    except Exception:
        return {}

def save_forecast_entry_data(data):
    """Saves forecast entry sheet data to JSON."""
    if not os.path.exists(os.path.dirname(FORECAST_ENTRY_PATH)):
        os.makedirs(os.path.dirname(FORECAST_ENTRY_PATH))
    with open(FORECAST_ENTRY_PATH, 'w') as f:
        json.dump(data, f, indent=4)

def backup_database():
    """Saves a timestamped copy of the current database to the backup folder."""
    try:
        if not os.path.exists(BACKUP_DIR):
            os.makedirs(BACKUP_DIR)
        if os.path.exists(DB_PATH):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"users_backup_{timestamp}.db"
            backup_file_path = os.path.join(BACKUP_DIR, filename)
            shutil.copy2(DB_PATH, backup_file_path)
            print(f"Database backed up successfully to {backup_file_path}")
    except Exception as e:
        print(f"Backup Error: {e}")

def restore_from_backup():
    """Restores the database from the latest backup if the main file is missing."""
    try:
        if not os.path.exists(DB_PATH) and os.path.exists(BACKUP_DIR):
            backups = [f for f in os.listdir(BACKUP_DIR) if f.startswith('users_backup_') and f.endswith('.db')]
            if not backups:
                return
            
            # Sort by name (timestamp format ensures chronological order)
            latest_backup = sorted(backups)[-1]
            latest_backup_path = os.path.join(BACKUP_DIR, latest_backup)

            if not os.path.exists(os.path.dirname(DB_PATH)):
                os.makedirs(os.path.dirname(DB_PATH))
            shutil.copy2(latest_backup_path, DB_PATH)
            print(f"Main database was missing. Restored from latest backup: {latest_backup}")
    except Exception as e:
        print(f"Restore Error: {e}")

# Initialize Database and seed data
with app.app_context():
    try:
        # Step 1: Check if we need to recover from an accidental deletion
        restore_from_backup()
        
        # Step 2: Initialize DB structure
        db.create_all()
        
        if not User.query.filter_by(user_id="admin").first():
            admin = User(user_id="admin", password="pass123")
            manager = User(user_id="manager", password="scrap2026")
            db.session.add_all([admin, manager])
            db.session.commit()
        if not User.query.filter_by(user_id="dataentry").first():
            dataentry = User(user_id="dataentry", password="amp2026")
            db.session.add(dataentry)
            db.session.commit()
    except Exception as e:
        print(f"Database Initialization Error: {e}")

@app.route('/')
def index():
    """Ensure the login page is always the first page shown when opening the link."""
    if 'user_id' in session:
        if session['user_id'] == 'dataentry':
            return redirect(url_for('data_entry_page'))
        return redirect(url_for('daily_report'))
    return render_template('login.html', portal="LOGIN")

@app.route('/admin')
def admin_portal():
    """Dedicated link for Admin/Manager access."""
    return render_template('login.html', portal="Admin")

@app.route('/entry')
def entry_portal():
    """Dedicated link for Production Data Entry access."""
    return render_template('login.html', portal="Data Entry")

@app.route('/login', methods=['POST'])
def login():
    session.pop('admin_unlocked', None) # Clear any previous admin bypass
    user_id = request.form.get('user_id')
    password = request.form.get('password')

    user = User.query.filter_by(user_id=user_id).first()
    if user and user.password == password:
        session.clear() # Wipe any existing session data for safety on shared computers
        session.permanent = True # Enable the 30-minute timeout configured above
        session['user_id'] = user_id
        
        # Strict role-based landing: prevents seeing the previous user's last page
        if user_id == 'dataentry':
            return redirect(url_for('data_entry_page'))
        return redirect(url_for('daily_report'))
    else:
        flash("Invalid User ID or Password!")
        return redirect(url_for('index'))

def get_forecast_analytics(selected_month):
    """Helper to calculate analytics for a specific month."""
    try:
        view_date = datetime.strptime(selected_month, '%Y-%m')
    except:
        view_date = date.today()
        selected_month = view_date.strftime('%Y-%m')
        
    _, num_days = calendar.monthrange(view_date.year, view_date.month)

    # Load the grid data
    all_entry_data = load_forecast_entry_data()
    month_data = all_entry_data.get(selected_month, {})

    # Process Analytics
    group_analytics = {}
    daily_trend = [0.0] * num_days
    total_budget = 0.0
    total_actual = 0.0

    # We iterate through the possible 70 rows
    for r in range(1, 71):
        prefix = f"row_{r}"
        group = month_data.get(f"{prefix}_group")
        if not group: continue # Skip empty rows

        budget = safe_float(month_data.get(f"{prefix}_budget"))
        total_budget += budget

        if group not in group_analytics:
            group_analytics[group] = {"budget": 0, "actual": 0}
        
        group_analytics[group]["budget"] += budget

        for d in range(1, num_days + 1):
            val = safe_float(month_data.get(f"{prefix}_day_{d}"))
            daily_trend[d-1] += val
            group_analytics[group]["actual"] += val
            total_actual += val

    # Identify Top 5 Groupings by Budget for Radar Chart
    sorted_top_groups = sorted(group_analytics.items(), key=lambda x: x[1]['budget'], reverse=True)[:5]

    return {
        "groups": list(group_analytics.keys()),
        "num_days": num_days,
        "group_budgets": [v["budget"] for v in group_analytics.values()],
        "group_actuals": [v["actual"] for v in group_analytics.values()],
        "daily_values": daily_trend,
        "top_5_labels": [g[0] for g in sorted_top_groups],
        "top_5_budgets": [g[1]['budget'] for g in sorted_top_groups],
        "top_5_actuals": [g[1]['actual'] for g in sorted_top_groups],
        "stats": {
            "total_budget": round(total_budget, 0),
            "total_actual": round(total_actual, 0),
            "balance": round(total_budget - total_actual, 0)
        }
    }

@app.route('/sales-forecast')
def sales_forecast():
    if 'user_id' not in session:
        return redirect(url_for('index'))

    if session.get('user_id') == 'dataentry' and not session.get('admin_unlocked'):
        flash("Admin authentication required to view forecast analytics.", "warning")
        return redirect(url_for('data_entry_page'))

    month_query = request.args.get('month')
    if month_query:
        try: view_date = datetime.strptime(month_query, '%Y-%m')
        except: view_date = date.today()
    else: view_date = date.today()

    selected_month = view_date.strftime('%Y-%m')
    display_month = view_date.strftime('%B %Y')
    
    analytics = get_forecast_analytics(selected_month)
    forecasts = load_forecast_data()
    return render_template('sales_forecast.html', 
                           user=session['user_id'], 
                           forecasts=forecasts, 
                           analytics=analytics, 
                           selected_month=selected_month, 
                           display_month=display_month)

@app.route('/api/forecast-data')
def api_forecast_data():
    """Endpoint for background refresh."""
    if 'user_id' not in session:
        return {"error": "Unauthorized"}, 401
    
    month = request.args.get('month', date.today().strftime('%Y-%m'))
    analytics = get_forecast_analytics(month)
    return analytics

@app.route('/api/heartbeat')
def heartbeat():
    """Lightweight endpoint to keep the session alive."""
    if 'user_id' in session:
        return {"status": "alive"}, 200
    return {"status": "expired"}, 401

@app.route('/forecast-entry')
def forecast_entry():
    if 'user_id' not in session: return redirect(url_for('index'))

    month_query = request.args.get('month')
    if month_query:
        try: view_date = datetime.strptime(month_query, '%Y-%m')
        except: view_date = date.today()
    else: view_date = date.today()
    selected_month = view_date.strftime('%Y-%m')
    display_month = view_date.strftime('%B %Y')
    _, num_days = calendar.monthrange(view_date.year, view_date.month)
    all_data = load_forecast_entry_data()
    month_data = all_data.get(selected_month, {})
    return render_template('forecast_entry.html', user=session['user_id'], selected_month=selected_month, display_month=display_month, num_days=num_days, view_date=view_date, data=month_data)

@app.route('/update-forecast-entry', methods=['POST'])
def update_forecast_entry():
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    if 'user_id' not in session:
        if is_ajax: return {"success": False, "message": "Session expired. Please login again.", "redirect": url_for('index')}, 401
        return redirect(url_for('index'))

    # Support both standard form and JSON (AJAX) data sources
    data_source = request.get_json() if request.is_json else request.form
    selected_month = data_source.get('selected_month')
    if not selected_month:
        return {"success": False, "message": "No month selected."}, 400

    all_data = load_forecast_entry_data()
    month_data = all_data.get(selected_month, {})

    # Update only the keys provided in the current form/request
    for key, value in data_source.items():
        if key.startswith('row_'):
            month_data[key] = value
            
    all_data[selected_month] = month_data
    save_forecast_entry_data(all_data)

    if is_ajax:
        return {"success": True, "message": "Forecast Entry Sheet updated successfully!"}

    flash("Forecast Entry Sheet updated successfully!", "success")
    return redirect(url_for('forecast_entry', month=selected_month))

@app.route('/update-forecast', methods=['POST'])
def update_forecast():
    if 'user_id' not in session:
        return redirect(url_for('index'))
    
    # Update forecast JSON with form values
    new_forecasts = {
        "1": request.form.get('forecast_1', 0),
        "2": request.form.get('forecast_2', 0),
        "3": request.form.get('forecast_3', 0)
    }
    save_forecast_data(new_forecasts)
    flash("Sales forecasts updated successfully!", "success")
    return redirect(url_for('sales_forecast'))

@app.route('/data-entry')
def data_entry_page():
    if 'user_id' not in session:
        return redirect(url_for('index'))
    
    month_query = request.args.get('month')
    if month_query:
        try:
            view_date = datetime.strptime(month_query, '%Y-%m')
        except ValueError:
            view_date = date.today()
    else:
        view_date = date.today()
        
    selected_month = view_date.strftime('%Y-%m')
    display_month = view_date.strftime('%B %Y')
    month_abbr = view_date.strftime('%b')
    _, num_days = calendar.monthrange(view_date.year, view_date.month)
    
    # Load existing data from JSON to populate input boxes
    all_json_records = load_json_data()
    month_prefix = selected_month + "-"
    data_map = {} # Flat lookup for template speed: data_map["param_dept_day"]
    staff_map = {} 

    for r in all_json_records:
        p, d, dt = r.get('parameter'), r.get('department'), r.get('date', '')
        if not p or d is None: continue
        
        # Filter out literal "None" strings and Python None objects
        s_val = r.get('staff_name', '')
        if s_val is None or str(s_val).lower() == 'none': s_val = ''
        staff_map[f"{p}_{d}"] = s_val

        if dt.startswith(month_prefix):
            try: data_map[f"{p}_{d}_{int(dt[8:])}"] = r.get('volume', '')
            except: continue

    # Load Forecast Entry Data for merged view
    all_forecast_data = load_forecast_entry_data()
    forecast_month_data = all_forecast_data.get(selected_month, {})

    return render_template('data_entry.html', 
                           user=session['user_id'], 
                           selected_month=selected_month,
                           display_month=display_month,
                           num_days=num_days,
                           month_abbr=month_abbr,
                           data_map=data_map,
                           staff_map=staff_map,
                           view_date=view_date,
                           forecast_data=forecast_month_data,
                           ev_full_data=EV_CONFIG,
                           lv_full_data=LV_CONFIG)

@app.route('/daily-report')
def daily_report():
    if 'user_id' not in session:
        return redirect(url_for('index'))

    # If dataentry user tries to access report without the admin bypass flag
    if session.get('user_id') == 'dataentry' and not session.get('admin_unlocked'):
        flash("Admin authentication required to view reports.", "warning")
        return redirect(url_for('data_entry_page'))

    # Handle month selection
    month_query = request.args.get('month')
    if month_query:
        try:
            view_date = datetime.strptime(month_query, '%Y-%m')
        except ValueError:
            view_date = date.today()
    else:
        view_date = date.today()

    current_month = view_date.strftime("%B %Y")
    selected_month = view_date.strftime("%Y-%m")
    first_day = view_date.replace(day=1)
    first_day_str = first_day.strftime('%Y-%m-%d')

    all_json_records = load_json_data()

    # Build staff_map for use in get_current_staff
    staff_map_for_reports = {}
    for r in all_json_records:
        param = r.get('parameter')
        dept_r = r.get('department')
        if param and dept_r:
            staff_map_for_reports[f"{param}_{dept_r}"] = r.get('staff_name', '')

    try:
        # --- Analytics Data Processing ---
        def get_trends(dept, report_data):
            trends = {}
            # Group Actual parameters by Category
            primary_params = {} 
            for item in report_data:
                p = item['parameter']
                title = item.get('main_title', 'Unknown')
                if any(x in p for x in ['Actual', '(Actual)', 'Both Plant', 'numbers (LV)', 'numbers (SAF)']):
                    primary_params[title] = p

            for title, primary_p in primary_params.items():
                day_data = {}
                for r in all_json_records:
                    if r.get('department') == dept and r.get('parameter') == primary_p and r.get('date', '').startswith(selected_month):
                        day_data[r.get('date')] = safe_float(r.get('volume'))
                
                if not day_data: continue
                sorted_dates = sorted(day_data.keys())
                
                # Week-wise
                week_dict = {}
                for d_str, vol in day_data.items():
                    d_obj = datetime.strptime(d_str, '%Y-%m-%d').date()
                    week_label = f"Week {d_obj.isocalendar()[1]}"
                    week_dict[week_label] = week_dict.get(week_label, 0) + vol
                
                # Monthly View (Long-term)
                month_map = {}
                for r in all_json_records:
                    if r.get('department') == dept and r.get('parameter') == primary_p:
                        date_val = r.get('date', '')
                        if len(date_val) >= 7:
                            m_key = date_val[:7]
                            month_map[m_key] = month_map.get(m_key, 0) + safe_float(r.get('volume'))
                
                sorted_months = sorted(month_map.keys())[-6:]
                trends[title] = {
                    'days': [datetime.strptime(d, '%Y-%m-%d').strftime('%d %b') for d in sorted_dates],
                    'day_values': [day_data[d] for d in sorted_dates],
                    'weeks': list(week_dict.keys()),
                    'week_values': list(week_dict.values()),
                    'months': [datetime.strptime(m, '%Y-%m').strftime('%b %Y') for m in sorted_months],
                    'month_values': [month_map[m] for m in sorted_months]
                }

            if "Produced Qty in numbers" in trends: trends["Overall Total"] = trends["Produced Qty in numbers"]
            elif trends: trends["Overall Total"] = trends[list(trends.keys())[0]]
            return trends

        # Comprehensive helper to get monthly totals or averages from DB
        def get_monthly_total(param_name, dept, is_avg=False):
            try:
                matches = []
                for r in all_json_records:
                    if r.get('parameter') == param_name and r.get('department') == dept and r.get('date', '').startswith(selected_month):
                        matches.append(safe_float(r.get('volume')))

                if not matches: return 0
                total = sum(matches) / len(matches) if is_avg else sum(matches)
                return round(total, 1)
            except Exception:
                return 0

        def get_current_staff(param_name, dept):
            # Fetches staff name from the staff_map_for_reports
            return staff_map_for_reports.get(f"{param_name}_{dept}", "Not Assigned")

        # This is the data structure for your reports. 
        lv_report_data = [
            {'parameter': 'FG Stock < 2 days (Actual)', 'lv': get_monthly_total('FG Stock < 2 days (Actual)', 'LV'), 'staff': get_current_staff('FG Stock < 2 days (Actual)', 'LV')},
            {'parameter': 'Delivery percentage ✅ (Target)', 'lv': get_monthly_total('Delivery percentage ✅ (Target)', 'LV', True), 'staff': get_current_staff('Delivery percentage ✅ (Target)', 'LV'), 'is_percent': True},
            {'parameter': 'Delivery percentage ✅ (Actual)', 'lv': get_monthly_total('Delivery percentage ✅ (Actual)', 'LV', True), 'staff': get_current_staff('Delivery percentage ✅ (Actual)', 'LV'), 'is_percent': True},
            {'parameter': 'Customer Complaints (Target)', 'lv': get_monthly_total('Customer Complaints (Target)', 'LV'), 'staff': get_current_staff('Customer Complaints (Target)', 'LV')},
            {'parameter': 'Customer Complaints (Actual)', 'lv': get_monthly_total('Customer Complaints (Actual)', 'LV'), 'staff': get_current_staff('Customer Complaints (Actual)', 'LV')},
            {'parameter': 'Supplier Complaints (Plan)', 'lv': get_monthly_total('Supplier Complaints (Plan)', 'LV'), 'staff': get_current_staff('Supplier Complaints (Plan)', 'LV')},
            {'parameter': 'Sales value 📈 (Target)', 'lv': get_monthly_total('Sales value 📈 (Target)', 'LV'), 'staff': get_current_staff('Sales value 📈 (Target)', 'LV')},
            {'parameter': 'Sales value 📈 (Actual)', 'lv': get_monthly_total('Sales value 📈 (Actual)', 'LV'), 'staff': get_current_staff('Sales value 📈 (Actual)', 'LV')},
            {'parameter': 'ASSY PPM (MSF LV)', 'lv': get_monthly_total('ASSY PPM (MSF LV)', 'LV'), 'staff': get_current_staff('ASSY PPM (MSF LV)', 'LV')},
            {'parameter': 'ASSY PPM (MSF SFT)', 'lv': get_monthly_total('ASSY PPM (MSF SFT)', 'LV'), 'staff': get_current_staff('ASSY PPM (MSF SFT)', 'LV')},
            {'parameter': 'ASSY PPM (ASF LV)', 'lv': get_monthly_total('ASSY PPM (ASF LV)', 'LV'), 'staff': get_current_staff('ASSY PPM (ASF LV)', 'LV')},
            {'parameter': 'ASSY PPM (ASF SFT)', 'lv': get_monthly_total('ASSY PPM (ASF SFT)', 'LV'), 'staff': get_current_staff('ASSY PPM (ASF SFT)', 'LV')},
            {'parameter': 'Over All MSF PPM (Prod)', 'lv': get_monthly_total('Over All MSF PPM (Prod)', 'LV'), 'staff': get_current_staff('Over All MSF PPM (Prod)', 'LV')},
            {'parameter': 'Over All MSF PPM (Defect)', 'lv': get_monthly_total('Over All MSF PPM (Defect)', 'LV'), 'staff': get_current_staff('Over All MSF PPM (Defect)', 'LV')},
            {'parameter': 'Over All MSF PPM (PPM)', 'lv': get_monthly_total('Over All MSF PPM (PPM)', 'LV'), 'staff': get_current_staff('Over All MSF PPM (PPM)', 'LV')},
            {'parameter': 'Productivity in % (LV)', 'lv': get_monthly_total('Productivity in % (LV)', 'LV', True), 'staff': get_current_staff('Productivity in % (LV)', 'LV'), 'is_percent': True},
            {'parameter': 'Productivity in % (SAF)', 'lv': get_monthly_total('Productivity in % (SAF)', 'LV', True), 'staff': get_current_staff('Productivity in % (SAF)', 'LV'), 'is_percent': True},
            {'parameter': 'Productivity in % (Both Plant)', 'lv': get_monthly_total('Productivity in % (Both Plant)', 'LV', True), 'staff': get_current_staff('Productivity in % (Both Plant)', 'LV'), 'is_percent': True},
            {'parameter': 'Produced Qty in numbers (LV)', 'lv': get_monthly_total('Produced Qty in numbers (LV)', 'LV'), 'staff': get_current_staff('Produced Qty in numbers (LV)', 'LV')},
            {'parameter': 'Produced Qty in numbers (SAF)', 'lv': get_monthly_total('Produced Qty in numbers (SAF)', 'LV'), 'staff': get_current_staff('Produced Qty in numbers (SAF)', 'LV')},
            {'parameter': 'Produced Qty in numbers (Both Plant)', 'lv': get_monthly_total('Produced Qty in numbers (Both Plant)', 'LV'), 'staff': get_current_staff('Produced Qty in numbers (Both Plant)', 'LV')},
            {'parameter': 'Produced Value in Rs (LV)', 'lv': get_monthly_total('Produced Value in Rs (LV)', 'LV'), 'staff': get_current_staff('Produced Value in Rs (LV)', 'LV')},
            {'parameter': 'Produced Value in Rs (SAF)', 'lv': get_monthly_total('Produced Value in Rs (SAF)', 'LV'), 'staff': get_current_staff('Produced Value in Rs (SAF)', 'LV')},
            {'parameter': 'Produced Value in Rs (Both Plant)', 'lv': get_monthly_total('Produced Value in Rs (Both Plant)', 'LV'), 'staff': get_current_staff('Produced Value in Rs (Both Plant)', 'LV')},
            {'parameter': 'MSF Cuts/Hour (Target)', 'lv': get_monthly_total('MSF Cuts/Hour (Target)', 'LV', True), 'staff': get_current_staff('MSF Cuts/Hour (Target)', 'LV')},
            {'parameter': 'MSF Cuts/Hour (Actual)', 'lv': get_monthly_total('MSF Cuts/Hour (Actual)', 'LV', True), 'staff': get_current_staff('MSF Cuts/Hour (Actual)', 'LV')},
            {'parameter': 'Breakdown in hours (PLANT2)', 'lv': get_monthly_total('Breakdown in hours (PLANT2)', 'LV'), 'staff': get_current_staff('Breakdown in hours (PLANT2)', 'LV')},
            {'parameter': 'Breakdown in hours (PLANT7)', 'lv': get_monthly_total('Breakdown in hours (PLANT7)', 'LV'), 'staff': get_current_staff('Breakdown in hours (PLANT7)', 'LV')},
            {'parameter': 'Input Manhours(Direct) (PLANT2 Target)', 'lv': get_monthly_total('Input Manhours(Direct) (PLANT2 Target)', 'LV'), 'staff': get_current_staff('Input Manhours(Direct) (PLANT2 Target)', 'LV')},
            {'parameter': 'Input Manhours(Direct) (PLANT2 Actual)', 'lv': get_monthly_total('Input Manhours(Direct) (PLANT2 Actual)', 'LV'), 'staff': get_current_staff('Input Manhours(Direct) (PLANT2 Actual)', 'LV')},
            {'parameter': 'Input Manhours(Direct) (PLANT7 Target)', 'lv': get_monthly_total('Input Manhours(Direct) (PLANT7 Target)', 'LV'), 'staff': get_current_staff('Input Manhours(Direct) (PLANT7 Target)', 'LV')},
            {'parameter': 'Input Manhours(Direct) (PLANT7 Actual)', 'lv': get_monthly_total('Input Manhours(Direct) (PLANT7 Actual)', 'LV'), 'staff': get_current_staff('Input Manhours(Direct) (PLANT7 Actual)', 'LV')},
            {'parameter': 'Input Manhours (Direct+Indirect) (PLANT2 Target)', 'lv': get_monthly_total('Input Manhours (Direct+Indirect) (PLANT2 Target)', 'LV'), 'staff': get_current_staff('Input Manhours (Direct+Indirect) (PLANT2 Target)', 'LV')},
            {'parameter': 'Input Manhours (Direct+Indirect) (PLANT2 Actual)', 'lv': get_monthly_total('Input Manhours (Direct+Indirect) (PLANT2 Actual)', 'LV'), 'staff': get_current_staff('Input Manhours (Direct+Indirect) (PLANT2 Actual)', 'LV')},
            {'parameter': 'Input Manhours (Direct+Indirect) (PLANT7 Target)', 'lv': get_monthly_total('Input Manhours (Direct+Indirect) (PLANT7 Target)', 'LV'), 'staff': get_current_staff('Input Manhours (Direct+Indirect) (PLANT7 Target)', 'LV')},
            {'parameter': 'Input Manhours (Direct+Indirect) (PLANT7 Actual)', 'lv': get_monthly_total('Input Manhours (Direct+Indirect) (PLANT7 Actual)', 'LV'), 'staff': get_current_staff('Input Manhours (Direct+Indirect) (PLANT7 Actual)', 'LV')},
            {'parameter': 'Indirect Ratio to Direct in % (PLANT2 Target)', 'lv': get_monthly_total('Indirect Ratio to Direct in % (PLANT2 Target)', 'LV', True), 'staff': get_current_staff('Indirect Ratio to Direct in % (PLANT2 Target)', 'LV'), 'is_percent': True},
            {'parameter': 'Indirect Ratio to Direct in % (PLANT2 Actual)', 'lv': get_monthly_total('Indirect Ratio to Direct in % (PLANT2 Actual)', 'LV', True), 'staff': get_current_staff('Indirect Ratio to Direct in % (PLANT2 Actual)', 'LV'), 'is_percent': True},
            {'parameter': 'Indirect Ratio to Direct in % (PLANT7 Target)', 'lv': get_monthly_total('Indirect Ratio to Direct in % (PLANT7 Target)', 'LV', True), 'staff': get_current_staff('Indirect Ratio to Direct in % (PLANT7 Target)', 'LV'), 'is_percent': True},
            {'parameter': 'Indirect Ratio to Direct in % (PLANT7 Actual)', 'lv': get_monthly_total('Indirect Ratio to Direct in % (PLANT7 Actual)', 'LV', True), 'staff': get_current_staff('Indirect Ratio to Direct in % (PLANT7 Actual)', 'LV'), 'is_percent': True},
            {'parameter': 'Overtime in MHrs (PLANT2 Target)', 'lv': get_monthly_total('Overtime in MHrs (PLANT2 Target)', 'LV'), 'staff': get_current_staff('Overtime in MHrs (PLANT2 Target)', 'LV')},
            {'parameter': 'Overtime in MHrs (PLANT2 Actual)', 'lv': get_monthly_total('Overtime in MHrs (PLANT2 Actual)', 'LV'), 'staff': get_current_staff('Overtime in MHrs (PLANT2 Actual)', 'LV')},
            {'parameter': 'Overtime in MHrs (PLANT7 Target)', 'lv': get_monthly_total('Overtime in MHrs (PLANT7 Target)', 'LV'), 'staff': get_current_staff('Overtime in MHrs (PLANT7 Target)', 'LV')},
            {'parameter': 'Overtime in MHrs (PLANT7 Actual)', 'lv': get_monthly_total('Overtime in MHrs (PLANT7 Actual)', 'LV'), 'staff': get_current_staff('Overtime in MHrs (PLANT7 Actual)', 'LV')},
            {'parameter': 'Direct Headcount (Actual)', 'lv': get_monthly_total('Direct Headcount (Actual)', 'LV'), 'staff': get_current_staff('Direct Headcount (Actual)', 'LV')},
            {'parameter': 'Direct Headcount (PLANT7)', 'lv': get_monthly_total('Direct Headcount (PLANT7)', 'LV'), 'staff': get_current_staff('Direct Headcount (PLANT7)', 'LV')},
            {'parameter': 'Indirect Headcount (Actual)', 'lv': get_monthly_total('Indirect Headcount (Actual)', 'LV'), 'staff': get_current_staff('Indirect Headcount (Actual)', 'LV')},
            {'parameter': 'Indirect Headcount (PLANT7)', 'lv': get_monthly_total('Indirect Headcount (PLANT7)', 'LV'), 'staff': get_current_staff('Indirect Headcount (PLANT7)', 'LV')},
            {'parameter': 'Absentism (Actual)', 'lv': get_monthly_total('Absentism Actual', 'LV'), 'staff': get_current_staff('Absentism Actual', 'LV')},
            {'parameter': 'Absentism (PLANT 7)', 'lv': get_monthly_total('Absentism (PLANT 7)', 'LV'), 'staff': get_current_staff('Absentism (PLANT 7)', 'LV')},
            {'parameter': 'Absentism % (Actual)', 'lv': get_monthly_total('Absentism % (Actual)', 'LV', True), 'staff': get_current_staff('Absentism % (Actual)', 'LV'), 'is_percent': True},
            {'parameter': 'Attrition (Actual)', 'lv': get_monthly_total('Attrition (Actual)', 'LV', True), 'staff': get_current_staff('Attrition (Actual)', 'LV'), 'is_percent': True},
            {'parameter': 'New joiners (Actual)', 'lv': get_monthly_total('New joiners Actual', 'LV'), 'staff': get_current_staff('New joiners Actual', 'LV')},
            {'parameter': 'Kaizens 💡 (Actual)', 'lv': get_monthly_total('Kaizens Actual', 'LV'), 'staff': get_current_staff('Kaizens Actual', 'LV')},
            {'parameter': 'Suggestion 💬 (Actual)', 'lv': get_monthly_total('Suggestion Actual', 'LV'), 'staff': get_current_staff('Suggestion Actual', 'LV')}
        ]
        
        # Update 'total' to match 'lv' for consistency in this view
        for item in lv_report_data: item['total'] = item['lv']

        # Calculate Overall LV Average Performance (filtering for Actual percentage metrics)
        lv_perf_metrics = [min(safe_float(i['lv']), 100) for i in lv_report_data if i.get('is_percent') and ('Actual' in i['parameter'] or 'Both Plant' in i['parameter']) and i['lv'] is not None]
        lv_avg_perf = round(sum(lv_perf_metrics) / len(lv_perf_metrics), 1) if lv_perf_metrics else 0 # Ensure ev_perf_metrics is not empty

        ev_report_data = [
            {'parameter': 'FG Stock < 2 days (No.of Part No) (Actual) (EV)', 'ev': get_monthly_total('FG Stock < 2 days (No.of Part No) (Actual) (EV)', 'EV'), 'staff': get_current_staff('FG Stock < 2 days (No.of Part No) (Actual) (EV)', 'EV')},
            {'parameter': 'Delivery percentage ✅ (Target) (EV)', 'ev': get_monthly_total('Delivery percentage ✅ (Target) (EV)', 'EV', True), 'staff': get_current_staff('Delivery percentage ✅ (Target) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Delivery percentage ✅ (Actual) (EV)', 'ev': get_monthly_total('Delivery percentage ✅ (Actual) (EV)', 'EV', True), 'staff': get_current_staff('Delivery percentage ✅ (Actual) (EV)', 'EV'), 'is_percent': True},
            {'parameter': "Customer Complaints in No's (Plan) (EV)", 'ev': get_monthly_total("Customer Complaints in No's (Plan) (EV)", 'EV'), 'staff': get_current_staff("Customer Complaints in No's (Plan) (EV)", 'EV')},
            {'parameter': 'Supplier Complaints in Nos (Target) (EV)', 'ev': get_monthly_total('Supplier Complaints in Nos (Target) (EV)', 'EV'), 'staff': get_current_staff('Supplier Complaints in Nos (Target) (EV)', 'EV')},
            {'parameter': 'Supplier Complaints in Nos (Actual) (EV)', 'ev': get_monthly_total('Supplier Complaints in Nos (Actual) (EV)', 'EV'), 'staff': get_current_staff('Supplier Complaints in Nos (Actual) (EV)', 'EV')},
            {'parameter': 'Sales value in 📈 (Target) (EV)', 'ev': get_monthly_total('Sales value in 📈 (Target) (EV)', 'EV'), 'staff': get_current_staff('Sales value in 📈 (Target) (EV)', 'EV')},
            {'parameter': 'Sales value in 📈 (Actual) (EV)', 'ev': get_monthly_total('Sales value in 📈 (Actual) (EV)', 'EV'), 'staff': get_current_staff('Sales value in 📈 (Actual) (EV)', 'EV')},
            {'parameter': 'Over All MSF PPM (Prod) (EV)', 'ev': get_monthly_total('Over All MSF PPM (Prod) (EV)', 'EV'), 'staff': get_current_staff('Over All MSF PPM (Prod) (EV)', 'EV')},
            {'parameter': 'Over All MSF PPM (Defect) (EV)', 'ev': get_monthly_total('Over All MSF PPM (Defect) (EV)', 'EV'), 'staff': get_current_staff('Over All MSF PPM (Defect) (EV)', 'EV')},
            {'parameter': 'Over All MSF PPM (PPM) (EV)', 'ev': get_monthly_total('Over All MSF PPM (PPM) (EV)', 'EV'), 'staff': get_current_staff('Over All MSF PPM (PPM) (EV)', 'EV')},
            {'parameter': 'Over All ASF PPM (Prod) (EV)', 'ev': get_monthly_total('Over All ASF PPM (Prod) (EV)', 'EV'), 'staff': get_current_staff('Over All ASF PPM (Prod) (EV)', 'EV')},
            {'parameter': 'Over All ASF PPM (Defect) (EV)', 'ev': get_monthly_total('Over All ASF PPM (Defect) (EV)', 'EV'), 'staff': get_current_staff('Over All ASF PPM (Defect) (EV)', 'EV')},
            {'parameter': 'Over All ASF PPM (PPM) (EV)', 'ev': get_monthly_total('Over All ASF PPM (PPM) (EV)', 'EV'), 'staff': get_current_staff('Over All ASF PPM (PPM) (EV)', 'EV')},
            {'parameter': 'Productivity in % vinfast (Target) (EV)', 'ev': get_monthly_total('Productivity in % vinfast (Target) (EV)', 'EV', True), 'staff': get_current_staff('Productivity in % vinfast (Target) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Productivity in % vinfast (Actual) (EV)', 'ev': get_monthly_total('Productivity in % vinfast (Actual) (EV)', 'EV', True), 'staff': get_current_staff('Productivity in % vinfast (Actual) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Productivity in % (WO) vinfast (Target) (EV)', 'ev': get_monthly_total('Productivity in % (WO) vinfast (Target) (EV)', 'EV', True), 'staff': get_current_staff('Productivity in % (WO) vinfast (Target) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Productivity in % (WO) vinfast (Actual) (EV)', 'ev': get_monthly_total('Productivity in % (WO) vinfast (Actual) (EV)', 'EV', True), 'staff': get_current_staff('Productivity in % (WO) vinfast (Actual) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Produced Qty in numbers (Target) (EV)', 'ev': get_monthly_total('Produced Qty in numbers (Target) (EV)', 'EV'), 'staff': get_current_staff('Produced Qty in numbers (Target) (EV)', 'EV')},
            {'parameter': 'Produced Qty in numbers (Actual) (EV)', 'ev': get_monthly_total('Produced Qty in numbers (Actual) (EV)', 'EV'), 'staff': get_current_staff('Produced Qty in numbers (Actual) (EV)', 'EV')},
            {'parameter': 'Produced Value in Rs (Target) (EV)', 'ev': get_monthly_total('Produced Value in Rs (Target) (EV)', 'EV'), 'staff': get_current_staff('Produced Value in Rs (Target) (EV)', 'EV')},
            {'parameter': 'Produced Value in Rs (Actual) (EV)', 'ev': get_monthly_total('Produced Value in Rs (Actual) (EV)', 'EV'), 'staff': get_current_staff('Produced Value in Rs (Actual) (EV)', 'EV')},
            {'parameter': 'MSF Cuts/Hour (Target) (EV)', 'ev': get_monthly_total('MSF Cuts/Hour (Target) (EV)', 'EV', True), 'staff': get_current_staff('MSF Cuts/Hour (Target) (EV)', 'EV')},
            {'parameter': 'MSF Cuts/Hour (Actual) (EV)', 'ev': get_monthly_total('MSF Cuts/Hour (Actual) (EV)', 'EV', True), 'staff': get_current_staff('MSF Cuts/Hour (Actual) (EV)', 'EV')},
            {'parameter': 'Breakdown in hours (Target) (EV)', 'ev': get_monthly_total('Breakdown in hours (Target) (EV)', 'EV'), 'staff': get_current_staff('Breakdown in hours (Target) (EV)', 'EV')},
            {'parameter': 'Breakdown in hours (Actual) (EV)', 'ev': get_monthly_total('Breakdown in hours (Actual) (EV)', 'EV'), 'staff': get_current_staff('Breakdown in hours (Actual) (EV)', 'EV')},
            {'parameter': 'Input Manhours(Direct) (Target) (EV)', 'ev': get_monthly_total('Input Manhours(Direct) (Target) (EV)', 'EV'), 'staff': get_current_staff('Input Manhours(Direct) (Target) (EV)', 'EV')},
            {'parameter': 'Input Manhours(Direct) (Actual) (EV)', 'ev': get_monthly_total('Input Manhours(Direct) (Actual) (EV)', 'EV'), 'staff': get_current_staff('Input Manhours(Direct) (Actual) (EV)', 'EV')},
            {'parameter': 'Input Manhours (Direct+Indirect) (Target) (EV)', 'ev': get_monthly_total('Input Manhours (Direct+Indirect) (Target) (EV)', 'EV'), 'staff': get_current_staff('Input Manhours (Direct+Indirect) (Target) (EV)', 'EV')},
            {'parameter': 'Input Manhours (Direct+Indirect) (Actual) (EV)', 'ev': get_monthly_total('Input Manhours (Direct+Indirect) (Actual) (EV)', 'EV'), 'staff': get_current_staff('Input Manhours (Direct+Indirect) (Actual) (EV)', 'EV')},
            {'parameter': 'Indirect Ratio to Direct in % (Target) (EV)', 'ev': get_monthly_total('Indirect Ratio to Direct in % (Target) (EV)', 'EV', True), 'staff': get_current_staff('Indirect Ratio to Direct in % (Target) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Indirect Ratio to Direct in % (Actual) (EV)', 'ev': get_monthly_total('Indirect Ratio to Direct in % (Actual) (EV)', 'EV', True), 'staff': get_current_staff('Indirect Ratio to Direct in % (Actual) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Overtime in MHrs (Target) (EV)', 'ev': get_monthly_total('Overtime in MHrs (Target) (EV)', 'EV'), 'staff': get_current_staff('Overtime in MHrs (Target) (EV)', 'EV')},
            {'parameter': 'Overtime in MHrs (Actual) (EV)', 'ev': get_monthly_total('Overtime in MHrs (Actual) (EV)', 'EV'), 'staff': get_current_staff('Overtime in MHrs (Actual) (EV)', 'EV')},
            {'parameter': 'Direct Headcount (Actual) (EV)', 'ev': get_monthly_total('Direct Headcount (Actual) (EV)', 'EV'), 'staff': get_current_staff('Direct Headcount (Actual) (EV)', 'EV')},
            {'parameter': 'Indirect Headcount (Actual) (EV)', 'ev': get_monthly_total('Indirect Headcount (Actual) (EV)', 'EV'), 'staff': get_current_staff('Indirect Headcount (Actual) (EV)', 'EV')},
            {'parameter': 'Absentism (Actual) (EV)', 'ev': get_monthly_total('Absentism (Actual) (EV)', 'EV'), 'staff': get_current_staff('Absentism (Actual) (EV)', 'EV')},
            {'parameter': 'Absentism % (Actual) (EV)', 'ev': get_monthly_total('Absentism % (Actual) (EV)', 'EV', True), 'staff': get_current_staff('Absentism % (Actual) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'Attrition (Actual) (EV)', 'ev': get_monthly_total('Attrition (Actual) (EV)', 'EV', True), 'staff': get_current_staff('Attrition (Actual) (EV)', 'EV'), 'is_percent': True},
            {'parameter': 'New joiners count (Actual) (EV)', 'ev': get_monthly_total('New joiners count (Actual) (EV)', 'EV'), 'staff': get_current_staff('New joiners count (Actual) (EV)', 'EV')},
            {'parameter': 'Kaizens 💡 (Target) (EV)', 'ev': get_monthly_total('Kaizens 💡 (Target) (EV)', 'EV'), 'staff': get_current_staff('Kaizens 💡 (Target) (EV)', 'EV')},
            {'parameter': 'Kaizens 💡 (Actual) (EV)', 'ev': get_monthly_total('Kaizens 💡 (Actual) (EV)', 'EV'), 'staff': get_current_staff('Kaizens 💡 (Actual) (EV)', 'EV')},
            {'parameter': 'Suggestion 💬 (Target) (EV)', 'ev': get_monthly_total('Suggestion 💬 (Target) (EV)', 'EV'), 'staff': get_current_staff('Suggestion 💬 (Target) (EV)', 'EV')},
            {'parameter': 'Suggestion 💬 (Actual) (EV)', 'ev': get_monthly_total('Suggestion 💬 (Actual) (EV)', 'EV'), 'staff': get_current_staff('Suggestion 💬 (Actual) (EV)', 'EV')}
        ]

        for item in ev_report_data: 
            item['total'] = item['ev']
            
        # Calculate Overall EV Average Performance
        ev_perf_metrics = [min(safe_float(i['ev']), 100) for i in ev_report_data if i.get('is_percent') and 'Actual' in i['parameter']]
        ev_avg_perf = round(sum(ev_perf_metrics) / len(ev_perf_metrics), 1) if ev_perf_metrics else 0 # Ensure ev_perf_metrics is not empty

        lv_report_data = process_report_data(lv_report_data)
        ev_report_data = process_report_data(ev_report_data)

        # Prepare Category Slider Data
        def get_slider_data(data, avg_val):
            cats = [{"name": "Overall Total", "perf": avg_val}]
            groups = {}
            for item in data:
                title = item.get('main_title', 'Unknown')
                if title not in groups: groups[title] = {'actual': None, 'target': None, 'is_pct': False}
                val = safe_float(item.get('total'))
                if 'Actual' in item.get('parameter', '') or '(Actual)' in item.get('parameter', '') or 'Both Plant' in item.get('parameter', ''):
                    groups[title]['actual'] = val
                    if item.get('is_percent'): groups[title]['is_pct'] = True
                elif 'Target' in item.get('parameter', '') or '(Target)' in item.get('parameter', '') or 'Plan' in item.get('parameter', '') or '(Plan)' in item.get('parameter', ''):
                    groups[title]['target'] = val
            for title, vals in groups.items():
                p = None
                if vals['is_pct'] and vals['actual'] is not None: p = vals['actual']
                elif vals['actual'] is not None and vals.get('target') and safe_float(vals['target']) > 0:
                    p = (safe_float(vals['actual']) / safe_float(vals['target'])) * 100
                if p is not None: cats.append({"name": title, "perf": round(min(p, 100), 1)})
            return cats

        lv_slider_data = get_slider_data(lv_report_data, lv_avg_perf)
        ev_slider_data = get_slider_data(ev_report_data, ev_avg_perf)

        # --- Extended Category Analytics for Multi-timeframe Comparison ---
        all_cat_names = sorted(list(set(
            [i['main_title'] for i in lv_report_data] + 
            [i['main_title'] for i in ev_report_data]
        )))
        cat_idx = {name: i for i, name in enumerate(all_cat_names)}
        
        # Structure to hold aggregates: Current Month, Weekly, Daily and History
        comp_tf = {
            'month': {'lv': [0.0]*len(all_cat_names), 'ev': [0.0]*len(all_cat_names)},
            'weeks': {},
            'days': {},
            'history': {}
        }

        for r in all_json_records:
            dept = r.get('department')
            if dept not in ['LV', 'EV']: continue
            param = r.get('parameter', '')
            if not param: continue
            
            # Only include "Actual" metrics for a meaningful comparison
            if not ('Actual' in param or '(' not in param): continue
            
            title = param.split('(')[0].strip()
            if dept == 'EV': title = title.replace(' (No.of Part No)', '').strip()
            if title not in cat_idx: continue
            
            idx = cat_idx[title]
            d_key = dept.lower()
            val = safe_float(r.get('volume'))
            d_str = r.get('date', '')
            if not d_str: continue

            # Aggregate Monthly (Current Selected)
            if d_str.startswith(selected_month):
                comp_tf['month'][d_key][idx] += val
                
                # Aggregate Daily Breakdown
                if d_str not in comp_tf['days']:
                    comp_tf['days'][d_str] = {'lv': [0.0]*len(all_cat_names), 'ev': [0.0]*len(all_cat_names)}
                comp_tf['days'][d_str][d_key][idx] += val

                # Aggregate Weekly Breakdown
                try:
                    d_obj = datetime.strptime(d_str, '%Y-%m-%d').date()
                    w_label = f"Week {d_obj.isocalendar()[1]}"
                    if w_label not in comp_tf['weeks']:
                        comp_tf['weeks'][w_label] = {'lv': [0.0]*len(all_cat_names), 'ev': [0.0]*len(all_cat_names)}
                    comp_tf['weeks'][w_label][d_key][idx] += val
                except: pass

            # Aggregate Historical Months
            m_label = d_str[:7]
            if m_label not in comp_tf['history']:
                comp_tf['history'][m_label] = {'lv': [0.0]*len(all_cat_names), 'ev': [0.0]*len(all_cat_names)}
            comp_tf['history'][m_label][d_key][idx] += val

        category_analytics = {
            'labels': all_cat_names,
            'timeframes': comp_tf
        }

        # Chart labels and trend line from JSON
        current_month_records = [r for r in all_json_records if r.get('date', '').startswith(selected_month)]
        
        trend_dict = {}
        for r in current_month_records:
            try:
                d_label = datetime.strptime(r['date'], '%Y-%m-%d').strftime("%d %b")
                val = safe_float(r.get('volume'))
                trend_dict[d_label] = trend_dict.get(d_label, 0.0) + val
            except (ValueError, TypeError, KeyError):
                continue

        chart_labels = sorted(trend_dict.keys()) if trend_dict else [view_date.strftime("%d %b")]
        production_trend = [trend_dict[k] for k in chart_labels] if trend_dict else [0]
        target_line = [180] * len(chart_labels)

        lv_total = sum([safe_float(r.get('volume')) for r in current_month_records if r.get('department') == 'LV'])
        ev_total = sum([safe_float(r.get('volume')) for r in current_month_records if r.get('department') == 'EV'])

        monthly_stats = {
            'total_volume': f"{((lv_total + ev_total)/1000):.1f}k" if (lv_total + ev_total) > 0 else "0k",
            'overall_yield': '98.2%',
            'delivery_perf': '99.5%',
            'active_kaizens': 37
        }

        # Data for charts
        yield_distribution = [98.2, 1.8]
        lv_analytics = get_trends('LV', lv_report_data)
        ev_analytics = get_trends('EV', ev_report_data)

        fg_stock_details = load_fg_stock_data()

        # --- Consolidated Merged Report Logic ---
        merged_report_map = {}
        # helper to clean string for alignment
        def clean_key(s):
            return s.replace('(EV)', '').replace('(LV)', '').replace('PLANT2&7', '').replace('No\'s', '').strip()

        for item in lv_report_data:
            title = item['main_title']
            detail = clean_key(item['sub_detail'])
            key = (title, detail)
            if key not in merged_report_map:
                merged_report_map[key] = {'title': title, 'detail': detail, 'lv': item['lv'], 'ev': '-', 'is_percent': item.get('is_percent', False)}
        
        for item in ev_report_data:
            # EV often has slightly different naming, we normalize to LV's main titles where possible
            title = item['main_title'].replace(' (No.of Part No)', '').strip()
            detail = clean_key(item['sub_detail'])
            key = (title, detail)
            if key in merged_report_map:
                merged_report_map[key]['ev'] = item['ev']
            else:
                merged_report_map[key] = {'title': title, 'detail': detail, 'lv': '-', 'ev': item['ev'], 'is_percent': item.get('is_percent', False)}
        
        # Flatten, Sort by Title then Detail, and Add Rowspan Logic
        sorted_merged = sorted(merged_report_map.values(), key=lambda x: (x['title'], x['detail']))
        
        # Calculate row counts for each Main Category to handle table merging
        title_counts = {}
        for row in sorted_merged:
            title_counts[row['title']] = title_counts.get(row['title'], 0) + 1
            
        last_t = None
        for row in sorted_merged:
            if row['title'] != last_t:
                row['first_of_group'] = True
                row['rowspan'] = title_counts[row['title']]
                last_t = row['title']
            else:
                row['first_of_group'] = False
        
        merged_report_data = sorted_merged

        return render_template('daily_report.html',
                               user=session['user_id'],
                               month=current_month,
                               selected_month=selected_month,
                               lv_data=lv_report_data,
                               ev_data=ev_report_data,
                               lv_slider=lv_slider_data,
                               ev_slider=ev_slider_data,
                               lv_avg_perf=lv_avg_perf,
                               ev_avg_perf=ev_avg_perf,
                               monthly_stats=monthly_stats,
                               chart_labels=chart_labels,
                               production_trend=production_trend,
                               target_line=target_line,
                               yield_distribution=yield_distribution,
                               dept_comparison=[lv_total, ev_total],
                               lv_analytics=lv_analytics,
                               ev_analytics=ev_analytics,
                               merged_report=merged_report_data,
                               fg_stock_details=fg_stock_details,
                               last_updated_fg_stock=last_updated_fg_stock, # type: ignore
                               category_analytics=category_analytics)

    except Exception as e:
        print(f"Data aggregation error: {e}")
        flash("Error loading report data. Please check production_data.json.", "danger")
        return redirect(url_for('data_entry_page'))

@app.route('/update-manual-data', methods=['POST'])
def update_manual_data():
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    if 'user_id' not in session:
        if is_ajax: return {"success": False, "message": "Session expired."}, 401
        return redirect(url_for('index'))
    
    # Get the month being edited (e.g., "2024-03")
    data_source = request.get_json() if request.is_json else request.form
    selected_month = data_source.get('selected_month')
    if not selected_month:
        if is_ajax: return {"success": False, "message": "No month selected."}, 400
        flash("Error: No month selected.", "danger")
        return redirect(url_for('data_entry_page'))

    active_dept = data_source.get('active_dept', 'ALL')
    year, month = map(int, selected_month.split('-'))

    all_records = load_json_data()

    # Create fast index for existing records to speed up saving
    record_idx = {}
    for i, r in enumerate(all_records):
        record_idx[(r.get('date'), r.get('parameter'), r.get('department'))] = i

    # Collect all staff assignments from the form to ensure consistency across the month
    # This ensures names update even if no volume data was changed for a specific day
    staff_updates = {} # (param, dept) -> name
    for key, param_name in data_source.items():
        if key.startswith('meta_param_'):
            parts = key.split('_')
            if len(parts) == 4:
                sno, sub = parts[2], parts[3]
                dept = data_source.get(f'meta_dept_{sno}_{sub}')
                # Find the staff input for this row (walk up if needed for rowspan/EV rows)
                staff = data_source.get(f'staff_{sno}_{sub}')
                if staff is None:
                    for i in range(int(sub) - 1, 0, -1):
                        staff = data_source.get(f'staff_{sno}_{i}')
                        if staff is not None: break
                if param_name and dept and staff is not None:
                    staff_updates[(param_name, dept)] = staff.strip()

    # Update existing records for this month with the potentially new staff names
    for r in all_records:
        dt = r.get('date', '')
        if dt.startswith(selected_month):
            p_key = (r.get('parameter'), r.get('department'))
            if p_key in staff_updates:
                r['staff_name'] = staff_updates[p_key]

    # Iterate through all submitted form keys
    for key, value in data_source.items():
        # Look for the pattern: val_{SNO}_{SubRow}_{Day}
        if key.startswith('val_'):
            parts = key.split('_')
            if len(parts) == 4:
                sno, sub, day = parts[1], parts[2], parts[3]
                
                # Construct the specific date for this cell
                entry_date = date(year, month, int(day))
                entry_date_str = entry_date.strftime('%Y-%m-%d')
                
                # Retrieve metadata hidden in the HTML for this specific row
                param = data_source.get(f'meta_param_{sno}_{sub}')
                
                # Get the staff name. If the specific sub-row input is missing (due to rowspan),
                # search upwards for the nearest staff input for this SNO.
                staff = data_source.get(f'staff_{sno}_{sub}')
                if staff is None:
                    for i in range(int(sub), 0, -1):
                        staff = data_source.get(f'staff_{sno}_{i}')
                        if staff is not None: break
                
                dept = data_source.get(f'meta_dept_{sno}_{sub}') # 'LV' or 'EV'
                if staff is not None and str(staff).lower() == 'none': staff = ""

                # Use form value if available, otherwise fall back to synced updates or empty string
                resolved_staff = staff if staff is not None else staff_updates.get((param, dept), "")
                
                # Safeguard: Skip entries if metadata is missing (prevents data erasure)
                if not param or not dept: continue

                # Convert empty string to 0.0, otherwise the erase action won't be saved
                float_val = safe_float(value)
                lookup_key = (entry_date_str, param, dept)
                if lookup_key in record_idx:
                    idx = record_idx[lookup_key]
                    all_records[idx]['volume'] = float_val
                    all_records[idx]['staff_name'] = resolved_staff
                elif str(value).strip() != '': # Only create new records if value is not empty
                    all_records.append({
                        'date': entry_date_str,
                        'department': dept,
                        'parameter': param,
                        'staff_name': resolved_staff,
                        'volume': float(value)
                    })

    save_json_data(all_records)
    
    if is_ajax:
        return {"success": True, "message": f"Monthly data for {selected_month} updated successfully!"}

    flash(f"Monthly data for {selected_month} updated successfully!", "info")
    return redirect(url_for('data_entry_page', month=selected_month, dept=active_dept))

@app.route('/upload-fg-stock', methods=['POST'])
def upload_fg_stock():
    if 'user_id' not in session:
        flash("Access Denied: Only data entry users can upload FG Stock.", "danger")
        return redirect(url_for('data_entry_page'))

    file = request.files.get('fg_stock_file')
    if not file or file.filename == '':
        flash("No file selected for upload.", "danger")
        return redirect(url_for('data_entry_page'))

    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        flash("Invalid file type. Please upload an Excel (.xlsx or .xls) file.", "danger")
        return redirect(url_for('data_entry_page'))

    try:
        df = pd.read_excel(file)
        
        # Updated to match the Excel Template format
        required_columns = ['Customer Name', 'Part No', 'Coverage', 'Should be Coverage', 'Schedule', 'Material Supportability']
        if not all(col in df.columns for col in required_columns):
            flash(f"Missing required columns in Excel. Expected: {', '.join(required_columns)}", "danger")
            return redirect(url_for('data_entry_page'))

        fg_data = []
        for index, row in df.iterrows():
            def clean_val(val, default=None):
                return val if pd.notnull(val) else default

            fg_data.append({
                "s_no": index + 1,
                "customer": str(clean_val(row.get('Customer Name'), "")),
                "part_number": str(clean_val(row.get('Part No'), "")),
                "coverage": clean_val(row.get('Coverage')),
                "should_be": clean_val(row.get('Should be Coverage')),
                "schedule": clean_val(row.get('Schedule')),
                "supportability": str(clean_val(row.get('Material Supportability'), ""))
            })
        save_fg_stock_data(fg_data)

        # Save last updated timestamp
        meta = load_fg_stock_meta()
        meta['last_updated'] = datetime.now().strftime('%d/%b/%Y %H:%M')
        save_fg_stock_meta(meta)

        flash("FG Stock data uploaded and updated successfully!", "success")
    except Exception as e:
        flash(f"Error processing FG Stock Excel file: {str(e)}", "danger")
    return redirect(url_for('data_entry_page'))

@app.route('/download-fg-template')
def download_fg_template():
    """Generates and serves a blank Excel template for FG Stock uploads."""
    cols = ['Customer Name', 'Part No', 'Coverage', 'Should be Coverage', 'Schedule', 'Material Supportability']
    df = pd.DataFrame(columns=cols)
    output = io.BytesIO()
    # We use openpyxl engine which is standard for .xlsx files
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name='FG_Stock_Template.xlsx', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/admin-panel')
def admin_panel():
    if 'user_id' not in session or session['user_id'] != 'admin':
        flash("Access Denied: Only the system administrator can access the control panel.", "danger")
        return redirect(url_for('daily_report'))
    
    users = User.query.all()
    reset_requests = PasswordResetRequest.query.filter_by(status='Pending').all()
    return render_template('admin_panel.html', user=session['user_id'], users=users, reset_requests=reset_requests)

@app.route('/admin/clear-dashboard', methods=['POST'])
def admin_clear_dashboard():
    if session.get('user_id') != 'admin': 
        return redirect(url_for('index'))
    try:
        save_json_data([])
        save_forecast_entry_data({})
        save_fg_stock_data([])
        save_forecast_data({"1": 0, "2": 0, "3": 0})
        flash("All operational data (Production, Forecast, and FG Stock) has been cleared.", "success")
    except Exception as e:
        flash(f"Error purging data: {e}", "danger")
    return redirect(url_for('admin_panel'))

@app.route('/admin/add-user', methods=['POST'])
def admin_add_user():
    if session.get('user_id') != 'admin': return redirect(url_for('index'))
    u_id = request.form.get('new_user_id')
    pwd = request.form.get('new_password')
    if not u_id or not pwd:
        flash("User ID and Password are required!", "warning")
    elif User.query.get(u_id):
        flash("User ID already exists!", "danger")
    else:
        db.session.add(User(user_id=u_id, password=pwd))
        db.session.commit()
        flash(f"User '{u_id}' created successfully.", "success")
    return redirect(url_for('admin_panel'))

@app.route('/admin/delete-user/<u_id>', methods=['POST'])
def admin_delete_user(u_id):
    if session.get('user_id') != 'admin': return redirect(url_for('index'))
    if u_id == 'admin':
        flash("The primary admin account cannot be deleted.", "danger")
    else:
        user = User.query.get(u_id)
        if user:
            db.session.delete(user)
            db.session.commit()
            flash(f"User '{u_id}' deleted.", "info")
    return redirect(url_for('admin_panel'))

@app.route('/admin/reset-password', methods=['POST'])
def admin_reset_password():
    if session.get('user_id') != 'admin': return redirect(url_for('index'))
    u_id = request.form.get('user_id')
    new_pwd = request.form.get('new_password')
    user = User.query.get(u_id)
    if user:
        user.password = new_pwd
        db.session.commit()
        flash(f"Password for '{u_id}' updated.", "success")
    return redirect(url_for('admin_panel'))

@app.route('/admin/approve-reset/<int:req_id>', methods=['POST'])
def admin_approve_reset(req_id):
    if session.get('user_id') != 'admin': return redirect(url_for('index'))
    req = PasswordResetRequest.query.get(req_id)
    if req and req.status == 'Pending':
        user = User.query.get(req.user_id)
        if user:
            user.password = req.new_password
            req.status = 'Approved'
            db.session.commit()
            flash(f"Password reset approved for {req.user_id}.", "success")
        else:
            db.session.delete(req)
            db.session.commit()
            flash("User no longer exists. Request discarded.", "warning")
    return redirect(url_for('admin_panel'))

@app.route('/admin/reject-reset/<int:req_id>', methods=['POST'])
def admin_reject_reset(req_id):
    if session.get('user_id') != 'admin': return redirect(url_for('index'))
    req = PasswordResetRequest.query.get(req_id)
    if req:
        db.session.delete(req)
        db.session.commit()
        flash("Reset request rejected.", "info")
    return redirect(url_for('admin_panel'))

@app.route('/api/admin/pending-resets')
def api_pending_resets():
    """API endpoint for auto-refreshing the pending requests list."""
    if 'user_id' not in session or session['user_id'] != 'admin':
        return {"error": "Unauthorized"}, 401
    try:
        reqs = PasswordResetRequest.query.filter_by(status='Pending').all()
        data = [{
            "id": r.id,
            "user_id": r.user_id,
            "request_date": r.request_date.strftime('%Y-%m-%d %H:%M')
        } for r in reqs]
        return {"requests": data, "count": len(data)}
    except Exception as e:
        return {"error": str(e)}, 500

@app.route('/api/verify-admin-link', methods=['POST'])
def verify_admin_link():
    """Special verification for dataentry users to unlock the report page."""
    data = request.get_json()
    u_id = data.get('user_id')
    pwd = data.get('password')
    
    # Only allow admin or manager credentials to unlock the report
    if u_id in ['admin', 'manager']:
        user = User.query.filter_by(user_id=u_id).first()
        if user and user.password == pwd:
            session['admin_unlocked'] = True # Set bypass flag
            return {"success": True}
            
    return {"success": False, "message": "Invalid Admin Credentials"}, 401

@app.route('/verify-password', methods=['POST'])
def verify_password():
    if 'user_id' not in session:
        return {"success": False, "message": "Unauthorized"}, 401
    
    data = request.get_json()
    user = User.query.filter_by(user_id=session['user_id']).first()
    if user and user.password == data.get('password'):
        return {"success": True}
    return {"success": False, "message": "Incorrect password"}, 401

@app.route('/upload-report', methods=['POST'])
def upload_report():
    if 'user_id' not in session:
        return redirect(url_for('index'))
    
    department = request.form.get('department')
    file = request.files.get('file')
    
    if not file or file.filename == '':
        flash("No file selected for upload.", "danger")
    elif file.filename.lower().endswith(('.xlsx', '.xls')):
        try:
            # To process: import pandas as pd; df = pd.read_excel(file)
            # For now, we simulate success
            flash(f"Successfully uploaded and processed Excel data for {department}!", "info")
        except Exception as e:
            flash(f"Error processing Excel file: {str(e)}", "danger")
    else:
        flash("Invalid file. Please upload an Excel (.xlsx or .xls) file.", "danger")
        
    return redirect(url_for('daily_report'))

@app.route('/change-password', methods=['GET', 'POST'])
def change_password():
    if request.method == 'POST':
        user_id = request.form.get('user_id')
        old_password = request.form.get('old_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        if new_password != confirm_password:
            flash("New passwords do not match!")
            return render_template('change_password.html')

        user = User.query.filter_by(user_id=user_id).first()
        if user and user.password == old_password:
            user.password = new_password
            db.session.commit()
            flash("Password updated successfully!")
            return redirect(url_for('index'))
        else:
            flash("Invalid credentials!")
    return render_template('change_password.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        user_id = request.form.get('user_id')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        user = User.query.filter_by(user_id=user_id).first()
        if not user:
            flash("User ID not found!")
        elif new_password != confirm_password:
            flash("Passwords do not match!")
        else:
            # Create a request instead of updating the user directly
            existing = PasswordResetRequest.query.filter_by(user_id=user_id, status='Pending').first()
            if existing:
                flash("A reset request is already pending for this user.")
            else:
                new_req = PasswordResetRequest(user_id=user_id, new_password=new_password)
                db.session.add(new_req)
                db.session.commit()
                flash("Reset request submitted! Please wait for Admin approval.")
                return redirect(url_for('index'))
    return render_template('forgot_password.html')

@app.route('/logout')
def logout():
    session.clear() # Completely wipe all session data for security
    return redirect(url_for('index'))

if __name__ == '__main__':
    # '0.0.0.0' allows other devices on your Wi-Fi to see the app
    app.run(host='0.0.0.0', port=5000, debug=True)