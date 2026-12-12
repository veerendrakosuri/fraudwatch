"""Streaming transaction fraud monitor demo. Alerts are review signals, not proof."""
from __future__ import annotations
import csv, json, math, os, sqlite3, threading, time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).parent
DB = Path(os.getenv("FRAUD_DB", ROOT / "data" / "fraud.db"))
DB.parent.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = Path(os.getenv("FRAUD_CONFIG", ROOT / "config.json"))
app = FastAPI(title="Transaction Fraud Monitor", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
lock = threading.RLock()
states: dict[str, dict[str, Any]] = defaultdict(lambda: {"recent": deque(), "locations": deque(maxlen=20), "amounts": deque(maxlen=500)})
rules = json.loads(CONFIG_PATH.read_text())

def connect():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

with connect() as con:
    con.executescript('''CREATE TABLE IF NOT EXISTS transactions (
      id INTEGER PRIMARY KEY AUTOINCREMENT, tx_id TEXT UNIQUE, card TEXT NOT NULL,
      ts REAL NOT NULL, amount REAL NOT NULL, lat REAL, lon REAL, merchant TEXT,
      is_fraud INTEGER NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS idx_tx_card_time ON transactions(card, ts DESC);
      CREATE TABLE IF NOT EXISTS alerts (
      id INTEGER PRIMARY KEY AUTOINCREMENT, tx_id TEXT, card TEXT, ts REAL,
      amount REAL, rule TEXT, reviewed INTEGER NOT NULL DEFAULT 0);''')

class Transaction(BaseModel):
    tx_id: str | None = None
    card: str = Field(min_length=1, max_length=100)
    timestamp: float | datetime
    amount: float = Field(ge=0)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    merchant: str | None = None
    is_fraud: bool = False

def epoch(value):
    if isinstance(value, datetime): return value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
    return float(value)

def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0],a[1],b[0],b[1]])
    x = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return rules["earth_radius_km"] * 2 * math.asin(math.sqrt(min(1,x)))

def evaluate(tx: Transaction):
    """Check against prior history first, then update state (never self-compare)."""
    ts, alerts = epoch(tx.timestamp), []
    s = states[tx.card]
    while s["recent"] and ts - s["recent"][0] > rules["window_s"]: s["recent"].popleft()
    if len(s["recent"]) >= rules["max_tx_in_window"]: alerts.append("velocity")
    if tx.lat is not None and tx.lon is not None and s["locations"]:
        prev_ts, prev_lat, prev_lon = s["locations"][-1]
        hours = (ts-prev_ts)/3600
        if hours > 0 and distance_km((prev_lat,prev_lon),(tx.lat,tx.lon))/hours > rules["max_speed_kmh"]:
            alerts.append("impossible_travel")
    amounts = s["amounts"]
    if len(amounts) >= rules["min_history"]:
        mean=sum(amounts)/len(amounts); std=(sum((x-mean)**2 for x in amounts)/len(amounts))**0.5
        if std > 0 and abs(tx.amount-mean)/std > rules["max_zscore"]: alerts.append("unusual_amount")
    s["recent"].append(ts); s["amounts"].append(tx.amount)
    if tx.lat is not None and tx.lon is not None: s["locations"].append((ts,tx.lat,tx.lon))
    return ts, alerts

def process(tx: Transaction):
    ts, fired = evaluate(tx)
    txid = tx.tx_id or f"{tx.card}-{int(ts*1000)}-{time.time_ns()}"
    with lock, connect() as con:
        try:
            con.execute("INSERT INTO transactions(tx_id,card,ts,amount,lat,lon,merchant,is_fraud) VALUES(?,?,?,?,?,?,?,?)",
                        (txid,tx.card,ts,tx.amount,tx.lat,tx.lon,tx.merchant,int(tx.is_fraud)))
        except sqlite3.IntegrityError: raise HTTPException(409, "tx_id already exists")
        for rule in fired:
            con.execute("INSERT INTO alerts(tx_id,card,ts,amount,rule) VALUES(?,?,?,?,?)",(txid,tx.card,ts,tx.amount,rule))
    return {"tx_id":txid,"alerts":fired,"timestamp":ts}

@app.get("/", response_class=HTMLResponse)
def home(): return (ROOT / "static" / "index.html").read_text()

@app.get("/api/config")
def get_config(): return rules

@app.put("/api/config")
def set_config(body: dict):
    allowed={"window_s","max_tx_in_window","max_speed_kmh","max_zscore","min_history"}
    if set(body)-allowed: raise HTTPException(400,"Unknown config key")
    candidate={**rules,**body}
    if any(not isinstance(v,(int,float)) or v<=0 for v in candidate.values()): raise HTTPException(400,"Thresholds must be positive numbers")
    rules.update(body); CONFIG_PATH.write_text(json.dumps(rules,indent=2)); return rules

@app.post("/api/transactions")
def post_tx(tx: Transaction): return process(tx)

@app.get("/api/transactions")
def get_transactions(limit:int=100):
    with connect() as con: rows=con.execute("SELECT * FROM transactions ORDER BY ts DESC LIMIT ?",(min(max(limit,1),1000),)).fetchall()
    return [dict(r) for r in rows]

@app.get("/api/alerts")
def get_alerts(limit:int=100):
    with connect() as con: rows=con.execute("SELECT a.*,t.merchant,t.lat,t.lon,t.is_fraud FROM alerts a JOIN transactions t ON a.tx_id=t.tx_id ORDER BY a.ts DESC LIMIT ?",(min(max(limit,1),1000),)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/alerts/{alert_id}/review")
def review_alert(alert_id:int):
    with connect() as con: cur=con.execute("UPDATE alerts SET reviewed=1 WHERE id=?",(alert_id,))
    if not cur.rowcount: raise HTTPException(404,"Alert not found")
    return {"ok":True}

@app.post("/api/replay")
async def replay(file: UploadFile=File(...)):
    text=(await file.read()).decode("utf-8-sig").splitlines()
    reader=csv.DictReader(text); required={"cc_num","amt","unix_time"}
    if not required.issubset(reader.fieldnames or []): raise HTTPException(400,"CSV must include cc_num, amt, unix_time; optional fields: merch_lat, merch_long, is_fraud")
    rows=list(reader); rows.sort(key=lambda r:float(r["unix_time"]))
    with lock: states.clear()
    processed=0
    for i,row in enumerate(rows):
        tx=Transaction(tx_id=f"replay-{i}-{row['cc_num']}", card=row["cc_num"], timestamp=float(row["unix_time"]), amount=float(row["amt"]),
          lat=float(row["merch_lat"]) if row.get("merch_lat") else None, lon=float(row["merch_long"]) if row.get("merch_long") else None,
          merchant=row.get("merchant") or row.get("merchant_name"), is_fraud=row.get("is_fraud","0").lower() in ("1","true","yes"))
        process(tx); processed+=1
    return {"processed":processed,"note":"Transactions replayed in timestamp order."}

@app.get("/api/metrics")
def metrics():
    with connect() as con:
        row=con.execute('''SELECT COUNT(*) n, SUM(is_fraud) fraud,
          SUM(CASE WHEN is_fraud=1 AND EXISTS(SELECT 1 FROM alerts a WHERE a.tx_id=t.tx_id) THEN 1 ELSE 0 END) tp,
          SUM(CASE WHEN is_fraud=0 AND EXISTS(SELECT 1 FROM alerts a WHERE a.tx_id=t.tx_id) THEN 1 ELSE 0 END) fp,
          SUM(CASE WHEN is_fraud=1 AND NOT EXISTS(SELECT 1 FROM alerts a WHERE a.tx_id=t.tx_id) THEN 1 ELSE 0 END) fn
          FROM transactions t''').fetchone()
    d=dict(row); d["precision"]=d["tp"]/(d["tp"]+d["fp"]) if d["tp"]+d["fp"] else 0
    d["recall"]=d["tp"]/(d["tp"]+d["fn"]) if d["tp"]+d["fn"] else 0
    return d

@app.post("/api/demo")
def demo():
    base=time.time(); result=[]
    with lock: states.clear()
    with connect() as con: con.execute("DELETE FROM alerts"); con.execute("DELETE FROM transactions")
    for i in range(7): result.append(process(Transaction(tx_id=f"demo-{i}",card="demo-card",timestamp=base+i*30,amount=20+i%2,is_fraud=(i==6),lat=40.7,lon=-74.0,merchant="Demo Store")))
    result.append(process(Transaction(tx_id="demo-travel",card="demo-card",timestamp=base+900,amount=1500,is_fraud=True,lat=35.7,lon=139.7,merchant="Demo Tokyo")))
    return {"created":len(result),"message":"Synthetic demo loaded. Alerts are review signals, not proof."}
