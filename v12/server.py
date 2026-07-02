import threading

from flask import Flask, render_template_string, redirect, url_for, Response, request, jsonify, send_from_directory, make_response, session
from flask_sqlalchemy import SQLAlchemy

try:
    from flask_socketio import SocketIO, join_room, leave_room, disconnect
except ImportError:
    print("Warning: flask_socketio is not installed. WebSocket support may be unavailable.")

try:
    import eventlet
except ImportError:
    print("Warning: eventlet is not installed. WebSocket support may be unavailable.")
from datetime import date, datetime, timedelta
try:
    import pandas as pd
except ImportError:
    print("Warning: pandas is not installed. Data processing will fail.")
try:
    import numpy as np
except ImportError:
    print("Warning: numpy is not installed. Data cleaning may fail.")
from collections import defaultdict
import io
import csv
import json
import socket
import os
import shutil
import re
from typing import List, Dict, Any
import sys
import signal
import ctypes
import time
import webbrowser
import getpass
import atexit

import pyodbc # Added for SQL Server connection string
try:
    import psutil
except ImportError:
    print("Warning: psutil is not installed. CPU/Memory stats will be unavailable.")
    psutil = None

try:
    import openpyxl
except ImportError:
    print("Warning: openpyxl is not installed. Excel file uploads will fail.")


# --- Configuration ---
app = Flask(__name__)
app.secret_key = "production_secure_key" # Keeps the session safe
app.config['SQLALCHEMY_DATABASE_URI'] = "mssql+pyodbc://mis:12345@APGAS1/mis?driver=ODBC+Driver+17+for+SQL+Server"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# Session Security Configurations
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)
app.config['SESSION_PERMANENT'] = False
db = SQLAlchemy(app)

SERVER_PASSWORD = "Raghu143" # WARNING: Hardcoded password. Not for production use.

# SQL Server Connection Configuration (Added for future SQL integration)
# Note: Current persistence logic in server.py uses JSON files.
SQL_CONNECTION_STRING = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=APGAS1;"
    "DATABASE=mis;"
    "UID=mis;"
    "PWD=12345;"
    "TrustServerCertificate=yes;Encrypt=no"
)

def get_db_connection():
    """Helper to create a new connection to SQL Server."""
    try:
        return pyodbc.connect(SQL_CONNECTION_STRING)
    except Exception as e:
        print(f"[!] Database Connection Error: {e}")
        return None

def parse_numeric_value(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        normalized = str(value).strip().replace(',', '').replace('₹', '').replace(' ', '')
        return float(normalized) if normalized != '' else None
    except Exception:
        return None

def get_current_storage_source():
    """Helper to determine if SQL Server is active or if JSON is being used as fallback."""
    conn = get_db_connection()
    source = "SQL" if conn else "JSON"
    if conn:
        conn.close()
    return source

def get_first_matching_key(record, patterns):
    for key in record:
        lower_key = key.lower().strip()
        for pattern in patterns:
            if re.search(pattern, lower_key):
                return key
    return None

def normalize_scrap_library_record(record):
    if not isinstance(record, dict):
        return {}

    normalized = dict(record)

    part_key = get_first_matching_key(record, [r'part[_ ]?no\b', r'fg[_ ]?no\b', r'fg[_ ]?number\b', r'material\b', r'item[_ ]?no\b'])
    unit_price_key = get_first_matching_key(record, [r'unit[_ ]?price\b', r'price\b', r'rate\b', r'cost\b', r'amount\b', r'value\b'])
    msf_key = get_first_matching_key(record, [r'msf[_ ]?part[_ ]?no\b'])
    assy_key = get_first_matching_key(record, [r'assy[_ ]?part[_ ]?no\b'])

    part_no = str(record.get(part_key, '')).strip() if part_key else ''
    unit_price = parse_numeric_value(record.get(unit_price_key)) if unit_price_key else None
    msf_part_no = str(record.get(msf_key, '')).strip() if msf_key else ''
    assy_part_no = str(record.get(assy_key, '')).strip() if assy_key else ''

    # Remove original source keys to prevent duplication in stored JSON
    if part_key: normalized.pop(part_key, None)
    if unit_price_key: normalized.pop(unit_price_key, None)
    if msf_key: normalized.pop(msf_key, None)
    if assy_key: normalized.pop(assy_key, None)

    normalized['Part_No'] = part_no
    normalized['Unit_Price'] = unit_price
    normalized['MSF_PART_NO'] = msf_part_no
    normalized['ASSY_PART_NO'] = assy_part_no

    return normalized


def init_sql_infrastructure():
    """Ensures all necessary tables exist in SQL Server."""
    conn = get_db_connection()
    if not conn: return
    try:
        cursor = conn.cursor()
        # 1. Production Dashboard Data (Aggregated Daily Metrics)
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[production_dashboard_data]') AND type in (N'U'))
        CREATE TABLE production_dashboard_data (
            id INT PRIMARY KEY IDENTITY(1,1),
            [date] DATE NOT NULL UNIQUE,
            lv_production_value FLOAT,
            produced_qty_daily FLOAT,
            input_man_hours_msf FLOAT,
            input_man_hours_assy FLOAT,
            output_man_hours_msf FLOAT,
            output_man_hours_assy FLOAT,
            auto_crimp_output FLOAT,
            semi_crimp_output FLOAT,
            soldering_output FLOAT,
            production_value_month FLOAT,
            msf_p2 FLOAT,
            msf_p7 FLOAT,
            assembly_p2 FLOAT,
            assembly_p7 FLOAT,
            msf_p2_daily FLOAT,
            msf_p7_daily FLOAT,
            assembly_p2_daily FLOAT,
            assembly_p7_daily FLOAT,
            auto_crimp_avg FLOAT,
            semi_crimp_avg FLOAT,
            soldering_avg FLOAT,
            productivity_value FLOAT,
            schedule_average FLOAT,
            head_count_p2 FLOAT,
            head_count_p7 FLOAT,
            auto_crimp_a FLOAT,
            auto_crimp_b FLOAT,
            auto_crimp_c FLOAT,
            semi_crimp_a FLOAT,
            semi_crimp_b FLOAT,
            semi_crimp_c FLOAT,
            soldering_a FLOAT,
            soldering_b FLOAT,
            soldering_c FLOAT
        );
        """)

        # 2. Customer Trend Summary (Monthly aggregated)
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[CustomerTrendSummary]') AND type in (N'U'))
        CREATE TABLE CustomerTrendSummary (
            id INT PRIMARY KEY IDENTITY(1,1),
            month_key VARCHAR(7) NOT NULL,
            customer_name VARCHAR(255),
            overall_output FLOAT,
            percentage_input FLOAT
        );
        """)

        # 3. Customer Detailed Trend (Daily Part No Grid)
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[CustomerDetailedTrend]') AND type in (N'U'))
        CREATE TABLE CustomerDetailedTrend (
            month_key VARCHAR(7) PRIMARY KEY,
            data_json NVARCHAR(MAX)
        );
        """)

        # 4. Scrap Log
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[ScrapLog]') AND type in (N'U'))
        CREATE TABLE ScrapLog (
            id INT PRIMARY KEY IDENTITY(1,1),
            [timestamp] DATETIME,
            machine VARCHAR(50),
            fg_part_no VARCHAR(100),
            cable_id VARCHAR(100),
            component_type VARCHAR(50),
            cable_qty FLOAT,
            t1_id VARCHAR(100),
            t1_qty INT,
            t2_id VARCHAR(100),
            t2_qty INT,
            batch VARCHAR(100),
            total_meters FLOAT,
            reason VARCHAR(255),
            operator_name VARCHAR(100),
            shift VARCHAR(10)
        );
        """)

        # 6. Scrap Master Data for dashboard uploads and reloads
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[ScrapMasterData]') AND type in (N'U'))
        CREATE TABLE ScrapMasterData (
            id INT PRIMARY KEY IDENTITY(1,1),
            record_json NVARCHAR(MAX) NOT NULL,
            created_at DATETIME DEFAULT GETDATE()
        );
        """)

        # Ensure any migrated databases get the newer scrap columns without breaking startup.
        for col_def in [
            "cable_id VARCHAR(100)",
            "component_type VARCHAR(50)",
            "cable_qty FLOAT",
            "t1_id VARCHAR(100)",
            "t1_qty INT",
            "t2_id VARCHAR(100)",
            "t2_qty INT",
            "batch VARCHAR(100)",
            "solved_by VARCHAR(100)"
        ]:
            try:
                cursor.execute(f"ALTER TABLE ScrapLog ADD {col_def}")
            except Exception:
                pass

        # 5. Live Production Log (Detailed Worker Submissions)
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[LiveProductionLog]') AND type in (N'U'))
        CREATE TABLE LiveProductionLog (
            id INT PRIMARY KEY IDENTITY(1,1),
            [datetime] DATETIME,
            operator_name VARCHAR(100),
            shift VARCHAR(10),
            machine_name VARCHAR(50),
            fg_part_no VARCHAR(100),
            cable_id VARCHAR(100),
            produced_qty INT,
            produced_length FLOAT,
            qty_produced_hours FLOAT,
            t1_terminal_id VARCHAR(100),
            t1_apl_no VARCHAR(100),
            t2_terminal_id VARCHAR(100),
            t2_apl_no VARCHAR(100),
            data_json NVARCHAR(MAX) -- Stores terminal measurements as JSON for simplicity
        );
        """)

        # 8. Maintenance Downtime Log
        cursor.execute("""
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[MaintenanceDowntimeLog]') AND type in (N'U'))
        CREATE TABLE MaintenanceDowntimeLog (
            id INT PRIMARY KEY IDENTITY(1,1),
            start_time DATETIME,
            end_time DATETIME,
            total_hours FLOAT,
            worker_name VARCHAR(100),
            shift VARCHAR(10),
            machine_name VARCHAR(50),
            fg_part_no VARCHAR(100),
            cable_id VARCHAR(100),
            reason VARCHAR(255),
            t1_apl_no VARCHAR(100),
            t2_apl_no VARCHAR(100),
            solved_by VARCHAR(100)
        );
        """)

        cursor.execute(""" -- 9. Applicator Life Limits
        IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[ApplicatorLifeLimits]') AND type in (N'U'))
        CREATE TABLE ApplicatorLifeLimits (
            id INT PRIMARY KEY IDENTITY(1,1),
            applicator_no VARCHAR(100) NOT NULL UNIQUE,
            life_count INT,
            updated_at DATETIME DEFAULT GETDATE()
        );
        """)

        conn.commit()
        conn.close()
        print("[*] SQL Server infrastructure verified/created.")
    except Exception as e:
        print(f"[!] SQL Infrastructure Init Error: {e}")

# User Database for different dashboards
USERS_FILE = 'users.json'
USER_DB = {} # Initialized after helper functions
PENDING_PASSWORD_REQUESTS = []

# Server runtime state
SERVER_START_TIME = datetime.now()

socketio = SocketIO(app, async_mode='eventlet', cors_allowed_origins="*")

# --- Persistence Filenames ---
PRODUCTION_FILE = 'production_log.json'
STATE_FILE = 'machine_state.json'
SCRAP_FILE = 'scrap_log.json'
ACTIVITY_LOG_FILE = 'activity_log.json'
SCRAP_LIBRARY_FILE = 'scrap_library.json'
# For Production Dashboard (from server2.py)
DB_FILE = 'database.json'
BACKUP_DIR = 'backups' # Unified backup directory

# --- App.py Global State ---
latest_master_data_for_backup = []
UPLOAD_FOLDER = 'uploads'

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
if not os.path.exists(BACKUP_DIR):
    os.makedirs(BACKUP_DIR)

# --- Persistence Helper Functions ---
def load_json_file(filename, default):
    if os.path.exists(filename):
        try:
            with open(filename, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            print(f"Warning: {filename} corrupted. Using default.")
    return default

def save_json_file(filename, data):
    try:
        with open(filename, 'w') as f:
            json.dump(data, f, indent=4)
    except IOError as e:
        print(f"Error saving {filename}: {e}")

# Initialize User Database with persistence
USER_DB = load_json_file(USERS_FILE, {
    "admin": {"password": "admin123", "redirect": "/server_control"},
    "production": {"password": "prod123", "redirect": "/production_dashboard"},
    "scrap": {"password": "scrap123", "redirect": "/scrapdashboard"},
    "live": {"password": "live123", "redirect": "/dashboard"},
    "maint": {"password": "maint123", "redirect": "/maintenance"},
    "maintenance": {"password": "maint123", "redirect": "/maintenance"}
})
if not os.path.exists(USERS_FILE):
    save_json_file(USERS_FILE, USER_DB)

def load_production_log():
    """Fetches real-time production submissions from SQL Server."""
    try:
        conn = get_db_connection()
        if not conn:
            log = load_json_file(PRODUCTION_FILE, [])
            for entry in log:
                if entry.get('datetime') and isinstance(entry['datetime'], str):
                    try: entry['datetime'] = datetime.fromisoformat(entry['datetime'])
                    except: pass
            return log

        cursor = conn.cursor()
        cursor.execute("SELECT * FROM LiveProductionLog ORDER BY [datetime] DESC")
        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
        log = []
        for row in rows:
            d = dict(zip(columns, row))
            # Merge the measurements from JSON column
            if d.get('data_json'):
                measurements = json.loads(d['data_json'])
                d.update(measurements)
            log.append(d)
        conn.close()
        return log
    except Exception as e:
        print(f"SQL Load Production Error: {e}")
        return load_json_file(PRODUCTION_FILE, [])

def save_production_log(log):
    """Saves production log to SQL Server (Transactional refresh)."""
    try:
        # Local JSON backup
        serializable = []
        for item in log:
            d = item.copy()
            if isinstance(d.get('datetime'), (datetime, date)): d['datetime'] = d['datetime'].isoformat()
            serializable.append(d)
        save_json_file(PRODUCTION_FILE, serializable)

        conn = get_db_connection()
        if not conn: return
        cursor = conn.cursor()
        cursor.execute("TRUNCATE TABLE LiveProductionLog")
        for item in log:
            measurements = {k: v for k, v in item.items() if 'height' in k or 'width' in k or 'pull' in k or 'seal' in k}
            cursor.execute("""
                INSERT INTO LiveProductionLog ([datetime], operator_name, shift, machine_name, fg_part_no, cable_id, produced_qty, produced_length, qty_produced_hours, t1_terminal_id, t1_apl_no, t2_terminal_id, t2_apl_no, data_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                item.get('datetime'), item.get('operator_name'), item.get('shift'), item.get('machine_name'),
                item.get('fg_part_no'), item.get('cable_id'), item.get('produced_qty'), item.get('produced_length'),
                item.get('qty_produced_hours'), item.get('t1_terminal_id'), item.get('t1_apl_no'), 
                item.get('t2_terminal_id'), item.get('t2_apl_no'), json.dumps(measurements))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"SQL Save Production Error: {e}")

def load_machine_state():
    state = load_json_file(STATE_FILE, {})
    return state.get('plans', {}), state.get('queues', {}), state.get('history', {})

def save_machine_state(plans, queues, history):
    save_json_file(STATE_FILE, {'plans': plans, 'queues': queues, 'history': history})


def normalize_scrap_entry(entry):
    if not isinstance(entry, dict):
        return entry

    if entry.get('fg_part_no') and not entry.get('fg_part'):
        entry['fg_part'] = entry['fg_part_no']

    if entry.get('cable_id') is None:
        entry['cable_id'] = ''

    entry.setdefault('fg_part', '')
    entry.setdefault('component_type', 'CABLE')
    entry.setdefault('cable_qty', 0)
    entry.setdefault('t1_id', '')
    entry.setdefault('t1_qty', 0)
    entry.setdefault('t2_id', '')
    entry.setdefault('t2_qty', 0)
    entry.setdefault('batch', '')
    entry.setdefault('total_meters', 0)
    entry.setdefault('reason', '')

    return entry


def load_scrap_log():
    """Fetches scrap submissions from SQL Server."""
    try:
        conn = get_db_connection()
        if not conn: return []
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM ScrapLog ORDER BY [timestamp] DESC")
        columns = [column[0] for column in cursor.description]
        data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        conn.close()
        # Normalize timestamps and field names for JS
        normalized = []
        for d in data:
            if d.get('timestamp'):
                d['timestamp'] = d['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
            normalized.append(normalize_scrap_entry(d))
        return normalized
    except Exception as e:
        print(f"SQL Load Scrap Error: {e}")
        fallback_data = load_json_file(SCRAP_FILE, [])
        return [normalize_scrap_entry(item) for item in fallback_data]

def save_scrap_log(log):
    """Syncs scrap log to SQL Server."""
    try:
        conn = get_db_connection()
        if not conn: return
        cursor = conn.cursor()
        cursor.execute("TRUNCATE TABLE ScrapLog")
        for item in log:
            # Convert timestamp string to datetime object for SQL insertion
            timestamp_dt = None
            if item.get('timestamp'):
                try: timestamp_dt = datetime.strptime(item['timestamp'], '%Y-%m-%d %H:%M:%S')
                except ValueError: pass # Keep as None if parsing fails
            cursor.execute("""
                INSERT INTO ScrapLog ([timestamp], machine, fg_part_no, cable_id, component_type, cable_qty,
                    t1_id, t1_qty, t2_id, t2_qty, batch, total_meters, reason, operator_name, shift)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                timestamp_dt, item.get('machine'), item.get('fg_part'), item.get('cable_id'),
                item.get('component_type'), item.get('cable_qty'), item.get('t1_id'), item.get('t1_qty'),
                item.get('t2_id'), item.get('t2_qty'), item.get('batch'), item.get('total_meters'),
                item.get('reason'), item.get('operator_name'), item.get('shift'))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"SQL Save Scrap Error: {e}")

def load_activity_log():
    return load_json_file(ACTIVITY_LOG_FILE, [])

def save_activity_log(log):
    save_json_file(ACTIVITY_LOG_FILE, log)

def log_activity(activity_type: str, details: Dict[str, Any]):
    log = load_activity_log()
    log.insert(0, {
        'timestamp': datetime.now().isoformat(),
        'type': activity_type,
        'details': details
    })
    # Keep the log from growing indefinitely, save the most recent 1000 entries
    save_activity_log(log[:1000])

def load_html_file(filename):
    """Helper to load HTML file content as string from the script's directory."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base_dir, filename)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    return f"<h1>Error: {filename} not found at {path}</h1>"

def backup_app_data_on_shutdown():
    """Saves the last uploaded dataset to a file on server shutdown."""
    if latest_master_data_for_backup:
        print("--- Performing shutdown backup of App Data ---")
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        filename = os.path.join(BACKUP_DIR, f'shutdown_backup_{timestamp}.json')
        try:
            with open(filename, 'w') as f:
                json.dump(latest_master_data_for_backup, f, indent=4)
            print(f"SUCCESS: App Data backed up to {filename}")
        except Exception as e:
            print(f"ERROR: Could not perform shutdown backup: {e}")

atexit.register(backup_app_data_on_shutdown)

# --- Persistence for Production Dashboard (from server2.py) ---
def load_db():
    """Loads dashboard data by prioritizing SQL Server."""
    db_state = {"daily_data": {}, "trend_data": {}, "trend_chart_data": [], "customer_daily_trend_data": {}}
    try:
        conn = get_db_connection()
        if not conn: return load_json_file(DB_FILE, db_state)
        cursor = conn.cursor()

        # Load Trend Chart Data and reconstruct daily_data entries for dashboard panels
        cursor.execute("SELECT * FROM production_dashboard_data ORDER BY [date] ASC")
        cols = [c[0] for c in cursor.description]
        rows = cursor.fetchall()
        db_state["trend_chart_data"] = []
        for row in rows:
            d = dict(zip(cols, row))
            d_key = d['date'].strftime('%Y-%m-%d')
            d['date'] = d_key
            db_state["trend_chart_data"].append(d)
            
            # Reconstruct nested structure used by dashboard JS
            db_state["daily_data"][d_key] = {
                "daily_values": {
                    "lv_production_value": d.get('lv_production_value'),
                    "produced_qty_daily": d.get('produced_qty_daily'),
                    "productivity_value": d.get('productivity_value'),
                    "schedule_average": d.get('schedule_average'),
                    "input_man_hours_msf": d.get('input_man_hours_msf'),
                    "input_man_hours_assy": d.get('input_man_hours_assy'),
                    "output_man_hours_msf": d.get('output_man_hours_msf'),
                    "output_man_hours_assy": d.get('output_man_hours_assy')
                },
                "monthly_totals": {
                    "auto_crimp_output": d.get('auto_crimp_output'),
                    "semi_crimp_output": d.get('semi_crimp_output'),
                    "soldering_output": d.get('soldering_output'),
                    "production_value_month": d.get('production_value_month')
                },
                "cuts_averages": {
                    "auto_crimp_average": d.get('auto_crimp_avg'),
                    "semi_crimp_average": d.get('semi_crimp_avg'),
                    "soldering_average": d.get('soldering_avg')
                },
                "breakdown_time": {
                    "msf_plant_2": d.get('msf_p2_daily'),
                    "msf_plant_7": d.get('msf_p7_daily'),
                    "assembly_plant_2": d.get('assembly_p2_daily'),
                    "assembly_plant_7": d.get('assembly_p7_daily'),
                    "m_total_msf_p2": d.get('msf_p2'),
                    "m_total_msf_p7": d.get('msf_p7'),
                    "m_total_assembly_p2": d.get('assembly_p2'),
                    "m_total_assembly_p7": d.get('assembly_p7')
                },
                "shift_breakdown": {
                    "auto_crimp": {
                        "shift_a": d.get('auto_crimp_a'),
                        "shift_b": d.get('auto_crimp_b'),
                        "shift_c": d.get('auto_crimp_c')
                    },
                    "semi_crimp": {
                        "shift_a": d.get('semi_crimp_a'),
                        "shift_b": d.get('semi_crimp_b'),
                        "shift_c": d.get('semi_crimp_c')
                    },
                    "soldering": {
                        "shift_a": d.get('soldering_a'),
                        "shift_b": d.get('soldering_b'),
                        "shift_c": d.get('soldering_c')
                    }
                },
                "head_count": {
                    "plant_2": d.get('head_count_p2'),
                    "plant_7": d.get('head_count_p7')
                }
            }

        # Load Customer Trend Summary
        cursor.execute("SELECT * FROM CustomerTrendSummary")
        rows = cursor.fetchall()
        for r in rows:
            m_key = r[1]
            if m_key not in db_state["trend_data"]: db_state["trend_data"][m_key] = []
            db_state["trend_data"][m_key].append({
                "customer_name": r[2], "overall_output": r[3], "percentage_input": r[4]
            })

        # Load Detailed Trends (JSON Blobs)
        cursor.execute("SELECT * FROM CustomerDetailedTrend")
        rows = cursor.fetchall()
        for r in rows:
            db_state["customer_daily_trend_data"][r[0]] = json.loads(r[1])

        conn.close()
        return db_state
    except Exception as e:
        print(f"SQL Load DB Error: {e}")
        return load_json_file(DB_FILE, db_state)

def create_daily_backup(data):
    """Creates or updates a backup of the database for the current day."""
    try:
        if not os.path.exists(BACKUP_DIR):
            os.makedirs(BACKUP_DIR)
        
        today_str = datetime.now().strftime("%Y-%m-%d")
        backup_path = os.path.join(BACKUP_DIR, f"database_backup_{today_str}.json")
        
        with open(backup_path, 'w') as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Automatic backup failed: {e}")

def save_db(data):
    """Saves dashboard state to SQL Server."""
    try:
        conn = get_db_connection()
        if not conn: return
        cursor = conn.cursor()

        # 1. Sync Customer Trend Summary
        cursor.execute("TRUNCATE TABLE CustomerTrendSummary")
        for month, customers in data.get('trend_data', {}).items():
            for c in customers:
                cursor.execute("""
                    INSERT INTO CustomerTrendSummary (month_key, customer_name, overall_output, percentage_input)
                    VALUES (?, ?, ?, ?)""", month, c.get('customer_name'), c.get('overall_output'), c.get('percentage_input'))

        # 2. Sync Detailed Trends
        for month, grid in data.get('customer_daily_trend_data', {}).items():
            cursor.execute("""
                IF EXISTS (SELECT 1 FROM CustomerDetailedTrend WHERE month_key = ?)
                UPDATE CustomerDetailedTrend SET data_json = ? WHERE month_key = ?
                ELSE
                INSERT INTO CustomerDetailedTrend (month_key, data_json) VALUES (?, ?)""",
                month, json.dumps(grid), month, month, json.dumps(grid))

        # 3. Sync Daily Metrics (production_dashboard_data table)
        for item in data.get('trend_chart_data', []):
            values = [
                item.get('lv_production_value'), item.get('produced_qty_daily'), item.get('input_man_hours_msf'), item.get('input_man_hours_assy'),
                item.get('output_man_hours_msf'), item.get('output_man_hours_assy'), item.get('auto_crimp_output'), item.get('semi_crimp_output'),
                item.get('soldering_output'), item.get('production_value_month'), item.get('msf_p2'), item.get('msf_p7'), item.get('assembly_p2'),
                item.get('assembly_p7'), item.get('msf_p2_daily'), item.get('msf_p7_daily'), item.get('assembly_p2_daily'), item.get('assembly_p7_daily'),
                item.get('auto_crimp_avg'), item.get('semi_crimp_avg'), item.get('soldering_avg'), item.get('productivity_value'),
                item.get('schedule_average'), item.get('head_count_p2'), item.get('head_count_p7'),
                item.get('auto_crimp_a'), item.get('auto_crimp_b'), item.get('auto_crimp_c'),
                item.get('semi_crimp_a'), item.get('semi_crimp_b'), item.get('semi_crimp_c'),
                item.get('soldering_a'), item.get('soldering_b'), item.get('soldering_c')
            ]
            date_key = item.get('date')
            
            cursor.execute("""
                IF EXISTS (SELECT 1 FROM production_dashboard_data WHERE [date] = ?)
                UPDATE production_dashboard_data SET 
                    lv_production_value=?, produced_qty_daily=?, input_man_hours_msf=?, input_man_hours_assy=?,
                    output_man_hours_msf=?, output_man_hours_assy=?, auto_crimp_output=?, semi_crimp_output=?,
                    soldering_output=?, production_value_month=?, msf_p2=?, msf_p7=?, assembly_p2=?,
                    assembly_p7=?, msf_p2_daily=?, msf_p7_daily=?, assembly_p2_daily=?, assembly_p7_daily=?,
                    auto_crimp_avg=?, semi_crimp_avg=?, soldering_avg=?, productivity_value=?,
                    schedule_average=?, head_count_p2=?, head_count_p7=?,
                    auto_crimp_a=?, auto_crimp_b=?, auto_crimp_c=?,
                    semi_crimp_a=?, semi_crimp_b=?, semi_crimp_c=?,
                    soldering_a=?, soldering_b=?, soldering_c=?
                WHERE [date] = ?
                ELSE
                INSERT INTO production_dashboard_data (
                    [date], lv_production_value, produced_qty_daily, input_man_hours_msf, input_man_hours_assy,
                    output_man_hours_msf, output_man_hours_assy, auto_crimp_output, semi_crimp_output,
                    soldering_output, production_value_month, msf_p2, msf_p7, assembly_p2,
                    assembly_p7, msf_p2_daily, msf_p7_daily, assembly_p2_daily, assembly_p7_daily,
                    auto_crimp_avg, semi_crimp_avg, soldering_avg, productivity_value,
                    schedule_average, head_count_p2, head_count_p7,
                    auto_crimp_a, auto_crimp_b, auto_crimp_c,
                    semi_crimp_a, semi_crimp_b, semi_crimp_c,
                    soldering_a, soldering_b, soldering_c
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, [date_key] + values + [date_key] + [date_key] + values)

        conn.commit()
        conn.close()
    except Exception as e:
        print(f"SQL Save DB Error: {e}")

    # Still save to JSON as local backup
    with open(DB_FILE, 'w') as f: json.dump(data, f, indent=4)

# --- Data Storage (In-memory/File-based Persistence) ---
SUBMISSION_LOG = load_production_log()
MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY = load_machine_state()
SCRAP_LOG = load_scrap_log() # This is for worker-submitted scrap, not dashboard scrap
SID_TO_MACHINE: Dict[str, str] = {}
MACHINE_LIVE_STATUS: Dict[str, Dict[str, str]] = {}
CLIENT_METADATA: Dict[str, Dict[str, Any]] = {}
SERVER_ACTIVE = True # Global flag for server operations (Set to True for automatic start)

# --- NEW: Stock Persistence Functions ---
STOCK_FILE = 'cable_stock_data.json'
INWARD_FILE = 'cable_inward_data.json'

def load_stock_data() -> Dict[str, float]:
    """Loads cable stock data from a JSON file."""
    if os.path.exists(STOCK_FILE):
        try:
            with open(STOCK_FILE, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {STOCK_FILE} is corrupted. Starting with empty stock.")
            return {}
    return {}

def save_stock_data(data: Dict[str, float]):
    """Saves cable stock data to a JSON file."""
    with open(STOCK_FILE, 'w') as f:
        json.dump(data, f, indent=4, sort_keys=True) 

def load_inward_data() -> Dict[str, float]:
    """Loads cable inward data from a JSON file."""
    if os.path.exists(INWARD_FILE):
        try:
            with open(INWARD_FILE, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            return {}
    return {}

def save_inward_data(data: Dict[str, float]):
    """Saves cable inward data to a JSON file."""
    with open(INWARD_FILE, 'w') as f:
        json.dump(data, f, indent=4, sort_keys=True)

# Initial load of the stock data on server startup
INITIAL_CABLE_STOCK = load_stock_data()
INWARD_STOCK = load_inward_data()

# ---------------------------------------------


# --- NEW: Downtime Persistence Functions ---
DOWNTIME_FILE = 'downtime_log_data.json'
SUBMITTED_DOWNTIME_FILE = 'submitted_downtime_log.json'
DOWNTIME_LOG: List[Dict[str, Any]] = []
SUBMITTED_DOWNTIME_LOG: List[Dict[str, Any]] = []
APPLICATOR_LIFE_LIMITS: Dict[str, int] = {}

def load_downtime_data() -> List[Dict[str, Any]]:
    """Fetches maintenance downtime log from SQL Server."""
    try:
        conn = get_db_connection()
        if not conn:
            log = load_json_file(DOWNTIME_FILE, [])
            # Parse ISO strings back to datetime objects for server-side logic
            for entry in log:
                if entry.get('start_time') and isinstance(entry['start_time'], str):
                    try: entry['start_time'] = datetime.fromisoformat(entry['start_time'])
                    except: pass
                if entry.get('end_time') and isinstance(entry['end_time'], str):
                    try: entry['end_time'] = datetime.fromisoformat(entry['end_time'])
                    except: pass
            return log

        cursor = conn.cursor()
        cursor.execute("SELECT * FROM MaintenanceDowntimeLog ORDER BY start_time DESC")
        columns = [column[0] for column in cursor.description]
        data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        conn.close()
        return data
    except Exception as e:
        print(f"SQL Load Downtime Error: {e}")
        return []

def load_submitted_downtime() -> List[Dict[str, Any]]:
    """Loads unverified downtime entries submitted by workers."""
    log = load_json_file(SUBMITTED_DOWNTIME_FILE, [])
    for entry in log:
        if entry.get('start_time') and isinstance(entry['start_time'], str):
            try: entry['start_time'] = datetime.fromisoformat(entry['start_time'])
            except: pass
        if entry.get('end_time') and isinstance(entry['end_time'], str):
            try: entry['end_time'] = datetime.fromisoformat(entry['end_time'])
            except: pass
    return log

def save_submitted_downtime(data):
    serializable = []
    for item in data:
        d = item.copy()
        if isinstance(d.get('start_time'), (datetime, date)): d['start_time'] = d['start_time'].isoformat()
        if isinstance(d.get('end_time'), (datetime, date)): d['end_time'] = d['end_time'].isoformat()
        serializable.append(d)
    save_json_file(SUBMITTED_DOWNTIME_FILE, serializable)

def load_applicator_life_limits() -> Dict[str, int]:
    """Fetches applicator life limit data from SQL Server."""
    try:
        conn = get_db_connection()
        if not conn:
            return {}
        cursor = conn.cursor()
        cursor.execute("SELECT applicator_no, life_count FROM ApplicatorLifeLimits")
        rows = cursor.fetchall()
        conn.close()
        limits = {}
        for row in rows:
            applicator_no = str(row[0]).strip().upper()
            life_count = int(row[1]) if row[1] is not None else 0
            if applicator_no and life_count > 0:
                limits[applicator_no] = life_count
        return limits
    except Exception as e:
        print(f"SQL Load Applicator Life Limits Error: {e}")
        return {}


def load_latest_master_data():
    """
    Loads the master scrap dataset from SQL Server on startup.
    """
    global latest_master_data_for_backup
    try:
        conn = get_db_connection()
        if not conn:
            return

        cursor = conn.cursor()
        cursor.execute("SELECT record_json FROM ScrapMasterData ORDER BY id ASC")
        rows = cursor.fetchall()
        latest_master_data_for_backup = []
        for row in rows:
            try:
                latest_master_data_for_backup.append(json.loads(row[0]))
            except:
                continue
        conn.close()
        print(f"[SERVER] Initialized with {len(latest_master_data_for_backup)} records from SQL.")
    except Exception as e:
        print(f"[SERVER] Warning: Failed to load latest dashboard data from SQL: {e}")
        latest_master_data_for_backup = []

# Load data immediately on startup
# Note: the table is created during init_sql_infrastructure, so the loading
# sequence must follow the SQL initialization step in main startup.
# load_latest_master_data()

def save_downtime_data(data: List[Dict[str, Any]]):
    """Syncs maintenance downtime log to SQL Server."""
    try:
        # Save to local JSON fallback first
        serializable = []
        for item in data:
            d = item.copy()
            if isinstance(d.get('start_time'), (datetime, date)): d['start_time'] = d['start_time'].isoformat()
            if isinstance(d.get('end_time'), (datetime, date)): d['end_time'] = d['end_time'].isoformat()
            serializable.append(d)
        save_json_file(DOWNTIME_FILE, serializable)

        conn = get_db_connection()
        if not conn: return
        cursor = conn.cursor()
        cursor.execute("TRUNCATE TABLE MaintenanceDowntimeLog")
        for item in data:
            cursor.execute("""
                INSERT INTO MaintenanceDowntimeLog (start_time, end_time, total_hours, worker_name, shift, machine_name, fg_part_no, cable_id, reason, t1_apl_no, t2_apl_no, solved_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                item.get('start_time'), item.get('end_time'), item.get('total_hours'),
                item.get('worker_name'), item.get('shift'), item.get('machine_name'),
                item.get('fg_part_no'), item.get('cable_id'), item.get('reason'),
                item.get('t1_apl_no'), item.get('t2_apl_no'), item.get('solved_by'))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"SQL Save Downtime Error: {e}")


def save_applicator_life_limits(limits: Dict[str, int]):
    """Saves applicator life limit values to SQL Server."""
    try:
        conn = get_db_connection()
        if not conn:
            return
        cursor = conn.cursor()
        cursor.execute("TRUNCATE TABLE ApplicatorLifeLimits")
        for appl, life_count in limits.items():
            cursor.execute(
                "INSERT INTO ApplicatorLifeLimits (applicator_no, life_count) VALUES (?, ?)",
                appl, life_count)
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"SQL Save Applicator Life Limits Error: {e}")


# Initial load of the downtime data and applicator life limits on server startup
DOWNTIME_LOG = load_downtime_data()
SUBMITTED_DOWNTIME_LOG = load_submitted_downtime()
APPLICATOR_LIFE_LIMITS = load_applicator_life_limits()
# ---------------------------------------------


# --- Function to broadcast the online machine list (UNCHANGED) ---
def broadcast_online_status():
    """Calculates the list of unique online machines and broadcasts it to all clients."""
    online_machines = list(set(SID_TO_MACHINE.values()))
    
    # Identify machines currently in DOWNTIME status
    maintenance_machines = [m for m, s in MACHINE_LIVE_STATUS.items() if s.get('status') == 'DOWNTIME']
    
    print(f"Currently online machines: {online_machines}")
    socketio.emit('update_machine_status', {
        'onlineMachines': online_machines,
        'maintenanceMachines': maintenance_machines
    })

# --- Helper Function to Get Data by Date Range ---
def get_data_for_range(start_date_str, end_date_str):
    """Filters the submission log for a date range (YYYY-MM-DD)."""
    if not start_date_str or not end_date_str:
        return SUBMISSION_LOG

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        return SUBMISSION_LOG

    filtered_log = [
        entry for entry in SUBMISSION_LOG 
        if entry.get('datetime') and start_date <= entry['datetime'].date() <= end_date
    ]
    
    filtered_log.sort(key=lambda x: x['datetime'], reverse=True) 
    return filtered_log

# --- NEW Helper Function to Get Downtime Data by Range ---
def get_downtime_for_range(start_date_str, end_date_str) -> List[Dict[str, Any]]:
    """Filters the downtime log for a date range (YYYY-MM-DD)."""
    if not start_date_str or not end_date_str:
        return DOWNTIME_LOG

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        return DOWNTIME_LOG

    filtered_log = [
        entry for entry in DOWNTIME_LOG 
        if entry.get('start_time') and start_date <= entry['start_time'].date() <= end_date
    ]
    
    filtered_log.sort(key=lambda x: x['start_time'], reverse=True) 
    return filtered_log

def get_submitted_downtime_for_range(start_date_str, end_date_str) -> List[Dict[str, Any]]:
    if not start_date_str or not end_date_str: return SUBMITTED_DOWNTIME_LOG
    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError: return SUBMITTED_DOWNTIME_LOG
    filtered = [
        entry for entry in SUBMITTED_DOWNTIME_LOG 
        if entry.get('start_time') and start_date <= entry['start_time'].date() <= end_date
    ]
    return filtered

# --- NEW Helper Function to Get Scrap Data by Range ---
def get_scrap_for_range(start_date_str, end_date_str) -> List[Dict[str, Any]]:
    """Filters the scrap log for a date range (YYYY-MM-DD)."""
    if not start_date_str or not end_date_str:
        return SCRAP_LOG

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        return SCRAP_LOG

    filtered_log = []
    for entry in SCRAP_LOG:
        ts = entry.get('timestamp')
        if ts:
            try:
                entry_dt = datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')
                if start_date <= entry_dt.date() <= end_date:
                    filtered_log.append(entry)
            except ValueError:
                pass 
    
    filtered_log.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
    return filtered_log

def get_applicator_usage_summary():
    """Calculates cumulative strokes per applicator from all production logs."""
    usage = defaultdict(int)
    for entry in SUBMISSION_LOG:
        try:
            qty = int(entry.get('produced_qty', 0))
            # Normalize keys to match those used in production submissions
            t1 = str(entry.get('t1_apl_no', '')).strip().upper()
            t2 = str(entry.get('t2_apl_no', '')).strip().upper()
            
            if t1 and t1 not in ['', 'N/A', 'NONE']:
                usage[t1] += qty
            if t2 and t2 not in ['', 'N/A', 'NONE']:
                usage[t2] += qty
        except:
            continue
    return dict(usage)

# --- Broadcast Function (UPDATED for Downtime and Stock Data) ---
def broadcast_data(start_date=None, end_date=None):
    """
    Broadcasts the data for the requested date range to the dashboard.
    """
    global INITIAL_CABLE_STOCK, DOWNTIME_LOG

    if not start_date:
        start_date = datetime.now().strftime('%Y-%m-%d')
    if not end_date:
        end_date = start_date
        
    log_to_send = get_data_for_range(start_date, end_date)
    downtime_log_to_send = get_downtime_for_range(start_date, end_date) 
    submitted_log_to_send = get_submitted_downtime_for_range(start_date, end_date)
    scrap_log_to_send = get_scrap_for_range(start_date, end_date)
    
    # Check database connection status for verification
    conn = get_db_connection()
    storage_source = "SQL" if conn else "JSON"
    if conn: conn.close()

    data_to_send = []
    machine_qty_totals = defaultdict(int) 

    # --- Production Log Processing (Unchanged) ---
    for entry in log_to_send:
        # Note: The server combines Measured and Manual into a single field for display/export
        t1_crimp_height = entry.get('t1_crimp_height_manual') or entry.get('t1_crimp_height_measured')
        t1_insulation_height = entry.get('t1_insulation_height_manual') or entry.get('t1_insulation_height_measured')
        t1_crimp_width = entry.get('t1_crimp_width_manual') or entry.get('t1_crimp_width_measured')
        t1_insulation_width = entry.get('t1_insulation_width_manual') or entry.get('t1_insulation_width_measured')
        t1_pull_force = entry.get('t1_pull_force_manual') or entry.get('t1_pull_force_measured')
        
        t2_crimp_height = entry.get('t2_crimp_height_manual') or entry.get('t2_crimp_height_measured')
        t2_insulation_height = entry.get('t2_insulation_height_manual') or entry.get('t2_insulation_height_measured')
        t2_crimp_width = entry.get('t2_crimp_width_manual') or entry.get('t2_crimp_width_measured')
        t2_insulation_width = entry.get('t2_insulation_width_manual') or entry.get('t2_insulation_width_measured')
        t2_pull_force = entry.get('t2_pull_force_manual') or entry.get('t2_pull_force_measured')
        
        clean_entry = {
            'time_display': entry['datetime'].strftime("%Y-%m-%d %H:%M:%S"),
            'worker_name': entry.get('operator_name', 'N/A'), 
            'shift': entry.get('shift', 'N/A'), 
            'machine_name': entry.get('machine_name', 'N/A'),
            'fg_part_no': entry.get('fg_part_no', 'N/A'),
            'cable_id': entry.get('cable_id', 'N/A'),
            'produced_qty': entry.get('produced_qty', 0),
            'produced_length': entry.get('produced_length', 0.0),
            'qty_produced_hours': entry.get('qty_produced_hours', 0.0),
            't1_terminal_id': entry.get('t1_terminal_id', ''), 
            't1_apl_no': entry.get('t1_apl_no', ''), 
            't1_seal_1': entry.get('t1_seal_1', ''),
            't1_crimp_height': t1_crimp_height,
            't1_insulation_height': t1_insulation_height,
            't1_crimp_width': t1_crimp_width,
            't1_insulation_width': t1_insulation_width,
            't1_pull_force': t1_pull_force,
            't2_terminal_id': entry.get('t2_terminal_id', ''), 
            't2_apl_no': entry.get('t2_apl_no', ''), 
            't2_seal_2': entry.get('t2_seal_2', ''),
            't2_crimp_height': t2_crimp_height,
            't2_insulation_height': t2_insulation_height,
            't2_crimp_width': t2_crimp_width,
            't2_insulation_width': t2_insulation_width,
            't2_pull_force': t2_pull_force
        }
        data_to_send.append(clean_entry)
        
        try:
             qty = int(entry.get('produced_qty', 0))
        except (ValueError, TypeError):
             qty = 0
             
        machine_qty_totals[entry.get('machine_name', 'UNKNOWN')] += qty

    chart_data = [{'machine': k, 'total_qty': v} for k, v in machine_qty_totals.items()]

    # --- NEW: Downtime Log Processing ---
    serializable_downtime = []
    for entry in downtime_log_to_send:
        downtime_entry = entry.copy()
        # Convert datetime back to ISO string for transmission to the dashboard
        if 'start_time' in downtime_entry and downtime_entry['start_time']:
            downtime_entry['start_time'] = downtime_entry['start_time'].isoformat()
        if 'end_time' in downtime_entry and downtime_entry['end_time']:
            downtime_entry['end_time'] = downtime_entry['end_time'].isoformat()
        serializable_downtime.append(downtime_entry)
    # --- END NEW: Downtime Log Processing ---
    
    serializable_submitted = []
    for entry in submitted_log_to_send:
        d = entry.copy()
        if d.get('start_time'): d['start_time'] = d['start_time'].isoformat() if isinstance(d['start_time'], datetime) else d['start_time']
        if d.get('end_time'): d['end_time'] = d['end_time'].isoformat() if isinstance(d['end_time'], datetime) else d['end_time']
        serializable_submitted.append(d)

    data = {
        'log': data_to_send,
        'chart_data': chart_data,
        'machines': sorted(list(MACHINE_PLANS.keys())),
        'initial_stock': INITIAL_CABLE_STOCK,
        'inward_stock': INWARD_STOCK,
        'downtime_log': serializable_downtime, # Verified logs
        'submitted_downtime_log': serializable_submitted, # Unverified logs for Production Team
        'scrap_log': scrap_log_to_send, # NEW: Include scrap log
        'customer_daily_trend_data': load_db().get('customer_daily_trend_data', {}).get(start_date[:7], []), # NEW: Include detailed customer trend data
        'storage_source': storage_source,
        'applicator_limits': APPLICATOR_LIFE_LIMITS,
        'applicator_usage': get_applicator_usage_summary()
    }
    socketio.emit('update_dashboard', data) 
    
# --- App.py Specific Routes (Scrap Dashboard Features) ---

@app.route('/upload_library', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    if file:
        filepath = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(filepath)
        try:
            if file.filename.endswith('.csv'):
                df = pd.read_csv(filepath)
            else:
                df = pd.read_excel(filepath, engine='openpyxl')
            
            # Handle NaN and Infinity which are not valid JSON
            df = df.replace({np.nan: None}).replace([np.inf, -np.inf], None)
            data_to_send = df.to_dict(orient='records')
            
            # BROADCAST: This updates the "Data Library" on all screens
            socketio.emit('library_update', {'data': data_to_send})
            
            return jsonify({"status": "success", "message": "Library Updated!"})
        except Exception as e:
            print(f"Error processing file: {e}")
            return jsonify({"error": str(e)}), 500

@app.route('/upload_data', methods=['POST'])
def upload_data():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    start_date_str = request.form.get('start_date')
    end_date_str = request.form.get('end_date')
    data_type = request.form.get('data_type')

    if file:
        try:
            global latest_master_data_for_backup
            df = pd.read_excel(file)

            # If dates are provided, filter the dataframe
            if start_date_str and end_date_str:
                date_col = next((col for col in df.columns if 'date' in str(col).lower()), None)
                
                if not date_col:
                    return jsonify({"error": "No 'Date' column found in the Excel file to filter by."}), 400

                df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
                df.dropna(subset=[date_col], inplace=True)
                
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
                
                df = df[(df[date_col] >= start_date) & (df[date_col] <= end_date)]

            # Apply Data Type if specified (MSF or ASSY)
            if data_type in ['MSF', 'ASSY']:
                df['Dept'] = data_type
            elif data_type == 'AUTO':
                # Clear Dept column to ensure client-side library matching runs
                df['Dept'] = None

            # Convert all datetime-like columns to string to prevent JSON serialization errors
            for col in df.select_dtypes(include=['datetime64[ns]']).columns:
                df[col] = df[col].dt.strftime('%Y-%m-%d %H:%M:%S')

            # Handle NaN and Infinity which are not valid JSON
            df = df.replace({np.nan: None}).replace([np.inf, -np.inf], None)
            records = df.to_dict('records')
            
            # MERGE LOGIC: Instead of replacing, append new records to the existing master list.
            # This ensures both MSF and ASSY data remain visible when uploaded separately.
            # IMPROVED DEDUPLICATION: Use a stable identifier to prevent double counting
            def find_key(record, aliases):
                for alias in aliases:
                    cleaned_alias = alias.lower().replace(' ', '').replace('_', '')
                    for key in record.keys():
                        if key is None:
                            continue
                        cleaned_key = str(key).lower().replace(' ', '').replace('_', '')
                        if cleaned_key == cleaned_alias:
                            return key
                return None

            def get_value(record, aliases):
                key = find_key(record, aliases)
                return record.get(key) if key is not None else None

            def get_stable_id(r):
                # Extract core identifying values, ignoring casing and hidden whitespace
                p = str(get_value(r, ['Part_No', 'part_no', 'part no', 'partno', 'fg no', 'fg_no', 'material', 'item no', 'fg_part', 'fgpart', 'fg_part_no']) or '').strip().upper()
                q = str(get_value(r, ['Qty', 'qty', 'quantity', 'count', 'quantity_kg']) or '0').strip()
                d = str(get_value(r, ['Date', 'date', 'scrap date', 'date of scrap', 'transaction date', 'timestamp']) or '').split(' ')[0]
                dept = str(get_value(r, ['Dept', 'dept', 'department', 'unit']) or '').strip().upper()
                shift = str(get_value(r, ['Shift', 'shift_name', 'shift name']) or '').strip().upper()
                scrap_type = str(get_value(r, ['Type_of_Scrap', 'type_of_scrap', 'type of scrap', 'scrap type', 'category', 'cat']) or '').strip().upper()
                ts = str(get_value(r, ['timestamp', 'Timestamp', 'time']) or '').strip()
                reason = str(get_value(r, ['Reason', 'reason', 'scrap reason', 'problem', 'defect', 'remarks', 'reson']) or '').strip().upper()
                stable_id = f"{p}|{q}|{d}|{dept}|{shift}|{scrap_type}|{ts}|{reason}"
                if stable_id == '||||||||':
                    # Fallback to full row content when standard keys are missing entirely
                    return json.dumps({k: v for k, v in sorted(r.items())}, sort_keys=True)
                return stable_id

            existing_ids = {get_stable_id(r) for r in latest_master_data_for_backup}
            
            sanitized_new = sanitize_records_for_storage(records)
            for record in sanitized_new:
                rid = get_stable_id(record)
                if rid not in existing_ids:
                    latest_master_data_for_backup.append(record)
                    existing_ids.add(rid)

            # Persist entire merged dataset to SQL
            conn = get_db_connection()
            if conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM ScrapMasterData")
                for rec in latest_master_data_for_backup:
                    cursor.execute("INSERT INTO ScrapMasterData (record_json) VALUES (?)", json.dumps(rec))
                conn.commit()
                conn.close()

            # Save the uploaded data to a daily backup file
            date_str = datetime.now().strftime('%Y-%m-%d')
            filename = os.path.join(BACKUP_DIR, f'upload_data_{date_str}.json')
            log_activity('App Data Update', {'filename': file.filename, 'date_range': f"{start_date_str} to {end_date_str}" if start_date_str else "All"})
            with open(filename, 'w') as f:
                json.dump(latest_master_data_for_backup, f, indent=4)

            # Broadcast the new data to all clients
            socketio.emit('update_data', {'status': 'success', 'data': latest_master_data_for_backup})
            return jsonify(latest_master_data_for_backup)
        except Exception as e:
            print(f"Error processing file: {e}")
            return jsonify({"error": str(e)}), 500

@app.route('/clear_dashboard_data', methods=['POST'])
def clear_dashboard_data():
    data = request.json
    password = data.get('password')
    if password == SERVER_PASSWORD:
        global latest_master_data_for_backup
        latest_master_data_for_backup = []
        
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM ScrapMasterData")
            conn.commit()
            conn.close()
        
        socketio.emit('update_data', {'status': 'success', 'data': []})
        log_activity('Dashboard Data Cleared', {'user': 'Admin'})
        return jsonify({'status': 'success', 'message': 'All dashboard data has been cleared.'})
    else:
        return jsonify({'status': 'error', 'message': 'Invalid Password'}), 403

@app.route('/get_active_dashboard_data', methods=['GET'])
def get_active_dashboard_data():
    """Returns the currently loaded master data (from memory)."""
    response = jsonify(latest_master_data_for_backup)
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

def sanitize_records_for_storage(records):
    """
    Removes calculated or temporary client-side fields from records 
    before they are saved to the master list or broadcasted.
    Prevents "Over Value" inflation bugs.
    """
    if not isinstance(records, list):
        return records
    
    clean_records = []
    for row in records:
        # Create a copy and remove calculated keys that cause doubling errors
        clean_row = row.copy()
        keys_to_remove = [
            'Total Value', 'Overall Price', 'Amount', 'amount', 
            'Project value', 'ProjectValue', 'Ovarall Price', 'overall price', 
            'Net Value', 'NetValue', 'Gross Value', 'GrsValue', 
            '__libraryUpdated', '__originalValue', '__unitPrice', 
            'total_value', 'total_price', 'ext_price'
        ]
        
        # Aggressive Cleanup: Preserve essential keys only if the row is cluttered (>20 cols)
        if len(row.keys()) > 20:
            # Use patterns that catch spaces and underscores for Part No, Scrap Type, etc.
            patterns = [r'date', r'part', r'qty', r'quantity', r'shift', r'dept', r'type', r'scrap', r'category', r'project', r'value', r'price', r'rate', r'reason', r'reson']
            clean_row = {k: v for k, v in row.items() if any(re.search(p, str(k).lower()) for p in patterns)}

        for k in keys_to_remove:
            clean_row.pop(k, None)
        clean_records.append(clean_row)
    return clean_records

@app.route('/update_master_data', methods=['POST'])
def update_master_data():
    """
    Updates the server's master dataset with new records (e.g. from manual scrap entry).
    Ensures all connected systems see the same enriched data.
    """
    global latest_master_data_for_backup
    try:
        new_records = request.json
        if not isinstance(new_records, list):
            return jsonify({"status": "error", "message": "Expected a list of records"}), 400

        new_records = sanitize_records_for_storage(new_records)

        # Logic to append and deduplicate
        existing_identifiers = {json.dumps(r, sort_keys=True) for r in latest_master_data_for_backup}
        added_count = 0
        
        for record in new_records:
            # Remove temporary client-side flags before saving
            record.pop('__libraryUpdated', None)
            record.pop('__originalValue', None)
            
            identifier = json.dumps(record, sort_keys=True)
            if identifier not in existing_identifiers:
                latest_master_data_for_backup.append(record)
                existing_identifiers.add(identifier)
                added_count += 1
        
        # Sync to SQL
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM ScrapMasterData")
            for rec in latest_master_data_for_backup:
                cursor.execute("INSERT INTO ScrapMasterData (record_json) VALUES (?)", json.dumps(rec))
            conn.commit()
            conn.close()
        
        # Save to current daily backup
        date_str = datetime.now().strftime('%Y-%m-%d')
        filename = os.path.join(BACKUP_DIR, f'upload_data_{date_str}.json')
        with open(filename, 'w') as f:
            json.dump(latest_master_data_for_backup, f, indent=4)

        # Broadcast the update so all dashboards refresh
        socketio.emit('update_data', {'status': 'success', 'data': latest_master_data_for_backup})
        return jsonify({"status": "success", "message": f"Added {added_count} new records to master data."})
    except Exception as e:
        print(f"Error updating master data: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/log_activity', methods=['POST'])
def handle_log_activity():
    data = request.json
    activity_type = data.get('type')
    details = data.get('details', {})
    if activity_type:
        log_activity(activity_type, details)
        return jsonify({'status': 'success', 'message': 'Activity logged'})
    return jsonify({'status': 'error', 'message': 'Missing activity type'}), 400

@app.route('/history/activity')
def get_activity_history():
    return jsonify(load_activity_log())

@app.route('/fetch_backup_data')
def fetch_backup_data():
    start_date_str = request.args.get('start')
    end_date_str = request.args.get('end')
    
    if not start_date_str or not end_date_str:
        return jsonify({"error": "Start and end dates are required"}), 400

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        return jsonify({"error": "Invalid date format. Use YYYY-MM-DD"}), 400

    all_records = []
    if not os.path.exists(BACKUP_DIR):
        return jsonify([])

    # We must check all 'upload_data' backup files, as a file from a later date might contain data for an earlier date.
    for filename in os.listdir(BACKUP_DIR):
        if filename.startswith('upload_data_') and filename.endswith('.json'):
            try:
                with open(os.path.join(BACKUP_DIR, filename), 'r') as f:
                    records_in_file = json.load(f)
                    if not isinstance(records_in_file, list):
                        continue

                    for record in records_in_file:
                        # Find a date key in the record. It could be 'Date', 'DATE', etc.
                        date_key = next((k for k in record if 'date' in k.lower()), None)
                        if not date_key or not record[date_key]:
                            continue
                        
                        try:
                            # The date could be a string 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM:S'
                            record_date_str = str(record[date_key]).split(' ')[0]
                            record_date = datetime.strptime(record_date_str, '%Y-%m-%d').date()
                            
                            if start_date <= record_date <= end_date:
                                all_records.append(record)
                        except (ValueError, TypeError):
                            # Ignore records with invalid date formats
                            continue
            except (IOError, json.JSONDecodeError):
                print(f"Warning: Could not read or parse backup file {filename}")
                continue
    
    # To avoid duplicates if multiple backup files contain the same data, we create a unique set.
    if not all_records:
        return jsonify([])
        
    unique_records_str = {json.dumps(d, sort_keys=True) for d in all_records}
    unique_records = [json.loads(s) for s in unique_records_str]
    
    return jsonify(unique_records)

@app.route('/save_note', methods=['POST'])
def save_note():
    data = request.json
    if not data or 'note' not in data or not data['note'].strip() or 'note_date' not in data:
        return jsonify({'status': 'error', 'message': 'No note content or date provided'}), 400
    
    note_date = data['note_date']
    note_content = data['note']
    notes_file = 'notes.json'
    
    
    all_notes = []
    if os.path.exists(notes_file):
        try:
            with open(notes_file, 'r') as f:
                all_notes = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            all_notes = [] 
            
    new_note = {
        'content': note_content,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'note_date': note_date # Store the date the note was made for
    }
    all_notes.insert(0, new_note) # Add new notes to the top
    
    try:
        with open(notes_file, 'w') as f:
            json.dump(all_notes, f, indent=4)
        log_activity('Note Saved', {'content_preview': note_content[:50] + ('...' if len(note_content) > 50 else '')})
        return jsonify({'status': 'success', 'message': 'Note saved successfully'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/get_notes', methods=['GET'])
def get_notes():
    filter_date_str = request.args.get('date')
    notes_file = 'notes.json'
    if not os.path.exists(notes_file):
        return jsonify([])
    
    with open(notes_file, 'r') as f:
        all_notes = json.load(f)
    
    if filter_date_str:
        filtered_notes = [note for note in all_notes if note.get('note_date') == filter_date_str]
        return jsonify(filtered_notes)
    
    return jsonify(all_notes)

@app.route('/clear_notes', methods=['POST'])
def clear_notes():
    notes_file = 'notes.json'
    data = request.json
    date_to_clear = data.get('date') # Get date from request body

    all_notes = []
    if os.path.exists(notes_file):
        try:
            with open(notes_file, 'r') as f:
                all_notes = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            all_notes = []

    if date_to_clear:
        # Filter out notes for the specified date
        remaining_notes = [note for note in all_notes if note.get('note_date') != date_to_clear]
        message = f'Notes for {date_to_clear} cleared.'
    else:
        # If no date is specified, clear all notes (current behavior)
        remaining_notes = []
        message = 'All notes cleared.'

    try:
        with open(notes_file, 'w') as f:
            json.dump(remaining_notes, f, indent=4)
        return jsonify({'status': 'success', 'message': message})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/save_manual_entry', methods=['POST'])
def save_manual_entry():
    data = request.json
    if not data:
        return jsonify({'status': 'error', 'message': 'No data provided'}), 400
    
    # Filename based on current date
    date_str = datetime.now().strftime('%Y-%m-%d')
    filename = os.path.join(BACKUP_DIR, f'daily_backup_{date_str}.json')
    
    existing_data = []
    if os.path.exists(filename):
        try:
            with open(filename, 'r') as f:
                existing_data = json.load(f)
        except json.JSONDecodeError:
            pass 
            
    existing_data.append(data)
    
    with open(filename, 'w') as f:
        json.dump(existing_data, f, indent=4)
        
    return jsonify({'status': 'success', 'message': 'Data saved for backup'})

@app.route('/list_backups')
def list_backups():
    if not os.path.exists(BACKUP_DIR):
        return jsonify([])
    
    try:
        files = [f for f in os.listdir(BACKUP_DIR) if f.endswith('.json')]
        files.sort(reverse=True) # Show newest first
        return jsonify(files)
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/view_backup/<path:filename>')
def view_backup(filename):
    return send_from_directory(BACKUP_DIR, filename)

@app.route('/clear_backups', methods=['POST'])
def clear_backups():
    if not os.path.exists(BACKUP_DIR):
        return jsonify({'status': 'info', 'message': 'Backup directory does not exist. Nothing to clear.'}), 200
    
    try:
        count = 0
        for filename in os.listdir(BACKUP_DIR):
            if filename.endswith('.json'):
                file_path = os.path.join(BACKUP_DIR, filename)
                os.remove(file_path)
                count += 1
        if count > 0:
            log_activity('Backups Cleared', {'count': count})
        return jsonify({'status': 'success', 'message': f'Successfully cleared {count} backup files.'}), 200
    except Exception as e:
        print(f"Error clearing backups: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/upload_plan', methods=['POST'])
def upload_plan():
    target_machine = request.form.get('target_machine')
    excel_file = request.files.get('plan_sheet')

    if not target_machine or not excel_file:
        return "Error: Missing machine name or file.", 400

    if not excel_file.filename.endswith(('.xlsx', '.xls')):
        return "Error: Invalid file format. Please upload an Excel file (.xlsx or .xls).", 400

    try:
        file_stream = io.BytesIO(excel_file.read())
        df = pd.read_excel(file_stream, sheet_name=0, header=0) 
        df = df.fillna('').astype(str)
        
        plan_data_raw = df.to_dict('records')
        plan_data_processed = []
        for i, item in enumerate(plan_data_raw):
            item['line_id'] = f"{target_machine}_{i+1}" 
            item['status'] = 'pending'
            plan_data_processed.append(item)
        
        # If there's an active plan with pending rows, enqueue this plan instead of replacing
        existing_plan = MACHINE_PLANS.get(target_machine)
        
        storage = get_current_storage_source()
        # Always replace the current plan with the new upload
        # Archive the existing plan if it's not empty
        if existing_plan and len(existing_plan) > 0:
            history = MACHINE_PLAN_HISTORY.setdefault(target_machine, [])
            history.append({'archived_at': datetime.utcnow().isoformat(), 'plan': existing_plan, 'reason': 'Replaced by New Upload'})
            socketio.emit('plan_history_update', {'history': history, 'machineName': target_machine}, room=target_machine)

        MACHINE_PLANS[target_machine] = plan_data_processed
        save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)
        socketio.emit('update_worker_plan', {'plan': plan_data_processed, 'machineName': target_machine}, room=target_machine)
        log_activity('Plan Upload', {'machine': target_machine, 'file': excel_file.filename, 'queued': False, 'action': 'replaced_active', 'storage': storage})
        # Also update machine stats to reflect the storage source
        socketio.emit('update_machine_stats', {'machineName': target_machine, 'storage_source': storage}, room=target_machine)
        # Inform workers about the current queued size (could be zero)
        socketio.emit('queued_plan_count', {'count': len(MACHINE_PLAN_QUEUES.get(target_machine, [])), 'machineName': target_machine}, room=target_machine)

        broadcast_data(datetime.now().strftime('%Y-%m-%d'))
        return f"Success: Plan sheet for {target_machine} uploaded and sent to machine room (replaced active plan).", 200

    except ImportError:
        return "Error processing file: Missing dependency 'openpyxl'. Please install it to enable Excel reading.", 500
    except Exception as e:
        print(f"File processing error: {e}")
        return f"Error processing file: {str(e)}", 500
        
# NEW: Route for uploading detailed customer trend data
@app.route('/upload_customer_daily_trend', methods=['POST'])
def upload_customer_daily_trend():
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400

    month_key = data.get('month_key')
    customer_daily_trend_data = data.get('customer_daily_trend_data')
    aggregated_trend_data = data.get('aggregated_trend_data')

    if not month_key or not customer_daily_trend_data or not aggregated_trend_data:
        return jsonify({"error": "Missing month_key, customer_daily_trend_data, or aggregated_trend_data"}), 400

    try:
        db = load_db()
        if 'customer_daily_trend_data' not in db:
            db['customer_daily_trend_data'] = {}
        db['customer_daily_trend_data'][month_key] = customer_daily_trend_data

        # Update the existing 'trend_data' (monthly customer breakdown)
        if 'trend_data' not in db:
            db['trend_data'] = {}
        db['trend_data'][month_key] = aggregated_trend_data

        save_db(db)
        log_activity('Customer Daily Trend Update', {'month': month_key, 'entries': len(customer_daily_trend_data)})
        
        # Broadcast to update dashboards
        broadcast_data(datetime.now().strftime('%Y-%m-%d'))

        return jsonify({"status": "success", "message": f"Customer daily trend data for {month_key} updated successfully."})
    except Exception as e:
        print(f"Error uploading customer daily trend data: {e}")
        return jsonify({"error": str(e)}), 500
# -------------------------------------
# STOCK UPLOAD ROUTE (UNCHANGED)
# -------------------------------------
@app.route('/upload_stock', methods=['POST'])
def upload_stock():
    global INITIAL_CABLE_STOCK

    if 'stock_sheet' not in request.files:
        return jsonify({'success': False, 'error': 'No file part in the request'}), 400
    
    file = request.files['stock_sheet']
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No selected file'}), 400
    
    if file and file.filename.endswith(('.xlsx', '.xls')):
        try:
            file_stream = io.BytesIO(file.read())
            df = pd.read_excel(file_stream, sheet_name=0, header=0, engine='openpyxl')
            
            df.columns = df.columns.str.strip()
            
            if 'Cable ID' not in df.columns or 'Initial Stock (M)' not in df.columns:
                return jsonify({
                    'success': False, 
                    'error': "Excel file must contain columns named 'Cable ID' and 'Initial Stock (M)'."
                }), 400
            
            new_stock_data = {}
            for index, row in df.iterrows():
                cable_id = str(row['Cable ID']).strip()
                initial_stock_raw = row['Initial Stock (M)']
                
                try:
                    initial_stock = float(initial_stock_raw) 
                except (ValueError, TypeError):
                    initial_stock = 0.0
                
                if cable_id:
                    new_stock_data[cable_id] = initial_stock
            
            INITIAL_CABLE_STOCK = new_stock_data
            save_stock_data(INITIAL_CABLE_STOCK)
            log_activity('Stock Update', {'file': file.filename, 'cables': len(INITIAL_CABLE_STOCK)})

            # Broadcast updated dashboard data immediately
            broadcast_data(datetime.now().strftime('%Y-%m-%d'))

            return jsonify({
                'success': True,
                'message': f"Successfully updated stock for {len(INITIAL_CABLE_STOCK)} cable IDs.",
                'new_stock_data': INITIAL_CABLE_STOCK 
            }), 200

        except ImportError:
            return jsonify({'success': False, 'error': "File processing error: Missing dependency 'openpyxl'. Please install it."}), 500
        except Exception as e:
            print(f"Error processing stock upload: {e}")
            return jsonify({'success': False, 'error': f'File processing error: {str(e)}'}), 500
    else:
        return jsonify({'success': False, 'error': 'Invalid file format. Please upload an .xlsx or .xls file.'}), 400

# -------------------------------------
# NEW: INWARD UPLOAD ROUTE
# -------------------------------------
@app.route('/upload_inward', methods=['POST'])
def upload_inward():
    global INWARD_STOCK

    if 'inward_sheet' not in request.files:
        return jsonify({'success': False, 'error': 'No file part in the request'}), 400
    
    file = request.files['inward_sheet']
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No selected file'}), 400
    
    if file and file.filename.endswith(('.xlsx', '.xls')):
        try:
            file_stream = io.BytesIO(file.read())
            df = pd.read_excel(file_stream, sheet_name=0, header=0, engine='openpyxl')
            
            df.columns = df.columns.str.strip()
            
            # Find column containing 'Inward'
            inward_col = next((col for col in df.columns if 'Inward' in col), None)

            if 'Cable ID' not in df.columns or not inward_col:
                return jsonify({
                    'success': False, 
                    'error': "Excel file must contain columns named 'Cable ID' and 'Inward' (or similar)."
                }), 400
            
            new_inward_data = {}
            for index, row in df.iterrows():
                cable_id = str(row['Cable ID']).strip()
                try:
                    inward_val = float(row[inward_col])
                except (ValueError, TypeError):
                    inward_val = 0.0
                
                if cable_id:
                    new_inward_data[cable_id] = inward_val
            
            INWARD_STOCK = new_inward_data
            save_inward_data(INWARD_STOCK)
            log_activity('Inward Update', {'file': file.filename, 'cables': len(INWARD_STOCK)})

            # Broadcast updated dashboard data immediately
            broadcast_data(datetime.now().strftime('%Y-%m-%d'))

            return jsonify({
                'success': True,
                'message': f"Successfully updated inward stock for {len(INWARD_STOCK)} cable IDs.",
                'new_inward_data': INWARD_STOCK 
            }), 200

        except ImportError:
            return jsonify({'success': False, 'error': "File processing error: Missing dependency 'openpyxl'. Please install it."}), 500
        except Exception as e:
            print(f"Error processing inward upload: {e}")
            return jsonify({'success': False, 'error': f'File processing error: {str(e)}'}), 500
    else:
        return jsonify({'success': False, 'error': 'Invalid file format. Please upload an .xlsx or .xls file.'}), 400

# -------------------------------------
# NEW: CONSUMPTION UPLOAD ROUTE
# -------------------------------------
@app.route('/upload_consumption', methods=['POST'])
def upload_consumption():
    """
    Placeholder route for consumption file upload. 
    Acknowledges receipt and triggers dashboard update.
    (Actual consumption calculation is handled client-side using SUBMISSION_LOG).
    """
    if 'consume_sheet' not in request.files:
        return jsonify({'success': False, 'error': 'No file part in the request'}), 400
    
    file = request.files['consume_sheet']
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No selected file'}), 400

    try:
        # Read file content to discard it (or process it if logic were defined)
        file.read() 
        
        # Trigger a dashboard update to ensure the client-side inventory recalculates
        broadcast_data(datetime.now().strftime('%Y-%m-%d'))

        return jsonify({
            'success': True,
            'message': "Consumption sheet received. Inventory calculation relies on Production Log submissions and Initial Stock data." 
        }), 200

    except Exception as e:
        print(f"Error processing consumption upload: {e}")
        return jsonify({'success': False, 'error': f'File processing error: {str(e)}'}), 500


# -------------------------------------
# EXPORT PRODUCTION DATA FUNCTION (UNCHANGED)
# -------------------------------------
@app.route('/export', methods=['GET'])
def export_data():
    """Exports all stored production data to a CSV file, including terminal data."""
    
    rows = []
    sorted_log = sorted(SUBMISSION_LOG, key=lambda x: x.get('datetime', datetime.min)) 

    for entry in sorted_log:
        if 'datetime' not in entry:
            continue
            
        t1_crimp_height = entry.get('t1_crimp_height_manual') or entry.get('t1_crimp_height_measured')
        t1_insulation_height = entry.get('t1_insulation_height_manual') or entry.get('t1_insulation_height_measured')
        t1_crimp_width = entry.get('t1_crimp_width_manual') or entry.get('t1_crimp_width_measured')
        t1_insulation_width = entry.get('t1_insulation_width_manual') or entry.get('t1_insulation_width_measured')
        t1_pull_force = entry.get('t1_pull_force_manual') or entry.get('t1_pull_force_measured')
        
        t2_crimp_height = entry.get('t2_crimp_height_manual') or entry.get('t2_crimp_height_measured')
        t2_insulation_height = entry.get('t2_insulation_height_manual') or entry.get('t2_insulation_height_measured')
        t2_crimp_width = entry.get('t2_crimp_width_manual') or entry.get('t2_crimp_width_measured')
        t2_insulation_width = entry.get('t2_insulation_width_manual') or entry.get('t2_insulation_width_measured')
        t2_pull_force = entry.get('t2_pull_force_manual') or entry.get('t2_pull_force_measured')


        row = {
            'datetime_obj': entry['datetime'],
            'Shift': entry.get('shift', ''),
            'Worker Name': entry.get('operator_name', ''), 
            'Machine Name': entry.get('machine_name', ''),
            'FG Part Number': entry.get('fg_part_no', ''),
            'Cable Identification': entry.get('cable_id', ''),
            'Produced Qty': entry.get('produced_qty', 0), 
            'Produced Length': entry.get('produced_length', 0.0),
            'QTY PRODUCED HOURS': entry.get('qty_produced_hours', 0.0),
            'T1 Part No': entry.get('t1_terminal_id', ''), 
            'T1 APL NO': entry.get('t1_apl_no', ''),
            'T1 Seal 1': entry.get('t1_seal_1', ''),
            'T1 Crimp H': t1_crimp_height,
            'T1 Insul H': t1_insulation_height,
            'T1 Crimp W': t1_crimp_width,
            'T1 Insul W': t1_insulation_width,
            'T1 Pull F (N)': t1_pull_force,
            'T2 Part No': entry.get('t2_terminal_id', ''), 
            'T2 APL NO': entry.get('t2_apl_no', ''),
            'T2 Seal 2': entry.get('t2_seal_2', ''),
            'T2 Crimp H': t2_crimp_height,
            'T2 Insul H': t2_insulation_height,
            'T2 Crimp W': t2_crimp_width,
            'T2 Insul W': t2_insulation_width,
            'T2 Pull F (N)': t2_pull_force
        }
        rows.append(row)

    if not rows:
        return "No data to export", 204
        
    df = pd.DataFrame(rows)

    if 'datetime_obj' in df.columns:
        df.insert(0, 'Date', df['datetime_obj'].dt.strftime('%Y-%m-%d'))
        df.insert(1, 'Time', df['datetime_obj'].dt.strftime('%H:%M:%S'))
        df = df.drop(columns=['datetime_obj'])

    NEW_FIELD_NAMES = [
        'Date', 'Time', 'Shift', 'Worker Name', 'Machine Name', 
        'FG Part Number', 'Cable Identification', 'Produced Qty', 
        'Produced Length', 'QTY PRODUCED HOURS',
        'T1 Part No', 'T1 APL NO', 'T1 Seal 1', 'T1 Crimp H', 'T1 Insul H', 'T1 Crimp W', 'T1 Insul W', 'T1 Pull F (N)',
        'T2 Part No', 'T2 APL NO', 'T2 Seal 2', 'T2 Crimp H', 'T2 Insul H', 'T2 Crimp W', 'T2 Insul W', 'T2 Pull F (N)'
    ]
    
    final_cols = [col for col in NEW_FIELD_NAMES if col in df.columns]
    df = df[final_cols]
    
    csv_data = df.to_csv(index=False, encoding='utf-8-sig', quoting=csv.QUOTE_ALL)

    response = Response(
        csv_data,
        mimetype="text/csv",
        headers={
            "Content-disposition": "attachment; filename=production_data_export.csv",
            "Cache-Control": "no-cache"
        }
    )
    log_activity('Data Download', {'report': 'production_data_export.csv'})
    return response

def format_hours_to_hms(hours_val):
    """Converts decimal hours (e.g. 1.5) to hh:mm:ss string."""
    try:
        total_seconds = int(float(hours_val) * 3600)
        h = total_seconds // 3600
        m = (total_seconds % 3600) // 60
        s = total_seconds % 60
        return f"{h:02d}:{m:02d}:{s:02d}"
    except:
        return "00:00:00"

# -------------------------------------
# NEW: EXPORT DOWNTIME ROUTE (UPDATED)
# -------------------------------------
@app.route('/export_downtime_all', methods=['GET'])
def export_downtime_all():
    """Exports the entire historical downtime log to a CSV file."""
    global DOWNTIME_LOG
    
    rows = []
    # Sort by start_time
    sorted_log = sorted(DOWNTIME_LOG, key=lambda x: x.get('start_time', datetime.min)) 

    for entry in sorted_log:
        start_dt = entry.get('start_time', datetime.min)
        end_dt = entry.get('end_time', datetime.min)
        
        rows.append({
            'Date': start_dt.strftime('%Y-%m-%d'),
            'Shift': entry.get('shift', ''),
            'Worker Name': entry.get('worker_name', ''), 
            'Machine Name': entry.get('machine_name', ''),
            'FG Part Number': entry.get('fg_part_no', ''),
            'Cable ID': entry.get('cable_id', ''),
            'T1 APL NO': entry.get('t1_apl_no', ''), # ADDED FIELD
            'T2 APL NO': entry.get('t2_apl_no', ''), # ADDED FIELD
            'T1 Seal 1': entry.get('t1_seal_1', ''),
            'T2 Seal 2': entry.get('t2_seal_2', ''),
            'Start Time': start_dt.strftime('%H:%M:%S'),
            'End Time': end_dt.strftime('%H:%M:%S'),
            'Duration (hh:mm:ss)': format_hours_to_hms(entry.get('total_hours', 0)),
            'Reason': entry.get('reason', ''),
            'Solved By': entry.get('solved_by', '')
        })

    if not rows:
        return "No downtime data to export", 204
        
    df = pd.DataFrame(rows)

    NEW_FIELD_NAMES = [
        'Date', 'Start Time', 'End Time', 'Duration (hh:mm:ss)', 'Machine Name', 
        'Shift', 'Worker Name', 'Reason', 'Solved By', 'FG Part Number', 'Cable ID',
        'T1 APL NO', 'T2 APL NO', 'T1 Seal 1', 'T2 Seal 2'
    ]
    
    final_cols = [col for col in NEW_FIELD_NAMES if col in df.columns]
    df = df[final_cols]
    
    csv_data = df.to_csv(index=False, encoding='utf-8-sig', quoting=csv.QUOTE_ALL)

    response = Response(
        csv_data,
        mimetype="text/csv",
        headers={
            "Content-disposition": "attachment; filename=downtime_data_export_all.csv",
            "Cache-Control": "no-cache"
        }
    )
    log_activity('Downtime Log Download', {'report': 'downtime_data_export_all.csv'})
    return response

# --- Scrap Dashboard Data Link ---
@app.route('/receive_production_scrap', methods=['POST'])
def receive_production_scrap():
    try:
        data = request.json
        if not data:
            return jsonify({'status': 'error', 'message': 'No data provided'}), 400

        if not isinstance(data, list):
            data = [data]

        file_path = 'production_scrap.json'
        existing_data = []
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r') as f:
                    existing_data = json.load(f)
            except json.JSONDecodeError:
                existing_data = []

        existing_data.extend(data)

        with open(file_path, 'w') as f:
            json.dump(existing_data, f, indent=4)

        log_activity('Production Scrap Received', {'count': len(data)})
        # Updated emit to include 'data' as expected by index.html
        socketio.emit('production_scrap_alert', {'status': 'new_data', 'data': data, 'count': len(data)})
        return jsonify({'status': 'success', 'message': 'Production scrap data received'})
    except Exception as e:
        print(f"Error receiving production scrap: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/clear_production_scrap', methods=['POST'])
def clear_production_scrap():
    try:
        file_path = 'production_scrap.json'
        if os.path.exists(file_path):
            with open(file_path, 'w') as f:
                json.dump([], f) # Write an empty list to clear the file
        log_activity('Production Scrap Cleared', {'user': 'Dashboard Admin'})
        # Broadcast an update to all dashboards to reflect the cleared data
        socketio.emit('update_dashboard', {'scrap_log': []}) # Send empty scrap log
        return jsonify({'status': 'success', 'message': 'Production scrap data cleared.'})
    except Exception as e:
        print(f"Error clearing production scrap: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/upload_scrap_library', methods=['POST'])
def upload_scrap_library():
    """
    Handles the upload of a scrap data library file from the dashboard.
    Processes the file and broadcasts the data to all connected clients.
    """
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    if file:
        filepath = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(filepath)
        try:
            if file.filename.endswith('.csv'):
                df = pd.read_csv(filepath)
            else:
                df = pd.read_excel(filepath, engine='openpyxl')
            
            # Handle NaN and Infinity which are not valid JSON
            df = df.replace({np.nan: None}).replace([np.inf, -np.inf], None)
            data_to_send = df.to_dict(orient='records')

            # Normalize the uploaded scrap library record format
            normalized_library = [normalize_scrap_library_record(record) for record in data_to_send]

            # Save normalized library to file for persistence
            with open(SCRAP_LIBRARY_FILE, 'w') as f:
                json.dump(normalized_library, f, indent=4)

            log_activity('Scrap Library Update', {'filename': file.filename, 'parts': len(normalized_library)})

            # BROADCAST: This updates the "Scrap Data Library" on all screens
            socketio.emit('scrap_library_update', {'data': normalized_library})
            
            return jsonify({"status": "success", "message": "Scrap Data Library Updated!"})
        except Exception as e:
            print(f"Error processing scrap library file: {e}")
            return jsonify({"error": str(e)}), 500

@app.route('/get_scrap_library', methods=['GET'])
def get_scrap_library():
    data = []
    # Source of Truth: Standardized JSON file system storage
    if os.path.exists(SCRAP_LIBRARY_FILE):
        try:
            with open(SCRAP_LIBRARY_FILE, 'r') as f:
                file_data = json.load(f)
                if file_data:
                    data = file_data
        except Exception as e:
            print(f"Error reading scrap library from JSON: {e}")
            
    return create_library_response(data)

def create_library_response(data):
    response = make_response(json.dumps(data, sort_keys=True))
    response.headers['Content-Type'] = 'application/json'
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

@app.route('/clear_scrap_library', methods=['POST'])
def clear_scrap_library():
    """Wipes the scrap library from JSON fallback."""
    try:
        if os.path.exists(SCRAP_LIBRARY_FILE):
            os.remove(SCRAP_LIBRARY_FILE)
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

    socketio.emit('scrap_library_update', {'data': []})
    return jsonify({"status": "success", "message": "Library wiped successfully from file system."})

@app.route('/update_scrap_prices', methods=['POST'])
def update_scrap_prices():
    try:
        updates = request.json
        if not updates:
            return jsonify({"status": "error", "message": "No data provided"}), 400

        full_library = []
        if os.path.exists(SCRAP_LIBRARY_FILE):
            with open(SCRAP_LIBRARY_FILE, 'r') as f:
                full_library = json.load(f)

        # 2. Update existing or add new entries
        for part_no, price in updates.items():
            found = False
            part_no_upper = str(part_no).strip().upper()
            for item in full_library:
                # Find the Part No key dynamically in the stored JSON
                pk = next((k for k in item if any(x in k.lower() for x in ['part_no', 'part no', 'fg_no', 'material', 'part no'])), None)
                vk = next((k for k in item if any(x in k.lower() for x in ['unit_price', 'unit price', 'value', 'price', 'rate'])), None)

                if pk and str(item[pk]).strip().upper() == part_no_upper:
                    # Remove legacy source keys to ensure a clean standardized object
                    if vk: item.pop(vk, None)
                    if pk: item.pop(pk, None)

                    item['Part_No'] = part_no_upper
                if str(item.get('Part_No', '')).strip().upper() == part_no_upper:
                    item['Unit_Price'] = float(price)
                    found = True
                    break
            if not found:
                full_library.append({"Part_No": part_no_upper, "Unit_Price": float(price)})

        # 3. Overwrite JSON file with updated full library
        with open(SCRAP_LIBRARY_FILE, 'w') as f:
            json.dump(full_library, f, indent=4)

        # 4. Broadcast the full updated library to all clients
        socketio.emit('scrap_library_update', {'data': full_library})
        return jsonify({"status": "success", "message": f"Successfully updated {len(updates)} prices in file system."})
    except Exception as e:
        print(f"Error updating scrap prices: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/get_production_scrap', methods=['GET'])
def get_production_scrap():
    file_path = 'production_scrap.json'
    if not os.path.exists(file_path):
        return jsonify([])
    with open(file_path, 'r') as f:
        response = jsonify(json.load(f))
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response

# --- Machine List Management ---
MACHINE_LIST_FILE = 'machine_list.json'

def load_machine_list():
    """Loads the machine list from JSON file."""
    if os.path.exists(MACHINE_LIST_FILE):
        try:
            with open(MACHINE_LIST_FILE, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print(f"Warning: {MACHINE_LIST_FILE} is corrupted. Using default.")
    return ["AUM-002", "AUM-003", "AUM-009", "AUM-001", "AUM-010", "AUM-005", "AUM-011", "AUM-012", "AUM-013", "AUM-014"]

def save_machine_list(machines):
    """Saves the machine list to JSON file."""
    with open(MACHINE_LIST_FILE, 'w') as f:
        json.dump(machines, f, indent=4)

@app.route('/get_machine_list', methods=['GET'])
def get_machine_list():
    """Returns the current machine list."""
    return jsonify(load_machine_list())

@app.route('/update_machine_list', methods=['POST'])
def update_machine_list():
    """Updates the machine list."""
    try:
        data = request.json
        machines = data.get('machines', [])
        if not isinstance(machines, list):
            return jsonify({'status': 'error', 'message': 'Invalid data format'}), 400
        save_machine_list(machines)
        return jsonify({'status': 'success', 'message': 'Machine list updated'})
    except Exception as e:
        print(f"Error updating machine list: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

# --- Maintenance Dashboard Integration Routes ---
RECEIVED_DOWNTIME_FILE = 'received_downtime.json'

@app.route('/receive_downtime_records', methods=['POST'])
def receive_downtime_records():
    try:
        data = request.json
        if not data:
            return jsonify({'status': 'error', 'message': 'No data provided'}), 400
        
        # Ensure data is a list, even if a single record is sent
        if not isinstance(data, list):
            data = [data]
            
        # Mark these records as sent to maintenance instead of removing them
        global SUBMITTED_DOWNTIME_LOG
        for item in data:
            ts = item.get('start_time')
            if isinstance(ts, str):
                try: ts = datetime.fromisoformat(ts)
                except: pass

            # Update the status in SUBMITTED_DOWNTIME_LOG instead of removing
            for s in SUBMITTED_DOWNTIME_LOG:
                if (s.get('machine_name') == item.get('machine_name') and
                    (s.get('start_time').isoformat() if isinstance(s.get('start_time'), datetime) else s.get('start_time')) ==
                    (ts.isoformat() if isinstance(ts, datetime) else ts)):
                    s['sent_to_maintenance'] = True
                    s['sent_at'] = datetime.now().isoformat()
                    break

        save_submitted_downtime(SUBMITTED_DOWNTIME_LOG)

        # Add status and timestamp
        for item in data:
            item['status'] = 'pending'
            item['received_at'] = datetime.now().isoformat()

        existing_data = []
        if os.path.exists(RECEIVED_DOWNTIME_FILE):
            try:
                with open(RECEIVED_DOWNTIME_FILE, 'r') as f:
                    existing_data = json.load(f)
            except json.JSONDecodeError:
                pass
        
        existing_data.extend(data)
        
        with open(RECEIVED_DOWNTIME_FILE, 'w') as f:
            json.dump(existing_data, f, indent=4)
            
        # Notify maintenance dashboard
        socketio.emit('downtime_records_alert', {'count': len(existing_data)})
        broadcast_data() # Update Production Team view
        
        return jsonify({'status': 'success', 'message': 'Downtime records received'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/upload_assy_downtime', methods=['POST'])
def upload_assy_downtime():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    
    try:
        df = pd.read_excel(file)
        # Normalize headers
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')
        
        records = []
        for _, row in df.iterrows():
            # Extract fields with fallbacks
            machine = row.get('machine') or row.get('machine_name') or 'Unknown'
            line = row.get('line') or row.get('line_name')
            t1_apl_no = row.get('t1_apl_no')
            t2_apl_no = row.get('t2_apl_no')
            reason = row.get('reason') or row.get('downtime_reason') or 'Unspecified'
            
            start_time_val = row.get('start_time') or row.get('start')
            end_time_val = row.get('end_time') or row.get('end')
            
            total_hours = 0.0
            start_dt = pd.to_datetime(start_time_val, errors='coerce') if pd.notnull(start_time_val) else None
            end_dt = pd.to_datetime(end_time_val, errors='coerce') if pd.notnull(end_time_val) else None

            # Calculate Duration
            if pd.notnull(start_dt) and pd.notnull(end_dt):
                diff = end_dt - start_dt
                total_hours = diff.total_seconds() / 3600.0
            elif row.get('duration') or row.get('hours') or row.get('total_hours'):
                 try: total_hours = float(row.get('duration') or row.get('hours') or row.get('total_hours'))
                 except: pass

            record = {
                'machine_name': machine, 'line': line, 'reason': reason,
                'start_time': start_dt.isoformat() if pd.notnull(start_dt) else datetime.now().isoformat(),
                'end_time': end_dt.isoformat() if pd.notnull(end_dt) else None,
                'total_hours': round(total_hours, 2),
                'source_type': 'ASSY Excel Upload', 'status': 'pending',
                't1_apl_no': t1_apl_no,
                't2_apl_no': t2_apl_no
            }
            records.append(record)
            
        return receive_downtime_records_internal(records, source_type='assy')

    except Exception as e:
        print(f"Error processing ASSY downtime upload: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/upload_msf_downtime', methods=['POST'])
def upload_msf_downtime():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
    
    try:
        df = pd.read_excel(file)
        # Normalize headers
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')
        
        records = []
        for _, row in df.iterrows():
            # Extract fields with fallbacks
            machine = row.get('machine') or row.get('machine_name') or 'Unknown'
            line = row.get('line') or row.get('line_name')
            t1_apl_no = row.get('t1_apl_no')
            t2_apl_no = row.get('t2_apl_no')
            reason = row.get('reason') or row.get('downtime_reason') or 'Unspecified'
            
            start_time_val = row.get('start_time') or row.get('start')
            end_time_val = row.get('end_time') or row.get('end')
            
            total_hours = 0.0
            start_dt = pd.to_datetime(start_time_val, errors='coerce') if pd.notnull(start_time_val) else None
            end_dt = pd.to_datetime(end_time_val, errors='coerce') if pd.notnull(end_time_val) else None

            # Calculate Duration
            if pd.notnull(start_dt) and pd.notnull(end_dt):
                diff = end_dt - start_dt
                total_hours = diff.total_seconds() / 3600.0
            elif row.get('duration') or row.get('hours') or row.get('total_hours'):
                 try: total_hours = float(row.get('duration') or row.get('hours') or row.get('total_hours'))
                 except: pass

            record = {
                'machine_name': machine, 'line': line, 'reason': reason,
                'start_time': start_dt.isoformat() if pd.notnull(start_dt) else datetime.now().isoformat(),
                'end_time': end_dt.isoformat() if pd.notnull(end_dt) else None,
                'total_hours': round(total_hours, 2),
                'source_type': 'Excel Upload', 'status': 'pending',
                't1_apl_no': t1_apl_no,
                't2_apl_no': t2_apl_no
            }
            records.append(record)
            
        # Save to file via existing logic
        return receive_downtime_records_internal(records, source_type='msf')

    except Exception as e:
        print(f"Error processing MSF downtime upload: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/upload_applicator_life_limits', methods=['POST'])
def upload_applicator_life_limits():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    try:
        df = pd.read_excel(file)
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')

        limits = {}
        for _, row in df.iterrows():
            appl_no = row.get('applicator_no') or row.get('applicator') or row.get('applicator no')
            if pd.isna(appl_no) or not str(appl_no).strip():
                continue

            life_count = (
                row.get('applicator_life_count') or row.get('life_count') or
                row.get('life_limit') or row.get('usage_limit') or row.get('max_uses')
            )
            if pd.isna(life_count):
                continue

            try:
                life_count = int(float(life_count))
            except Exception:
                continue

            normalized = str(appl_no).strip().upper()
            if normalized:
                limits[normalized] = life_count

        if not limits:
            return jsonify({"error": "No valid applicator life entries found."}), 400

        save_applicator_life_limits(limits)
        global APPLICATOR_LIFE_LIMITS
        APPLICATOR_LIFE_LIMITS = limits

        broadcast_data()
        return jsonify({"status": "success", "message": f"Saved {len(limits)} applicator life limits."})
    except Exception as e:
        print(f"Error processing applicator life limits upload: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/get_applicator_life_limits', methods=['GET'])
def get_applicator_life_limits():
    return jsonify(APPLICATOR_LIFE_LIMITS)


def receive_downtime_records_internal(data, source_type='msf'):
    """Internal helper to save downtime records to file."""
    try:
        existing_data = []
        if os.path.exists(RECEIVED_DOWNTIME_FILE):
            try:
                with open(RECEIVED_DOWNTIME_FILE, 'r') as f:
                    existing_data = json.load(f)
            except: pass
        
        existing_data.extend(data)
        
        with open(RECEIVED_DOWNTIME_FILE, 'w') as f:
            json.dump(existing_data, f, indent=4)
            
        if source_type == 'assy':
            socketio.emit('assy_downtime_records_alert', {'count': len(existing_data)})
        else:
            socketio.emit('downtime_records_alert', {'count': len(existing_data)})

        return jsonify({'status': 'success', 'message': f'Successfully uploaded and calculated {len(data)} records.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/get_production_logs', methods=['GET'])
def get_production_logs():
    """Returns all production submissions for maintenance analysis."""
    logs = load_production_log()
    # Handle datetime serialization for JSON
    for entry in logs:
        if 'datetime' in entry and isinstance(entry['datetime'], (datetime, date)):
            entry['datetime'] = entry['datetime'].isoformat()
    return jsonify(logs)

@app.route('/get_all_downtime', methods=['GET'])
def get_all_downtime():
    # Convert datetime objects to ISO strings for JSON serialization
    serializable = []
    for entry in DOWNTIME_LOG:
        d = entry.copy()
        if isinstance(d.get('start_time'), (datetime, date)): d['start_time'] = d['start_time'].isoformat()
        if isinstance(d.get('end_time'), (datetime, date)): d['end_time'] = d['end_time'].isoformat()
        serializable.append(d)
    return jsonify(serializable)

@app.route('/get_received_downtime', methods=['GET'])
def get_received_downtime():
    if os.path.exists(RECEIVED_DOWNTIME_FILE):
        try:
            with open(RECEIVED_DOWNTIME_FILE, 'r') as f:
                return jsonify(json.load(f))
        except:
            return jsonify([])
    return jsonify([])

@app.route('/merge_received_downtime', methods=['POST'])
def merge_received_downtime():
    global DOWNTIME_LOG
    try:
        if os.path.exists(RECEIVED_DOWNTIME_FILE):
            with open(RECEIVED_DOWNTIME_FILE, 'r') as f:
                received = json.load(f)
            
            count = 0
            for item in received:
                # Process dates if they are strings
                if 'start_time' in item and isinstance(item['start_time'], str):
                    try: item['start_time'] = datetime.fromisoformat(item['start_time'])
                    except: pass
                if 'end_time' in item and isinstance(item['end_time'], str):
                    try: item['end_time'] = datetime.fromisoformat(item['end_time'])
                    except: pass
                DOWNTIME_LOG.append(item)
                count += 1
            
            save_downtime_data(DOWNTIME_LOG)
            # Clear received file
            with open(RECEIVED_DOWNTIME_FILE, 'w') as f:
                json.dump([], f)
                
            # Notify dashboards
            broadcast_data(datetime.now().strftime('%Y-%m-%d'))
            socketio.emit('downtime_records_alert', {'count': 0})
            
            return jsonify({'status': 'success', 'message': f'{count} records merged.'})
        return jsonify({'status': 'success', 'message': 'No records found.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# --- Production Dashboard API Routes (from server2.py) ---

@app.route('/')
def index():
    return redirect(url_for('dashboard'))

@app.route('/request_password_change', methods=['POST'])
def request_password_change():
    data = request.json
    user_id = data.get('user_id')
    new_password = data.get('new_password')
    req_type = data.get('type') # 'forgot' or 'change'
    
    if not user_id or not new_password:
        return jsonify({"status": "error", "message": "Missing fields"}), 400
        
    if user_id not in USER_DB:
        return jsonify({"status": "error", "message": "User ID not found in system"}), 404

    request_entry = {
        "id": int(time.time() * 1000),
        "user_id": user_id,
        "new_password": new_password,
        "type": req_type,
        "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    PENDING_PASSWORD_REQUESTS.append(request_entry)

    # Immediate broadcast to notify admins of a new request
    socketio.emit('new_password_request_arrival', {'user_id': user_id})

    return jsonify({"status": "success", "message": "Request submitted to Admin for approval."})

@app.route('/dashboard')
def dashboard():
    return render_template_string(load_html_file('dashboard.html'))

@app.route('/scrapdashboard')
def scrap_dashboard():
    return render_template_string(load_html_file('scrap.html'))

@app.route('/worker')
def worker():
    return render_template_string(load_html_file('worker.html'))

@app.route('/production_dashboard')
def production_dashboard():
    return render_template_string(load_html_file('production.html'))

@app.route('/maintenance')
def maintenance():
    return render_template_string(load_html_file('maintanance.html'))

@app.route('/maintanance.html')
def maintenance_html_fallback():
    """Redirect direct file requests to the proper route."""
    return redirect(url_for('maintenance'))

@app.route('/server_control', methods=['GET', 'POST'])
def server_control():
    return render_template_string(load_html_file('server_control.html'))

@app.route('/sw.js')
def serve_sw():
    return send_from_directory('.', 'sw.js', mimetype='application/javascript')

@app.route('/manifest.json')
def serve_manifest():
    return send_from_directory('.', 'manifest.json', mimetype='application/manifest+json')

@app.route('/icons/<path:filename>')
def serve_icons(filename):
    return send_from_directory('icons', filename)

@app.route('/style.css')
def serve_style():
    return send_from_directory('.', 'style.css')

@app.route('/script.js')
def serve_script():
    return send_from_directory('.', 'script.js')

@app.route('/data/<date_key>', methods=['GET'])
def get_daily_data(date_key):
    db = load_db()
    conn = get_db_connection()
    is_sql = conn is not None
    if conn: conn.close()

    data = db.get('daily_data', {}).get(date_key, {})
    data['storage_source'] = "SQL Server" if is_sql else "JSON Fallback"
    return jsonify(data)

@app.route('/trend/<month_key>', methods=['GET'])
def get_trend_data(month_key):
    db = load_db()
    data = db.get('trend_data', {}).get(month_key, [])
    return jsonify(data)

@app.route('/get_customer_daily_trend_data/<month_key>', methods=['GET'])
def get_customer_daily_trend_data(month_key):
    db = load_db()
    data = db.get('customer_daily_trend_data', {}).get(month_key, [])
    return jsonify(data)

@app.route('/trend_chart_data', methods=['GET'])
def get_trend_chart_data():
    db = load_db()
    data = db.get('trend_chart_data', [])
    return jsonify(data)

@app.route('/backups', methods=['GET'])
def get_backups():
    if not os.path.exists(BACKUP_DIR):
        return jsonify([])
    files = [f for f in os.listdir(BACKUP_DIR) if f.endswith('.json')]
    files.sort(reverse=True) # Newest first
    return jsonify(files)

@app.route('/restore/<filename>', methods=['POST'])
def restore_backup(filename):
    backup_path = os.path.join(BACKUP_DIR, filename)
    
    if not os.path.exists(backup_path):
        return jsonify({'status': 'error', 'message': 'Backup file not found'}), 404
    
    try:
        with open(backup_path, 'r') as f_src:
            data = json.load(f_src)
        save_db(data) # This overwrites DB_FILE
        log_activity('Backup Restored', {'file': filename})
        return jsonify({'status': 'success', 'message': f'Restored from {filename}'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/data/<date_key>', methods=['PUT'])
def update_daily_data(date_key):
    try:
        payload = request.get_json()
        if not payload:
            return jsonify({'status': 'error', 'message': 'No data provided'}), 400

        db = load_db()
        
        if 'daily' in payload:
            if 'daily_data' not in db: db['daily_data'] = {}
            db['daily_data'][date_key] = payload['daily']
            
            daily_vals = payload['daily'].get('daily_values', {})
            breakdown = payload['daily'].get('breakdown_time', {})
            cuts = payload['daily'].get('cuts_averages', {})
            shift_breakdown = payload['daily'].get('shift_breakdown', {})
            monthly_totals = payload['daily'].get('monthly_totals', {})
            head_count = payload['daily'].get('head_count', {})
            
            new_trend_point = { 
                "date": date_key, 
                "lv_production_value": daily_vals.get('lv_production_value', 0), 
                "produced_qty_daily": daily_vals.get('produced_qty_daily', 0),
                "input_man_hours_msf": daily_vals.get('input_man_hours_msf', 0),
                "input_man_hours_assy": daily_vals.get('input_man_hours_assy', 0),
                "output_man_hours_msf": daily_vals.get('output_man_hours_msf', 0),
                "output_man_hours_assy": daily_vals.get('output_man_hours_assy', 0),
                "auto_crimp_output": monthly_totals.get('auto_crimp_output', 0), 
                "semi_crimp_output": monthly_totals.get('semi_crimp_output', 0), 
                "soldering_output": monthly_totals.get('soldering_output', 0), 
                "production_value_month": monthly_totals.get('production_value_month', 0), 
                "msf_p2": breakdown.get('m_total_msf_p2', 0), "msf_p7": breakdown.get('m_total_msf_p7', 0), 
                "assembly_p2": breakdown.get('m_total_assembly_p2', 0), "assembly_p7": breakdown.get('m_total_assembly_p7', 0), 
                "msf_p2_daily": breakdown.get('msf_plant_2', 0), "msf_p7_daily": breakdown.get('msf_plant_7', 0), 
                "assembly_p2_daily": breakdown.get('assembly_plant_2', 0), "assembly_p7_daily": breakdown.get('assembly_plant_7', 0), 
                "auto_crimp_avg": cuts.get('auto_crimp_average', 0), "semi_crimp_avg": cuts.get('semi_crimp_average', 0), "soldering_avg": cuts.get('soldering_average', 0), 
                "auto_crimp_a": shift_breakdown.get('auto_crimp', {}).get('shift_a', 0),
                "auto_crimp_b": shift_breakdown.get('auto_crimp', {}).get('shift_b', 0),
                "auto_crimp_c": shift_breakdown.get('auto_crimp', {}).get('shift_c', 0),
                "semi_crimp_a": shift_breakdown.get('semi_crimp', {}).get('shift_a', 0),
                "semi_crimp_b": shift_breakdown.get('semi_crimp', {}).get('shift_b', 0),
                "semi_crimp_c": shift_breakdown.get('semi_crimp', {}).get('shift_c', 0),
                "soldering_a": shift_breakdown.get('soldering', {}).get('shift_a', 0),
                "soldering_b": shift_breakdown.get('soldering', {}).get('shift_b', 0),
                "soldering_c": shift_breakdown.get('soldering', {}).get('shift_c', 0),
                "productivity_value": daily_vals.get('productivity_value', 0), "schedule_average": daily_vals.get('schedule_average', 0), 
                "head_count_p2": head_count.get('plant_2', 0), "head_count_p7": head_count.get('plant_7', 0) 
            }
            
            trend_chart_data = db.get('trend_chart_data', [])
            existing_idx = next((i for i, item in enumerate(trend_chart_data) if item.get('date') == date_key), -1)
            
            if existing_idx > -1:
                trend_chart_data[existing_idx] = new_trend_point
            else:
                trend_chart_data.append(new_trend_point)
                trend_chart_data.sort(key=lambda x: x.get('date', ''))
            
            db['trend_chart_data'] = trend_chart_data
            save_db(db)
            return jsonify({'status': 'success', 'message': f'Data for {date_key} saved.'})
        return jsonify({'status': 'error', 'message': 'Invalid payload structure'}), 400
    except Exception as e:
        print(f"Error processing PUT to /data/{date_key}: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/trend/bulk_update/<month_key>', methods=['PUT'])
def update_trend_bulk(month_key):
    try:
        payload = request.get_json()
        db = load_db()
        if 'trend_data' in payload:
            if 'trend_data' not in db: db['trend_data'] = {}
            db['trend_data'][month_key] = payload['trend_data']
            save_db(db)
            return jsonify({'status': 'success', 'message': f'Trend data for {month_key} saved.'})
        return jsonify({'status': 'error', 'message': 'Invalid payload structure'}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/trend_chart_data/bulk_update', methods=['PUT'])
def update_trend_chart_bulk():
    try:
        payload = request.get_json()
        db = load_db()
        if 'trend_data' in payload:
            sorted_data = sorted(payload['trend_data'], key=lambda x: x.get('date', ''))
            db['trend_chart_data'] = sorted_data
            save_db(db)
            return jsonify({'status': 'success', 'message': f'Trend chart data updated.'})
        return jsonify({'status': 'error', 'message': 'Invalid payload structure'}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# --- Socket.IO Event Handlers ---

def calculate_machine_stats(machine_name):
    """Calculates total production quantity and downtime hours for a machine for the current day."""
    today = datetime.now().date()
    machine_name_upper = machine_name.upper()
    
    # Initialize stats for all shifts
    stats = {
        'A': {'qty': 0, 'downtime': 0.0},
        'B': {'qty': 0, 'downtime': 0.0},
        'C': {'qty': 0, 'downtime': 0.0},
        'total': {'qty': 0, 'downtime': 0.0}
    }
    
    # NEW: Include records in the 'received' inbox limbo state so stats don't drop when sent to maintenance
    limbo_logs = []
    if os.path.exists(RECEIVED_DOWNTIME_FILE):
        try:
            with open(RECEIVED_DOWNTIME_FILE, 'r') as f:
                limbo_logs = json.load(f)
        except: pass

    for entry in SUBMISSION_LOG:
        if str(entry.get('machine_name', '')).upper() == machine_name_upper:
            entry_dt = entry.get('datetime')
            if entry_dt and entry_dt.date() == today:
                shift = entry.get('shift', '').upper()
                try:
                    qty = int(entry.get('produced_qty', 0))
                    if shift in stats:
                        stats[shift]['qty'] += qty
                    stats['total']['qty'] += qty
                except (ValueError, TypeError):
                    pass

    # Combine all potential downtime sources
    all_downs = DOWNTIME_LOG + SUBMITTED_DOWNTIME_LOG
    for item in limbo_logs:
        d = item.copy()
        if d.get('start_time') and isinstance(d['start_time'], str):
            try: d['start_time'] = datetime.fromisoformat(d['start_time'])
            except: pass
        all_downs.append(d)

    for entry in all_downs:
        if str(entry.get('machine_name', '')).upper() == machine_name_upper:
            st = entry.get('start_time')
            if st and st.date() == today:
                shift = entry.get('shift', '').upper()
                try:
                    dt = float(entry.get('total_hours', 0.0))
                    if shift in stats:
                        stats[shift]['downtime'] += dt
                    stats['total']['downtime'] += dt
                except (ValueError, TypeError):
                    pass
    
    return stats

@socketio.on('request_machine_stats')
def handle_request_machine_stats(data):
    """Responds to a client's request for updated machine statistics."""
    machine_name = data.get('machineName')
    if machine_name:
        stats = calculate_machine_stats(machine_name)
        stats['storage_source'] = get_current_storage_source() # Add storage_source here
        socketio.emit('update_machine_stats', stats, room=request.sid) # Emit back to the requesting client only


@socketio.on('submit_output')
def handle_submit_output(data):
    if not SERVER_ACTIVE:
        socketio.emit('submission_success', {'success': False, 'reason': 'Server operations are currently stopped by Admin.'}, room=request.sid)
        return

    try:
        data['datetime'] = datetime.strptime(f"{data['entry_date']} {data['entry_time']}", "%Y-%m-%d %H:%M") 
        
        # Deduplication/Replacement: Check for existing record with same machine and timestamp
        target_dt = data['datetime']
        existing_idx = -1
        for i, entry in enumerate(SUBMISSION_LOG):
            if entry.get('machine_name') == data.get('machine_name') and entry.get('datetime') == target_dt:
                existing_idx = i
                break
        
        if existing_idx > -1: SUBMISSION_LOG[existing_idx] = data
        else: SUBMISSION_LOG.append(data)
        
        save_production_log(SUBMISSION_LOG)

        # Verification flag
        storage = get_current_storage_source()

        log_activity('Production Submitted', {'machine': data.get('machine_name'), 'part': data.get('fg_part_no'), 'qty': data.get('produced_qty')})
        broadcast_data(data['datetime'].strftime('%Y-%m-%d')) 
        
        # Update stats for the machine
        stats = calculate_machine_stats(data['machine_name'])
        # Add storage source to the stats payload
        stats['storage_source'] = storage
        socketio.emit('update_machine_stats', stats, room=data['machine_name'])
        
        socketio.emit('submission_success', {'success': True, 'storage': storage}, room=request.sid)

    except KeyError as e:
        print(f"Error processing submission: {e}")
        socketio.emit('submission_success', {'success': False, 'reason': f"Missing data field: {e}"}, room=request.sid)
    except ValueError as e:
        print(f"Date/Time format error or invalid number: {e}")
        socketio.emit('submission_success', {'success': False, 'reason': f"Invalid data format: {e}"}, room=request.sid)

# -------------------------------------
# NEW: SocketIO handler for Downtime Submission (UPDATED)
# -------------------------------------
@socketio.on('submit_downtime')
def handle_submit_downtime(data):
    if not SERVER_ACTIVE:
        socketio.emit('downtime_submission_success', {'success': False, 'reason': 'Server operations are currently stopped by Admin.'}, room=request.sid)
        return

    global SUBMITTED_DOWNTIME_LOG
    try:
        # CORRECTION: Changed keys from 'start_time_iso' and 'end_time_iso'
        # to the simpler 'start_time' and 'end_time'.
        start_time = datetime.fromisoformat(data['start_time'])
        end_time = datetime.fromisoformat(data['end_time'])
        
        # Calculate total hours
        time_difference = end_time - start_time
        total_hours = time_difference.total_seconds() / 3600
        
        # Determine if this is a "Setting" entry (which might still be auto-received depending on business rules, 
        # but for now we follow the 'Submit to Unverified' rule for consistency).
        is_setting = data.get('reason', '').strip().lower() == 'setting'
        
        downtime_entry = {
            'start_time': start_time,
            'end_time': end_time,
            'total_hours': total_hours,
            'worker_name': data.get('operator_name') or data.get('worker_name', 'N/A'),
            'shift': data.get('shift', 'N/A'),
            'machine_name': data.get('machine_name', 'N/A'),
            'fg_part_no': data.get('fg_part_no', 'N/A'),
            'cable_id': data.get('cable_id', 'N/A'),
            'reason': data.get('reason', 'No Reason Provided'),
            't1_terminal_id': data.get('t1_terminal_id', 'N/A'),
            't2_terminal_id': data.get('t2_terminal_id', 'N/A'),
            't1_seal_1': data.get('t1_seal_1', 'N/A'),
            't2_seal_2': data.get('t2_seal_2', 'N/A'),
            # ADDED NEW FIELDS
            't1_apl_no': data.get('t1_apl_no', 'N/A'),
            't2_apl_no': data.get('t2_apl_no', 'N/A'),
            't1_terminal_id': data.get('t1_terminal_id', 'N/A'),
            't2_terminal_id': data.get('t2_terminal_id', 'N/A'),
            't1_seal_1': data.get('t1_seal_1', 'N/A'),
            't2_seal_2': data.get('t2_seal_2', 'N/A'),
            'solved_by': data.get('solved_by', 'N/A'),
        }
        
        # FLOW LOGIC: 
        storage = get_current_storage_source()
        # If it's a 'Setting' record, we add it to the verified log immediately to allow real-time reporting.
        # Otherwise, it goes to the unverified 'Submitted' log.
        if is_setting:
            downtime_entry['status'] = 'verified'
            DOWNTIME_LOG.append(downtime_entry)
            save_downtime_data(DOWNTIME_LOG)
            storage = "SQL Server (Auto-Verified Setting)"
        else: # This is for the success message, not the actual storage source
            # Deduplication logic applied to SUBMITTED_DOWNTIME_LOG
            existing_idx = -1
            target_start_iso = start_time.isoformat()
            for i, entry in enumerate(SUBMITTED_DOWNTIME_LOG):
                e_start = entry.get('start_time')
                if isinstance(e_start, datetime): e_start = e_start.isoformat()
                if (entry.get('machine_name') == downtime_entry.get('machine_name') and e_start == target_start_iso):
                    existing_idx = i
                    break
            
            if existing_idx > -1: SUBMITTED_DOWNTIME_LOG[existing_idx] = downtime_entry
            else: SUBMITTED_DOWNTIME_LOG.append(downtime_entry)
            save_submitted_downtime(SUBMITTED_DOWNTIME_LOG)
            storage = "PENDING (Worker Submission)" # This is the message, not the actual storage source

        log_activity('Downtime Logged', {'machine': data.get('machine_name'), 'reason': data.get('reason'), 'hours': round(total_hours, 2)})
        broadcast_data(start_time.strftime('%Y-%m-%d')) # Broadcast data for the relevant day
        
        # Update stats for the machine
        stats = calculate_machine_stats(data.get('machine_name'))
        # Add storage source to the stats payload
        stats['storage_source'] = get_current_storage_source()
        socketio.emit('update_machine_stats', stats, room=data.get('machine_name'))
        
        socketio.emit('downtime_submission_success', {'success': True, 'total_hours': total_hours, 'storage': storage}, room=request.sid)

    except KeyError as e:
        # Updated error message to guide debugging
        print(f"Error processing downtime submission (KeyError): {e}. Check that the client (worker.html) sends all required keys.")
        socketio.emit('downtime_submission_success', {'success': False, 'reason': f"Missing data field. Error: {e}"}, room=request.sid)
    except ValueError as e:
        print(f"Date/Time format error or invalid number (ValueError): {e}")
        socketio.emit('downtime_submission_success', {'success': False, 'reason': f"Invalid data format: {e}"}, room=request.sid)
    except Exception as e:
        print(f"General error processing downtime submission: {e}")
        socketio.emit('downtime_submission_success', {'success': False, 'reason': f"Server error: {e}"}, room=request.sid)

    # --- NEW: SCRAP MATERIAL HANDLING ---
@socketio.on('submit_scrap_data')
def handle_scrap_submission(data):
    if not SERVER_ACTIVE or not isinstance(data, dict):
        return {'status': 'error', 'message': 'Server inactive or invalid payload.'}

    # Receives scrap data from Worker and broadcasts it to the Dashboard.
    # Preserves incoming timestamp for resends, otherwise sets new one
    if not data.get('timestamp'):
        data['timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    data.setdefault('machine', '')
    data.setdefault('fg_part', '')
    data.setdefault('cable_id', '')
    data.setdefault('component_type', 'CABLE')
    data.setdefault('cable_qty', 0)
    data.setdefault('t1_id', '')
    data.setdefault('t1_qty', 0)
    data.setdefault('t2_id', '')
    data.setdefault('t2_qty', 0)
    data.setdefault('batch', '')
    data.setdefault('total_meters', 0)
    data.setdefault('reason', '')
    data.setdefault('operator_name', '')
    data.setdefault('shift', '')

    # Deduplication/Replacement logic for Scrap
    existing_idx = -1
    for i, entry in enumerate(SCRAP_LOG):
        if (entry.get('machine') == data.get('machine') and 
            entry.get('timestamp') == data.get('timestamp')):
            existing_idx = i
            break
            
    if existing_idx > -1: SCRAP_LOG[existing_idx] = data
    else: SCRAP_LOG.append(data)
    
    save_scrap_log(SCRAP_LOG)
    log_activity('Scrap Submitted', {'machine': data.get('machine'), 'meters': data.get('total_meters'), 'reason': data.get('reason')})
    print(f"Scrap Received from {data.get('machine')}: {data.get('total_meters')} meters")

    broadcast_data(datetime.now().strftime('%Y-%m-%d'))
    socketio.emit('submit_scrap_data', data)

    return {'status': 'success'}

@socketio.on('request_scrap_history')
def handle_scrap_history_request():
    """Sends all recorded scrap to the requester (Dashboard) on startup."""
    socketio.emit('initial_scrap_data', SCRAP_LOG, room=request.sid)

@socketio.on('join_machine_room')
def handle_join_machine_room(data):
    machine_name = data.get('machineName')

    if not machine_name:
        socketio.emit('join_confirm', {'success': False, 'reason': 'Missing machine name.'}, room=request.sid)
        return

    # Check if machine is already connected by another client
    for sid, name in SID_TO_MACHINE.items():
        if name == machine_name and sid != request.sid:
            socketio.emit('join_confirm', {'success': False, 'reason': f'Machine {machine_name} is already connected.'}, room=request.sid)
            return

    SID_TO_MACHINE[request.sid] = machine_name
    MACHINE_LIVE_STATUS[machine_name] = {
        'status': 'RUNNING', 
        'reason': '', 
        'timestamp': datetime.now().isoformat()
    }
    socketio.emit('live_status_update', MACHINE_LIVE_STATUS)
    join_room(machine_name)
    print(f"Client {request.sid} joined room: {machine_name}")
    broadcast_online_status()

    current_plan = MACHINE_PLANS.get(machine_name, [])
    socketio.emit('update_worker_plan', {'plan': current_plan, 'machineName': machine_name}, room=request.sid)
    # Send current queued count for this machine to the connecting client
    queued_count = len(MACHINE_PLAN_QUEUES.get(machine_name, []))
    socketio.emit('queued_plan_count', {'count': queued_count, 'machineName': machine_name}, room=request.sid)
    
    # Send current daily stats
    stats = calculate_machine_stats(machine_name)
    stats['storage_source'] = get_current_storage_source() # Add storage_source here
    socketio.emit('update_machine_stats', stats, room=request.sid)
    socketio.emit('join_confirm', {'success': True, 'machineName': machine_name}, room=request.sid)

@socketio.on('request_machine_status')
def handle_request_machine_status():
    """Explicit request from dashboard for the current online/maintenance list."""
    broadcast_online_status()

@socketio.on('mark_plan_complete')
def handle_mark_plan_complete(data):
    line_id = data.get('lineId')
    machine_name = data.get('machineName')
    # NEW: Get the specific shift if provided
    shift_to_mark = data.get('shift') 

    if not line_id or not machine_name:
        return

    if machine_name in MACHINE_PLANS:
        plan = MACHINE_PLANS[machine_name]
        target_item = None
        for item in plan:
            if item.get('line_id') == line_id:
                target_item = item
                break
        
        if not target_item:
            return

        # --- NEW LOGIC ---
        if shift_to_mark:
            # Case 1: A specific shift (A, B, or C) was marked
            shift_status_key = f'status_{shift_to_mark.lower()}'
            
            # Toggle logic: If currently completed, set to pending; otherwise set to completed
            current_status = target_item.get(shift_status_key)
            new_status = 'pending' if current_status == 'completed' else 'completed'
            target_item[shift_status_key] = new_status

            # Check if all relevant shifts for this line are now complete
            all_shifts_done = True
            has_any_shift_column = False
            for shift_col in ['A', 'B', 'C']:
                # A shift is relevant if the plan has a non-zero, non-empty value for it
                shift_value = target_item.get(shift_col)
                is_relevant = shift_value and str(shift_value).strip() not in ['', '0', '0.0']

                if is_relevant:
                    has_any_shift_column = True
                    # Check if this relevant shift has been marked as 'completed'
                    if target_item.get(f'status_{shift_col.lower()}') != 'completed':
                        all_shifts_done = False
                        break # No need to check further
            
            if has_any_shift_column and all_shifts_done:
                target_item['status'] = 'completed'
            else:
                target_item['status'] = 'pending'
        else:
            # Case 2: The main "Mark Done" button was clicked, complete the whole line
            target_item['status'] = 'completed'
            # Also mark all individual shifts for UI consistency
            for shift_col in ['A', 'B', 'C']:
                 shift_value = target_item.get(shift_col)
                 is_relevant = shift_value and str(shift_value).strip() not in ['', '0', '0.0']
                 if is_relevant:
                     target_item[f'status_{shift_col.lower()}'] = 'completed'

        # Notify workers of the updated current plan
        socketio.emit('update_worker_plan', {'plan': plan, 'machineName': machine_name}, room=machine_name)

        # If current plan now has no pending rows, and queue has items, dequeue the next plan
        has_pending = any(p.get('status') != 'completed' for p in plan)
        queue = MACHINE_PLAN_QUEUES.get(machine_name, [])
        if not has_pending and queue:
            next_plan = queue.pop(0)
            # Archive the completed plan before swapping
            history = MACHINE_PLAN_HISTORY.setdefault(machine_name, [])
            history.append({'archived_at': datetime.utcnow().isoformat(), 'plan': plan})
            socketio.emit('plan_history_update', {'history': history, 'machineName': machine_name}, room=machine_name)

            MACHINE_PLANS[machine_name] = next_plan
            socketio.emit('update_worker_plan', {'plan': next_plan, 'machineName': machine_name}, room=machine_name)
        
        save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)

        # Emit updated queue size to workers
        socketio.emit('queued_plan_count', {'count': len(queue), 'machineName': machine_name}, room=machine_name)

@socketio.on('register_dashboard')
def handle_register_dashboard():
    join_room('DASHBOARD')
    broadcast_data()
    print(f"Client {request.sid} registered as DASHBOARD")

@socketio.on('register_maintenance')
def handle_register_maintenance():
    join_room('MAINTENANCE')
    broadcast_data()
    print(f"Client {request.sid} registered as MAINTENANCE")

@socketio.on('send_live_message')
def handle_send_live_message(data):
    target_machine = data.get('targetMachine')
    message_text = data.get('messageText')

    if not target_machine or not message_text:
        socketio.emit('message_sent_confirm', {'success': False, 'machineName': target_machine, 'reason': 'Missing target machine or message text.'}, room=request.sid)
        return
    
    # Identify sender based on machine name or session user ID
    sender = SID_TO_MACHINE.get(request.sid, 'Unknown')
    if sender == 'Unknown' and session.get('user_id'):
        sender = session.get('user_id').capitalize()

    # NEW: Handle sending to Dashboard (Broadcast)
    if target_machine == 'DASHBOARD':
        socketio.emit('live_message', {'message': message_text, 'sender': sender}, room='DASHBOARD')
        socketio.emit('message_sent_confirm', {'success': True, 'machineName': 'Dashboard'}, room=request.sid)
        return

    # Handle sending to Maintenance Team Dashboard
    if target_machine == 'MAINTENANCE':
        socketio.emit('live_message', {'message': message_text, 'sender': sender}, room='MAINTENANCE')
        socketio.emit('message_sent_confirm', {'success': True, 'machineName': 'Maintenance'}, room=request.sid)
        return

    is_online = target_machine in SID_TO_MACHINE.values()
    if is_online:
        socketio.emit('live_message', {'message': message_text, 'sender': sender}, room=target_machine)
        # Monitor: Also send a copy to the Dashboard so admins see the interaction
        socketio.emit('live_message', {'message': f"[To {target_machine}]: {message_text}", 'sender': sender}, room='DASHBOARD')
        socketio.emit('message_sent_confirm', {'success': True, 'machineName': target_machine}, room=request.sid)
    else:
         socketio.emit('message_sent_confirm', {'success': False, 'machineName': target_machine, 'reason': 'Machine is currently offline or not connected.'}, room=request.sid)

@socketio.on('reset_active_plans')
def handle_reset_active_plans():
    """Resets all active plans for the end of the day, archiving them first."""
    timestamp = datetime.now().isoformat()
    
    # Archive active plans and notify workers
    for machine_name, plan in MACHINE_PLANS.items():
        if plan:
            history = MACHINE_PLAN_HISTORY.setdefault(machine_name, [])
            history.append({
                'archived_at': timestamp,
                'plan': plan,
                'reason': 'End of Day Reset'
            })
        # Notify workers that the plan is cleared
        socketio.emit('update_worker_plan', {'plan': [], 'machineName': machine_name}, room=machine_name)

    MACHINE_PLANS.clear()
    save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)
    log_activity('Plans Reset', {'details': 'All active plans reset and archived'})
    
    # Update dashboard and confirm
    broadcast_data(datetime.now().strftime('%Y-%m-%d'))
    socketio.emit('reset_plans_confirmed', {'message': '✅ All active plans have been reset and archived for the day.'}, room=request.sid)

@socketio.on('request_quantity_for_timeframe')
def handle_request_quantity_for_timeframe(data):
    """Calculates the total produced quantity for a given machine and time range."""
    machine_name = data.get('machineName')
    start_time_str = data.get('startTime')
    end_time_str = data.get('endTime')

    if not all([machine_name, start_time_str, end_time_str]):
        return

    try:
        # Client sends UTC ISO strings. Convert them to datetime objects.
        start_time_utc = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
        end_time_utc = datetime.fromisoformat(end_time_str.replace('Z', '+00:00'))

        # Convert incoming UTC times to the server's local timezone, then make them naive
        # for comparison with the naive datetimes stored in SUBMISSION_LOG.
        start_time_naive = start_time_utc.astimezone(None).replace(tzinfo=None)
        end_time_naive = end_time_utc.astimezone(None).replace(tzinfo=None)
    except (ValueError, TypeError) as e:
        print(f"Error parsing timeframe dates: {e}")
        return

    total_qty = 0
    for entry in SUBMISSION_LOG:
        entry_dt = entry.get('datetime') # This is a naive datetime object
        if (entry.get('machine_name') == machine_name and entry_dt and start_time_naive <= entry_dt < end_time_naive):
            try:
                total_qty += int(entry.get('produced_qty', 0))
            except (ValueError, TypeError):
                pass

    socketio.emit('quantity_for_timeframe_response', {'machineName': machine_name, 'totalQty': total_qty}, room=request.sid)

@socketio.on('check_qty_last_hours')
def handle_check_qty_last_hours(data):
    """Calculates total produced quantity for the last N hours."""
    machine_name = data.get('machineName')
    try:
        hours = int(data.get('hours'))
    except (ValueError, TypeError):
        return

    if not machine_name:
        return

    # Calculate start time (now - hours)
    start_time = datetime.now() - timedelta(hours=hours)
    
    total_qty = 0
    for entry in SUBMISSION_LOG:
        if entry.get('machine_name') == machine_name:
            entry_dt = entry.get('datetime')
            if entry_dt and entry_dt >= start_time:
                try:
                    total_qty += int(entry.get('produced_qty', 0))
                except (ValueError, TypeError):
                    pass
    
    socketio.emit('qty_last_hours_result', {'hours': hours, 'totalQty': total_qty}, room=request.sid)

@socketio.on('request_dashboard_data')
def handle_request_dashboard_data(data):
    """Sends data to the dashboard based on a date filter request."""
    start_date = data.get('start_date') or data.get('date')
    end_date = data.get('end_date') or start_date
    broadcast_data(start_date, end_date)

@socketio.on('clear_live_data')
def handle_clear_live_data(data):
    """Clears production, scrap, or downtime data after verifying admin password."""
    if data.get('password') != SERVER_PASSWORD:
        socketio.emit('clear_data_confirm', {'success': False, 'message': 'Invalid Admin Password.'}, room=request.sid)
        return
    
    data_type = data.get('type')
    start_date = data.get('start_date')
    end_date = data.get('end_date')

    try:
        if data_type == 'SUBMISSION':
            global SUBMISSION_LOG
            SUBMISSION_LOG = []
            save_production_log(SUBMISSION_LOG)
        elif data_type == 'SCRAP':
            global SCRAP_LOG
            SCRAP_LOG = []
            save_scrap_log(SCRAP_LOG)
        elif data_type == 'DOWNTIME':
            global DOWNTIME_LOG
            DOWNTIME_LOG = []
            save_downtime_data(DOWNTIME_LOG)
        
        log_activity(f'{data_type} Data Purge', {'user': 'Admin', 'scope': 'Full Wipe'})
        broadcast_data(start_date, end_date)
        socketio.emit('clear_data_confirm', {'success': True, 'message': f'All {data_type} records have been cleared.'}, room=request.sid)
    except Exception as e:
        socketio.emit('clear_data_confirm', {'success': False, 'message': str(e)}, room=request.sid)


@socketio.on('request_dequeue_plan')
def handle_request_dequeue_plan(data):
    """Dequeue and activate the next queued plan for a machine on worker request."""
    machine_name = data.get('machineName')
    if not machine_name:
        return

    queue = MACHINE_PLAN_QUEUES.get(machine_name, [])
    if not queue:
        socketio.emit('dequeue_failed', {'reason': 'No queued plans', 'machineName': machine_name}, room=request.sid)
        return

    # Pop the next plan and activate it
    next_plan = queue.pop(0)

    # Archive current plan (so workers can still view it later)
    current = MACHINE_PLANS.get(machine_name)
    if current and isinstance(current, list) and len(current) > 0:
        history = MACHINE_PLAN_HISTORY.setdefault(machine_name, [])
        history.append({'archived_at': datetime.utcnow().isoformat(), 'plan': current})
        socketio.emit('plan_history_update', {'history': history, 'machineName': machine_name}, room=machine_name)

    MACHINE_PLANS[machine_name] = next_plan
    save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)
    # Broadcast the newly activated plan to the machine room
    socketio.emit('dequeued_plan', {'plan': next_plan, 'machineName': machine_name}, room=machine_name)

    # Inform workers about the updated queue size
    socketio.emit('queued_plan_count', {'count': len(queue), 'machineName': machine_name}, room=machine_name)

@socketio.on('request_current_plan')
def handle_request_current_plan(data):
    """Re-sends the currently active plan to the requesting worker."""
    machine_name = data.get('machineName')
    if not machine_name:
        return

    current_plan = MACHINE_PLANS.get(machine_name, [])
    # Send the plan back only to the client that requested it.
    socketio.emit('update_worker_plan', {'plan': current_plan, 'machineName': machine_name}, room=request.sid)

@socketio.on('clear_active_plan')
def handle_clear_active_plan(data):
    """Clears the currently active plan for a machine manually."""
    machine_name = data.get('machineName')
    if not machine_name:
        return

    if machine_name in MACHINE_PLANS:
        current_plan = MACHINE_PLANS[machine_name]
        # Archive if there is a plan
        if current_plan:
            history = MACHINE_PLAN_HISTORY.setdefault(machine_name, [])
            history.append({
                'archived_at': datetime.now().isoformat(),
                'plan': current_plan,
                'reason': 'Manual Clear'
            })
            socketio.emit('plan_history_update', {'history': history, 'machineName': machine_name}, room=machine_name)

        MACHINE_PLANS[machine_name] = []
        save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)
        
        socketio.emit('update_worker_plan', {'plan': [], 'machineName': machine_name}, room=machine_name)
        socketio.emit('plan_cleared', {'message': 'Active plan sheet cleared.'}, room=request.sid)

@socketio.on('request_plan_history')
def handle_request_plan_history(data):
    """Return archived plan history for a machine to the requesting client."""
    machine_name = data.get('machineName')
    if not machine_name:
        return

    history = MACHINE_PLAN_HISTORY.get(machine_name, [])
    # Send only to the requesting client (not broadcast to room)
    socketio.emit('plan_history', {'history': history, 'machineName': machine_name}, room=request.sid)

@socketio.on('delete_plan_history_entry')
def handle_delete_plan_history_entry(data):
    """Deletes a specific archived plan from history."""
    machine_name = data.get('machineName')
    index = data.get('index')
    
    if machine_name in MACHINE_PLAN_HISTORY:
        history = MACHINE_PLAN_HISTORY[machine_name]
        if isinstance(index, int) and 0 <= index < len(history):
            del history[index]
            save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)
            socketio.emit('plan_history_update', {'history': history, 'machineName': machine_name}, room=machine_name)

@socketio.on('request_queued_plans')
def handle_request_queued_plans(data):
    """Return queued plans for a machine to the requesting client for preview (does not dequeue)."""
    machine_name = data.get('machineName')
    if not machine_name:
        return

    queue = MACHINE_PLAN_QUEUES.get(machine_name, [])
    # Send only to the requesting client (not broadcast to room)
    # Use 'queued_plans' key (client expects this) and do NOT modify the queue or activate any plan here.
    socketio.emit('queued_plans', {'queued_plans': queue, 'machineName': machine_name}, room=request.sid)

@socketio.on('report_machine_status')
def handle_report_machine_status(data):
    machine_name = data.get('machineName')
    status = data.get('status')
    reason = data.get('reason', '')
    if machine_name:
        MACHINE_LIVE_STATUS[machine_name] = {
            'status': status,
            'reason': reason,
            'timestamp': datetime.now().isoformat()
        }
        socketio.emit('live_status_update', MACHINE_LIVE_STATUS)

@socketio.on('request_live_status')
def handle_request_live_status():
    socketio.emit('live_status_update', MACHINE_LIVE_STATUS, room=request.sid)

def format_timedelta(td):
    """Converts a timedelta into a human-readable string."""
    total_seconds = int(td.total_seconds())
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{seconds}s")
    return " ".join(parts)

@socketio.on('admin_login')
def handle_admin_login(data):
    if data.get('password') == SERVER_PASSWORD:
        socketio.emit('admin_login_success', {'token': 'valid'}, room=request.sid)
    else:
        socketio.emit('admin_login_fail', {'message': 'Invalid password'}, room=request.sid)

@socketio.on('message')
def handle_message(data):
    print(f"Received generic socket message: {data}")
    # Do not forward generic socket messages as dashboard data.
    socketio.emit('generic_message', {'status': 'success', 'message': data})

@socketio.on('request_server_info')
def handle_request_server_info():
    """Returns basic server runtime info and current connection overview."""
    uptime = datetime.now() - SERVER_START_TIME
    
    cpu_usage = 0
    memory_usage = 0
    if psutil:
        cpu_usage = psutil.cpu_percent(interval=None)
        memory_usage = psutil.virtual_memory().percent

    stats = {
        'start_time': SERVER_START_TIME.isoformat(),
        'uptime': format_timedelta(uptime),
        'python_version': sys.version.split(' ')[0],
        'connected_clients': len(CLIENT_METADATA),
        'server_active': SERVER_ACTIVE,
        'cpu': cpu_usage,
        'ram': memory_usage,
        'pending_requests': len(PENDING_PASSWORD_REQUESTS)
    }

    connections = []
    for sid, meta in CLIENT_METADATA.items():
        machine = SID_TO_MACHINE.get(sid, 'Unknown/Dashboard')
        live_status = MACHINE_LIVE_STATUS.get(machine, {}) if machine else {}
        connections.append({
            'sid': sid,
            'ip': meta.get('ip'),
            'connected_at': meta.get('connected_at'),
            'machine': machine,
            'live_status': live_status
        })

    socketio.emit('server_info', {
        'stats': stats, 
        'connections': connections,
        'password_requests': PENDING_PASSWORD_REQUESTS,
        'user_db': USER_DB
    }, room=request.sid)

@socketio.on('admin_disconnect_all')
def handle_admin_disconnect_all(data):
    """Disconnects all connected machines (requires admin password)."""
    if data.get('password') != SERVER_PASSWORD:
        return

    # Disconnect only machine clients, keep dashboard/admin connections alive
    for sid in list(SID_TO_MACHINE.keys()):
        try:
            disconnect(sid=sid)
        except Exception:
            pass

    socketio.emit('admin_disconnect_all_done', {'success': True}, room=request.sid)

@socketio.on('admin_request_machine_stats')
def handle_admin_request_machine_stats(data):
    """Returns production and downtime stats for a given machine."""
    machine_name = data.get('machineName')
    if not machine_name:
        return

    stats = calculate_machine_stats(machine_name)
    socketio.emit('admin_machine_stats', {'machineName': machine_name, 'stats': stats}, room=request.sid)

@socketio.on('admin_get_connections')
def handle_admin_get_connections():
    """Returns a list of connected clients with metadata and machine status."""
    connections = []
    for sid, meta in CLIENT_METADATA.items():
        machine = SID_TO_MACHINE.get(sid, 'Unknown/Dashboard')
        # Include live machine status if available
        live_status = MACHINE_LIVE_STATUS.get(machine, {}) if machine else {}
        connections.append({
            'sid': sid,
            'ip': meta.get('ip'),
            'connected_at': meta.get('connected_at'),
            'machine': machine,
            'live_status': live_status
        })
    socketio.emit('admin_connections_update', {'connections': connections}, room=request.sid)

@socketio.on('admin_disconnect_client')
def handle_admin_disconnect_client(data):
    if data.get('password') == SERVER_PASSWORD:
        sid = data.get('sid')
        try:
            disconnect(sid=sid)
        except:
            pass

@socketio.on('admin_approve_password_request')
def handle_approve_password(data):
    if data.get('password') != SERVER_PASSWORD: return
    req_id = data.get('request_id')
    global PENDING_PASSWORD_REQUESTS, USER_DB
    
    req = next((r for r in PENDING_PASSWORD_REQUESTS if r['id'] == req_id), None)
    if req:
        # Update the password in memory and file
        USER_DB[req['user_id']]['password'] = req['new_password']
        save_json_file(USERS_FILE, USER_DB)
        
        # Remove from pending
        PENDING_PASSWORD_REQUESTS = [r for r in PENDING_PASSWORD_REQUESTS if r['id'] != req_id]
        log_activity('Password Approved', {'user_id': req['user_id'], 'type': req['type']})
        
        # Broadcast update to admin UI
        handle_request_server_info()

@socketio.on('admin_reject_password_request')
def handle_reject_password(data):
    if data.get('password') != SERVER_PASSWORD: return
    req_id = data.get('request_id')
    global PENDING_PASSWORD_REQUESTS
    PENDING_PASSWORD_REQUESTS = [r for r in PENDING_PASSWORD_REQUESTS if r['id'] != req_id]
    handle_request_server_info()

@socketio.on('admin_force_login_all')
def handle_admin_force_login_all(data):
    """Broadcasts a signal to all clients to redirect to the login page."""
    if data.get('password') == SERVER_PASSWORD:
        socketio.emit('force_login_redirect')
        log_activity('Global Redirection', {'target': 'login', 'admin': 'Command Sent'})

@socketio.on('admin_toggle_server_active')
def handle_admin_toggle_server_active(data):
    global SERVER_ACTIVE
    if data.get('password') == SERVER_PASSWORD:
        action = data.get('action') # 'start' or 'stop'
        if action == 'start':
            SERVER_ACTIVE = True
        elif action == 'stop':
            SERVER_ACTIVE = False
        socketio.emit('server_status_change', {'active': SERVER_ACTIVE})

@socketio.on('admin_shutdown_server')
def handle_admin_shutdown_server(data):
    if data.get('password') == SERVER_PASSWORD:
        print("[SERVER] Admin requested shutdown.")
        # Trigger shutdown sequence in main thread/handler
        os.kill(os.getpid(), signal.SIGINT)

@app.route('/update_app_file', methods=['POST'])
def update_app_file():
    """Allows overwriting existing HTML app components with uploaded files."""
    password = request.form.get('password')
    if password != SERVER_PASSWORD:
        return jsonify({"status": "error", "message": "Invalid Password"}), 403
    
    if 'file' not in request.files:
        return jsonify({"status": "error", "message": "No file part"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"status": "error", "message": "No selected file"}), 400
        
    # Restricted list to prevent arbitrary file overwrites
    allowed_files = [
        'worker.html', 'dashboard.html', 'scrap.html', 'production.html', 
        'maintanance.html', 'server_control.html', 'login.html',
        'server.py', 'script.js'
    ]
    
    if file.filename not in allowed_files:
        return jsonify({"status": "error", "message": f"Filename '{file.filename}' is not a recognized system component."}), 400

    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        filepath = os.path.join(base_dir, file.filename)
        file.save(filepath)
        
        log_activity('App Component Updated', {'filename': file.filename})
        return jsonify({"status": "success", "message": f"Application component '{file.filename}' updated and rewritten successfully!"})
    except Exception as e:
        print(f"Error updating app file: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/verify-password', methods=['POST'])
def verify_password_v12():
    data = request.json
    if data.get('password') == SERVER_PASSWORD:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "Incorrect password"}), 401

@socketio.on('clear_maintenance_data')
def handle_clear_maintenance_data(data):
    """Clears the entire historical downtime log (requires admin password)."""
    if data.get('password') == SERVER_PASSWORD:
        global DOWNTIME_LOG
        DOWNTIME_LOG = []
        save_downtime_data(DOWNTIME_LOG)
        log_activity('Maintenance Data Cleared', {'user': 'Admin'})
        
        # Confirm success to the requester
        socketio.emit('maintenance_data_cleared_confirm', {'success': True, 'message': 'All historical maintenance data has been cleared.'}, room=request.sid)
        
        # Broadcast the empty state to all connected dashboards to refresh their UI
        broadcast_data(datetime.now().strftime('%Y-%m-%d'))
    else:
        socketio.emit('maintenance_data_cleared_confirm', {'success': False, 'message': 'Invalid Admin Password.'}, room=request.sid)

@socketio.on('connect')
def handle_connect():
    """Sends the current data when a client connects."""
    CLIENT_METADATA[request.sid] = {
        'ip': request.remote_addr,
        'connected_at': datetime.now().isoformat()
    }
    broadcast_online_status()

@socketio.on('disconnect')
def handle_disconnect():
    """Removes the disconnected client from the SID_TO_MACHINE map and updates status."""
    if request.sid in CLIENT_METADATA:
        del CLIENT_METADATA[request.sid]

    if request.sid in SID_TO_MACHINE:
        machine_name = SID_TO_MACHINE.pop(request.sid)
        MACHINE_LIVE_STATUS[machine_name] = {
            'status': 'OFFLINE', 
            'reason': '', 
            'timestamp': datetime.now().isoformat()
        }
        socketio.emit('live_status_update', MACHINE_LIVE_STATUS)
        print(f"Client {request.sid} disconnected from room: {machine_name}")
        broadcast_online_status()

# --- NEW: Graceful Shutdown Handler ---
def handle_shutdown_signal(sig, frame):
    """Handles Ctrl+C, asks for a password, and shuts down gracefully."""
    print("\n\n[SERVER] Shutdown request received.")
    try:
        code = input("[SERVER] Enter code 7248 to close the server: ")
        if code == "7248":
            print("[SERVER] Code correct. Shutting down gracefully...")
            save_downtime_data(DOWNTIME_LOG)
            save_production_log(SUBMISSION_LOG)
            save_machine_state(MACHINE_PLANS, MACHINE_PLAN_QUEUES, MACHINE_PLAN_HISTORY)
            save_scrap_log(SCRAP_LOG)
            save_stock_data(INITIAL_CABLE_STOCK)
            save_inward_data(INWARD_STOCK)
            backup_app_data_on_shutdown() # Save app.py data
            print("[SERVER] All production and plan data saved.")
            sys.exit(0)
        else:
            print("[SERVER] Incorrect code. Shutdown aborted. Server continues to run.")
    except (EOFError, KeyboardInterrupt):
        print("\n[SERVER] Shutdown prompt cancelled. Server continues to run.")

# --- NEW: Disable Console Close Button (Windows Only) ---
def disable_close_button():
    """Continuously ensures the 'X' button is disabled to prevent accidental closure."""
    if os.name == 'nt':
        while True:
            try:
                # Prioritize GetConsoleWindow as it's most direct for the current session
                hwnd = ctypes.windll.kernel32.GetConsoleWindow()
                if not hwnd:
                    hwnd = ctypes.windll.user32.FindWindowW(None, "AMPHENOL_WORKER_SERVER")
                
                if hwnd:
                    hmenu = ctypes.windll.user32.GetSystemMenu(hwnd, False)
                    if hmenu:
                        # SC_CLOSE = 0xF060, MF_BYCOMMAND = 0x00000000
                        ctypes.windll.user32.DeleteMenu(hmenu, 0xF060, 0x00000000)
                        # Force a redraw of the menu bar to grey out the X
                        ctypes.windll.user32.DrawMenuBar(hwnd)
            except Exception:
                pass
            time.sleep(2) # Re-apply every 2 seconds to ensure it stays locked

# --- Start the Server ---
if __name__ == '__main__':
    print("[SERVER] Server started in standby mode. Login via Server Control to start operations.")

    os.system("title AMPHENOL_WORKER_SERVER")
    signal.signal(signal.SIGINT, handle_shutdown_signal)
    # Run lock logic in background
    threading.Thread(target=disable_close_button, daemon=True).start()

    init_sql_infrastructure() # Initialize all SQL infrastructure on server startup
    load_latest_master_data()  # Load latest scraped dashboard master data after SQL tables exist
    # Note: webbrowser.open is moved inside socketio.run callback or removed 
    # to avoid multiple windows opening during auto-reloads.

    # Detect local IP address automatically for easier network access
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        local_ip = "0.0.0.0"

    print("Starting Flask-SocketIO Server...")
    print(f"Server Control/UI:         http://{local_ip}:2417/server_control")
    print(f"Worker UI:                 http://{local_ip}:2417/worker")
    print(f"Live Production Dashboard: http://{local_ip}:2417/dashboard")
    print(f"Production Dashboard:      http://{local_ip}:2417/production_dashboard")
    print(f"Scrap Dashboard:           http://{local_ip}:2417/scrapdashboard")
    print(f"Maintenance Dashboard:     http://{local_ip}:2417/maintenance")
    print(f"Default Page:              http://{local_ip}:2417/")
    print("\nPress Ctrl+C to request shutdown.")

    # Use socketio.run with debug=True to enable the auto-reloader.
    # This ensures that changes to server.py or login.html update the server instantly.
    socketio.run(app, host='0.0.0.0', port=2417, debug=True)