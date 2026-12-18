"""Deterministic synthetic e-commerce data. No real customer data."""
import csv, random
from datetime import date, timedelta
from pathlib import Path

FIRST = ["Ava","Liam","Maya","Noah","Zoe","Eli","Ivy","Omar","Nina","Raj","Sara","Ben","Lena","Kiran","Tara"]
LAST = ["Patel","Garcia","Kim","Smith","Johnson","Ali","Brown","Lee","Sharma","Davis"]
CITIES = [("Austin","TX"),("Leander","TX"),("Dallas","TX"),("Seattle","WA"),("Denver","CO"),("Chicago","IL")]
PRODUCTS = [
    (1,"Wireless Headphones","Electronics",79.99),(2,"Yoga Mat","Fitness",34.50),
    (3,"Coffee Beans 1kg","Grocery",18.75),(4,"Desk Lamp","Home",42.00),
    (5,"Running Shoes","Fitness",119.00),(6,"Notebook Pack","Office",12.99),
    (7,"Water Bottle","Fitness",22.00),(8,"Bluetooth Speaker","Electronics",59.99),
]

def generate(out_dir: Path, n_customers=60, n_orders=400, seed=42):
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    customers = []
    for i in range(1, n_customers + 1):
        city, state = rng.choice(CITIES)
        customers.append({
            "customer_id": i,
            "first_name": rng.choice(FIRST), "last_name": rng.choice(LAST),
            "email": f"customer{i}@example.com", "city": city, "state": state,
            "segment": rng.choice(["consumer","consumer","consumer","business"]),
            "updated_at": "2026-01-01",
        })
    orders, items = [], []
    start = date(2026, 1, 1)
    item_id = 1
    for oid in range(1, n_orders + 1):
        odate = start + timedelta(days=rng.randint(0, 89))
        status = rng.choices(["completed","completed","completed","cancelled","refunded"], k=1)[0]
        orders.append({
            "order_id": oid, "customer_id": rng.randint(1, n_customers),
            "order_date": odate.isoformat(), "status": status,
            "channel": rng.choice(["web","mobile","store"]),
            "updated_at": odate.isoformat(),
        })
        for _ in range(rng.randint(1, 3)):
            pid, _name, _cat, price = rng.choice(PRODUCTS)
            qty = rng.randint(1, 3)
            items.append({
                "order_item_id": item_id, "order_id": oid, "product_id": pid,
                "quantity": qty, "unit_price": price,
                "discount_pct": rng.choice([0, 0, 0, 0.05, 0.10]),
            })
            item_id += 1
    # A deliberate duplicate + a bad row, so staging/quality logic has something real to catch.
    orders.append(dict(orders[0]))
    items.append({"order_item_id": item_id, "order_id": 999999, "product_id": 1,
                  "quantity": 1, "unit_price": 79.99, "discount_pct": 0})
    for name, rows in [("raw_customers", customers), ("raw_orders", orders),
                       ("raw_order_items", items),
                       ("raw_products", [dict(zip(
                           ["product_id","product_name","category","list_price"], p)) for p in PRODUCTS])]:
        with open(out_dir / f"{name}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    return {"customers": len(customers), "orders": len(orders), "order_items": len(items)}

if __name__ == "__main__":
    print(generate(Path(__file__).resolve().parents[1] / "data" / "raw"))
