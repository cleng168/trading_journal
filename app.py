import os, json, sqlite3, hmac, hashlib, urllib.parse
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, render_template, g

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret")
DB_PATH = os.getenv("DATABASE_PATH", "trading_journal.db")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            symbol TEXT NOT NULL,
            direction TEXT NOT NULL,
            entry_price REAL,
            exit_price REAL,
            lot_size REAL,
            stop_loss REAL,
            take_profit REAL,
            pnl REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Closed',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
        """)
        g.db.execute("CREATE INDEX IF NOT EXISTS idx_trades_user_date ON trades(user_id, trade_date)")
        g.db.commit()
    return g.db

@app.teardown_appcontext
def close_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def verify_telegram_init_data(init_data):
    """Validate Telegram WebApp initData. Returns Telegram user ID or None."""
    if not BOT_TOKEN or not init_data:
        return None
    try:
        parsed = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        received_hash = parsed.pop("hash", "")
        auth_date = int(parsed.get("auth_date", "0"))
        if not received_hash or abs(datetime.utcnow().timestamp() - auth_date) > 86400:
            return None
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calculated = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calculated, received_hash):
            return None
        user = json.loads(parsed.get("user", "{}"))
        return str(user["id"]) if "id" in user else None
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None

def current_user():
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    telegram_id = verify_telegram_init_data(init_data)
    if telegram_id:
        return telegram_id
    # Local development mode only. Set REQUIRE_TELEGRAM_AUTH=1 in production.
    if os.getenv("REQUIRE_TELEGRAM_AUTH", "0") == "1":
        return None
    return request.headers.get("X-Demo-User", "local-demo-user")

def authenticated(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user_id = current_user()
        if not user_id:
            return jsonify({"error": "Telegram authentication failed. Open this app from your Telegram bot."}), 401
        request.user_id = user_id
        return fn(*args, **kwargs)
    return wrapper

def row_to_dict(row):
    return dict(row) if row else None

@app.route("/")
def index():
    return render_template("index.html")

@app.get("/api/trades")
@authenticated
def get_trades():
    month = request.args.get("month")
    query = "SELECT * FROM trades WHERE user_id=?"
    params = [request.user_id]
    if month:
        try:
            datetime.strptime(month, "%Y-%m")
            query += " AND substr(trade_date,1,7)=?"
            params.append(month)
        except ValueError:
            return jsonify({"error": "Month must use YYYY-MM format"}), 400
    query += " ORDER BY trade_date DESC, id DESC"
    return jsonify([row_to_dict(r) for r in db().execute(query, params).fetchall()])

@app.post("/api/trades")
@authenticated
def create_trade():
    data = request.get_json(silent=True) or {}
    required = ["trade_date", "symbol", "direction", "pnl"]
    if any(data.get(k) in (None, "") for k in required):
        return jsonify({"error": "Date, symbol, direction and P&L are required."}), 400
    try:
        datetime.strptime(data["trade_date"], "%Y-%m-%d")
        if data["direction"] not in ("Buy", "Sell"):
            raise ValueError()
        numeric = {}
        for key in ("entry_price", "exit_price", "lot_size", "stop_loss", "take_profit", "pnl"):
            value = data.get(key)
            numeric[key] = float(value) if value not in (None, "") else None
        if numeric["pnl"] is None:
            raise ValueError()
        if numeric["lot_size"] is not None and numeric["lot_size"] < 0:
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({"error": "Please check the date, prices, lot size and P&L values."}), 400

    cur = db().execute("""
        INSERT INTO trades (user_id,trade_date,symbol,direction,entry_price,exit_price,lot_size,
        stop_loss,take_profit,pnl,status,notes,created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (request.user_id, data["trade_date"], data["symbol"].strip().upper(),
          data["direction"], numeric["entry_price"], numeric["exit_price"], numeric["lot_size"],
          numeric["stop_loss"], numeric["take_profit"], numeric["pnl"],
          data.get("status", "Closed"), (data.get("notes") or "")[:1000],
          datetime.utcnow().isoformat()))
    db().commit()
    return jsonify(row_to_dict(db().execute("SELECT * FROM trades WHERE id=? AND user_id=?",
                     (cur.lastrowid, request.user_id)).fetchone())), 201

@app.put("/api/trades/<int:trade_id>")
@authenticated
def update_trade(trade_id):
    data = request.get_json(silent=True) or {}
    existing = db().execute("SELECT * FROM trades WHERE id=? AND user_id=?",
                            (trade_id, request.user_id)).fetchone()
    if not existing:
        return jsonify({"error": "Trade not found"}), 404
    merged = dict(existing)
    merged.update(data)
    try:
        datetime.strptime(merged["trade_date"], "%Y-%m-%d")
        if merged["direction"] not in ("Buy", "Sell"):
            raise ValueError()
        for key in ("entry_price", "exit_price", "lot_size", "stop_loss", "take_profit", "pnl"):
            merged[key] = float(merged[key]) if merged.get(key) not in (None, "") else None
        if merged["pnl"] is None or (merged["lot_size"] is not None and merged["lot_size"] < 0):
            raise ValueError()
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid trade values"}), 400
    db().execute("""
      UPDATE trades SET trade_date=?,symbol=?,direction=?,entry_price=?,exit_price=?,lot_size=?,
      stop_loss=?,take_profit=?,pnl=?,status=?,notes=? WHERE id=? AND user_id=?
    """, (merged["trade_date"], merged["symbol"].strip().upper(), merged["direction"],
          merged["entry_price"], merged["exit_price"], merged["lot_size"], merged["stop_loss"],
          merged["take_profit"], merged["pnl"], merged.get("status", "Closed"),
          (merged.get("notes") or "")[:1000], trade_id, request.user_id))
    db().commit()
    return jsonify(row_to_dict(db().execute("SELECT * FROM trades WHERE id=?",
                                            (trade_id,)).fetchone()))

@app.delete("/api/trades/<int:trade_id>")
@authenticated
def delete_trade(trade_id):
    cur = db().execute("DELETE FROM trades WHERE id=? AND user_id=?", (trade_id, request.user_id))
    db().commit()
    if not cur.rowcount:
        return jsonify({"error": "Trade not found"}), 404
    return jsonify({"success": True})

@app.get("/api/stats")
@authenticated
def stats():
    period = request.args.get("month")
    where = "user_id=?"
    params = [request.user_id]
    if period:
        where += " AND substr(trade_date,1,7)=?"
        params.append(period)
    rows = db().execute(f"SELECT pnl FROM trades WHERE {where}", params).fetchall()
    values = [float(r["pnl"]) for r in rows]
    wins = [v for v in values if v > 0]
    losses = [v for v in values if v < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    total = sum(values)
    return jsonify({
        "trade_count": len(values), "trading_days": db().execute(
            f"SELECT COUNT(DISTINCT trade_date) FROM trades WHERE {where}", params).fetchone()[0],
        "total_pnl": round(total, 2), "wins": len(wins), "losses": len(losses),
        "win_rate": round((len(wins) / len(values) * 100), 1) if values else 0,
        "gross_profit": round(gross_profit, 2), "gross_loss": round(gross_loss, 2),
        "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else (None if not gross_profit else "∞"),
        "average_pnl": round(total / len(values), 2) if values else 0
    })

@app.get("/api/calendar")
@authenticated
def calendar_data():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        return jsonify({"error": "Month must use YYYY-MM format"}), 400
    rows = db().execute("""
      SELECT trade_date, SUM(pnl) AS pnl, COUNT(*) AS trades
      FROM trades WHERE user_id=? AND substr(trade_date,1,7)=?
      GROUP BY trade_date
    """, (request.user_id, month)).fetchall()
    return jsonify({r["trade_date"]: {"pnl": round(r["pnl"], 2), "trades": r["trades"]} for r in rows})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=os.getenv("FLASK_DEBUG") == "1")
