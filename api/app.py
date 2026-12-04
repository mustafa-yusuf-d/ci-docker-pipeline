from flask import Flask, jsonify, request
import os
import time
import psycopg2
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST, Counter, Gauge

app = Flask(__name__)

DB_HEALTH = Gauge(
    "myapay_database_up",
    "Whether the MyaPay PostgreSQL database is reachable"
)

BACKUP_LAST_SUCCESS = Gauge(
    "myapay_backup_last_success_timestamp_seconds",
    "Unix timestamp of the last successfully verified MyaPay PostgreSQL backup"
)

REQUEST_COUNT = Counter(
    "myapay_api_requests_total",
    "Total number of MyaPay API requests",
    ["method", "endpoint", "status"]
)

@app.after_request
def record_request(response):
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.path,
        status=response.status_code
    ).inc()
    return response


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD")
    )

@app.route("/")
def home():
    return jsonify({
        "service": "MyaPay API",
        "status": "running"
    })

def update_backup_last_success():
    try:
        with open("/runtime/last_successful_backup.timestamp", "r") as f:
           timestamp = float(f.read().strip())

        BACKUP_LAST_SUCCESS.set(timestamp)
        return True

    except (OSError, ValueError):
        BACKUP_LAST_SUCCESS.set(0)
        return False

def update_db_health():
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        cur.close()
        conn.close()
        DB_HEALTH.set(1)
    except Exception:
        DB_HEALTH.set(0)


@app.route("/metrics")
def metrics():
    update_db_health()
    update_backup_last_success()
    return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy"
    })

@app.route("/db-health")
def db_health():
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        result = cur.fetchone()

        DB_HEALTH.set(1)

        cur.close()
        conn.close()

        return jsonify({
            "database": "connected",
            "test_query": result[0]
        })

    except Exception as error:
        DB_HEALTH.set(0)

        return jsonify({
            "database": "error",
            "message": str(error)
        }), 500

@app.route("/customers", methods=["GET", "POST"])
def customers():
    if request.method == "GET":
        try:
            conn = get_db_connection()
            cur = conn.cursor()

            cur.execute("SELECT id, name, email FROM customers ORDER BY id;")
            rows = cur.fetchall()

            cur.close()
            conn.close()

            customer_list = []

            for row in rows:
                customer_list.append({
                    "id": row[0],
                    "name": row[1],
                    "email": row[2]
                })

            return jsonify(customer_list)

        except Exception as error:
            return jsonify({
                "error": str(error)
            }), 500

    if request.method == "POST":
        data = request.get_json()

        name = data.get("name")
        email = data.get("email")

        if not name or not email:
            return jsonify({
                "error": "name and email are required"
            }), 400

        try:
            conn = get_db_connection()
            cur = conn.cursor()

            cur.execute(
                "INSERT INTO customers (name, email) VALUES (%s, %s) RETURNING id;",
                (name, email)
            )

            customer_id = cur.fetchone()[0]

            conn.commit()
            cur.close()
            conn.close()

            return jsonify({
                "id": customer_id,
                "name": name,
                "email": email
            }), 201

        except psycopg2.errors.UniqueViolation:
            return jsonify({
                "error": "email already exists"
            }), 409

        except Exception as error:
            return jsonify({
                "error": str(error)
            }), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
