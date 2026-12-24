from pathlib import Path
import os, sqlite3, io
from datetime import datetime
from typing import List
import qrcode
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "restaurant.db"
WEB = ROOT / "frontend"
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
app = FastAPI(title="Orvik Digital QR Menu Demo", version="1.0.0")
app.mount("/static", StaticFiles(directory=WEB), name="static")

def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    return c

def setup():
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            description TEXT DEFAULT '', category TEXT NOT NULL,
            price REAL NOT NULL, image_url TEXT DEFAULT '', is_available INTEGER DEFAULT 1
        )""")
        if c.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0] == 0:
            c.executemany("INSERT INTO menu_items(name,description,category,price,image_url) VALUES(?,?,?,?,?)", [
                ("Paneer Tikka", "Smoky paneer with spices", "Starters", 220, "https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?w=700"),
                ("Veg Biryani", "Aromatic rice and vegetables", "Main Course", 180, "https://images.unsplash.com/photo-1563379091339-03246963d96c?w=700"),
                ("Butter Naan", "Soft tandoori naan", "Breads", 40, "https://images.unsplash.com/photo-1601050690597-df0568f70950?w=700"),
                ("Cold Coffee", "Chilled coffee", "Drinks", 120, "https://images.unsplash.com/photo-1461023058943-07fcbe16d735?w=700")])
        c.execute("""CREATE TABLE IF NOT EXISTS restaurant_tables (
            id INTEGER PRIMARY KEY AUTOINCREMENT, table_no INTEGER UNIQUE NOT NULL,
            label TEXT NOT NULL, is_active INTEGER DEFAULT 1)""")
        for n in range(1, 11):
            c.execute("INSERT OR IGNORE INTO restaurant_tables(table_no,label) VALUES(?,?)", (n, f"Table {n}"))
        c.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_code TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL, table_no INTEGER NOT NULL,
            notes TEXT DEFAULT '', total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'New', created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL,
            menu_item_id INTEGER, item_name TEXT NOT NULL, quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL, FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE)""")

@app.on_event("startup")
def startup(): setup()

class Item(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    category: str = "Main Course"
    price: float = Field(gt=0)
    image_url: str = ""
    is_available: bool = True
class CartLine(BaseModel):
    item_id: int
    quantity: int = Field(ge=1, le=50)
class NewOrder(BaseModel):
    customer_name: str = Field(min_length=1, max_length=80)
    table_no: int = Field(ge=1, le=500)
    notes: str = Field(default="", max_length=500)
    items: List[CartLine] = Field(min_length=1)
class StatusUpdate(BaseModel):
    status: str

@app.get("/")
def home(): return FileResponse(WEB / "index.html")
@app.get("/admin")
def admin(): return FileResponse(WEB / "admin.html")
@app.get("/api/menu")
def menu():
    with connect() as c: rows = c.execute("SELECT * FROM menu_items WHERE is_available=1 ORDER BY category,name").fetchall()
    return [dict(x) for x in rows]
@app.get("/api/admin/menu")
def admin_menu():
    with connect() as c: rows = c.execute("SELECT * FROM menu_items ORDER BY id DESC").fetchall()
    return [dict(x) for x in rows]
@app.post("/api/admin/menu")
def add_item(item: Item):
    with connect() as c:
        cur = c.execute("INSERT INTO menu_items(name,description,category,price,image_url,is_available) VALUES(?,?,?,?,?,?)", (item.name,item.description,item.category,item.price,item.image_url,int(item.is_available)))
    return {"ok": True, "id": cur.lastrowid}
@app.put("/api/admin/menu/{item_id}")
def edit_item(item_id: int, item: Item):
    with connect() as c: cur = c.execute("UPDATE menu_items SET name=?,description=?,category=?,price=?,image_url=?,is_available=? WHERE id=?", (item.name,item.description,item.category,item.price,item.image_url,int(item.is_available),item_id))
    if cur.rowcount == 0: raise HTTPException(404, "Menu item not found")
    return {"ok": True}
@app.delete("/api/admin/menu/{item_id}")
def delete_item(item_id: int):
    with connect() as c: cur = c.execute("DELETE FROM menu_items WHERE id=?", (item_id,))
    if cur.rowcount == 0: raise HTTPException(404, "Menu item not found")
    return {"ok": True}

@app.get("/api/admin/tables")
def tables():
    with connect() as c: rows = c.execute("SELECT * FROM restaurant_tables ORDER BY table_no").fetchall()
    return [dict(x) for x in rows]
@app.get("/api/admin/tables/{table_no}/qr")
def table_qr(table_no: int, request: Request):
    with connect() as c: row = c.execute("SELECT * FROM restaurant_tables WHERE table_no=? AND is_active=1", (table_no,)).fetchone()
    if not row: raise HTTPException(404, "Table not found")
    base = PUBLIC_BASE_URL or str(request.base_url).rstrip("/")
    target = f"{base}/?table={table_no}"
    img = qrcode.make(target)
    buf = io.BytesIO(); img.save(buf, format="PNG"); buf.seek(0)
    return StreamingResponse(buf, media_type="image/png", headers={"Content-Disposition": f'inline; filename="table-{table_no}-qr.png"'})

@app.post("/api/orders")
def create_order(order: NewOrder):
    with connect() as c:
        table = c.execute("SELECT table_no FROM restaurant_tables WHERE table_no=? AND is_active=1", (order.table_no,)).fetchone()
        if not table: raise HTTPException(400, "Invalid or inactive table")
        ids = [x.item_id for x in order.items]
        if len(ids) != len(set(ids)): raise HTTPException(400, "Duplicate cart items")
        placeholders = ",".join("?" for _ in ids)
        rows = c.execute(f"SELECT id,name,price,is_available FROM menu_items WHERE id IN ({placeholders})", ids).fetchall()
        by_id = {r['id']: r for r in rows}
        if len(by_id) != len(ids): raise HTTPException(400, "One or more menu items no longer exist")
        total = 0; order_lines = []
        for line in order.items:
            item = by_id[line.item_id]
            if not item['is_available']: raise HTTPException(400, f"{item['name']} is currently unavailable")
            total += float(item['price']) * line.quantity
            order_lines.append((line.item_id, item['name'], line.quantity, float(item['price'])))
        code = f"OD-{datetime.now().strftime('%y%m%d')}-{os.urandom(3).hex().upper()}"
        cur = c.execute("INSERT INTO orders(order_code,customer_name,table_no,notes,total,status,created_at) VALUES(?,?,?,?,?,'New',?)", (code, order.customer_name.strip(), order.table_no, order.notes, total, datetime.now().isoformat(timespec='seconds')))
        oid = cur.lastrowid
        c.executemany("INSERT INTO order_items(order_id,menu_item_id,item_name,quantity,unit_price) VALUES(?,?,?,?,?)", [(oid,*x) for x in order_lines])
    return {"ok": True, "order_id": oid, "order_code": code, "total": round(total,2)}


@app.get("/api/orders/{order_code}")
def track_order(order_code: str):
    with connect() as c:
        order = c.execute("SELECT order_code, customer_name, table_no, total, status, created_at FROM orders WHERE order_code=?", (order_code,)).fetchone()
        if not order:
            raise HTTPException(404, "Order not found")
        items = c.execute("SELECT item_name, quantity, unit_price FROM order_items WHERE order_id=(SELECT id FROM orders WHERE order_code=?)", (order_code,)).fetchall()
    result = dict(order)
    result["items"] = [dict(x) for x in items]
    return result

@app.get("/api/admin/orders")
def admin_orders():
    with connect() as c:
        orders = c.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 200").fetchall()
        result=[]
        for o in orders:
            d=dict(o); d['items']=[dict(x) for x in c.execute("SELECT item_name,quantity,unit_price FROM order_items WHERE order_id=?", (o['id'],)).fetchall()]
            result.append(d)
    return result
@app.patch("/api/admin/orders/{order_id}/status")
def update_order_status(order_id: int, body: StatusUpdate):
    allowed={"New","Accepted","Preparing","Ready","Completed","Rejected"}
    if body.status not in allowed: raise HTTPException(400, "Invalid order status")
    with connect() as c: cur=c.execute("UPDATE orders SET status=? WHERE id=?", (body.status,order_id))
    if cur.rowcount == 0: raise HTTPException(404, "Order not found")
    return {"ok": True}
