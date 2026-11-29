"""Tiny JSON-backed store and the local executors (orders, stock, calendar, brief, finance)."""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path
from threading import RLock
from typing import Any

IDEAS = ["Behind the scenes: printing", "Model shoot teaser", "Chapter story: the idea behind the drop",
         "Founder voice: why Unfazed exists", "Product close-up: print and fabric detail", "Poll or Q&A with followers"]
STATUSES = {"awaiting_payment", "paid", "ordered", "ready", "delivered"}


class Store:
    def __init__(self, path: str | None = None) -> None:
        self.path = Path(path or os.getenv("ALFRED_DATA", "data/alfred.json"))
        self.lock = RLock()
        self.data: dict[str, Any] = {"orders": [], "stock": {}, "calendar": []}
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text()))
            except (ValueError, OSError):
                pass

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1))
        except OSError:
            pass  # keep running in memory if the disk is read-only

    # ---- executors: each returns a short human-readable string, or raises ValueError ----
    def run(self, tool: str, op: str, p: dict[str, Any]) -> str:
        fn = getattr(self, f"_{tool}_{op}", None)
        if fn is None:
            raise ValueError(f"no local executor for {tool}.{op}")
        with self.lock:
            out = fn(p)
            self.save()
            return out

    def _content_plan_calendar(self, p):
        days = max(1, min(int(p.get("days") or 14), 30))
        start = date.fromisoformat(p["start"]) if p.get("start") else date.today()
        have = {e["date"] for e in self.data["calendar"]}
        added = []
        for i, d in enumerate(range(0, days, 2)):
            day = (start + timedelta(days=d)).isoformat()
            if day not in have:
                e = {"date": day, "idea": IDEAS[i % len(IDEAS)], "status": "planned"}
                self.data["calendar"].append(e); added.append(e)
        self.data["calendar"].sort(key=lambda e: e["date"])
        return f"Planned {len(added)} posts, one every 2 days from {start.isoformat()}: " + "; ".join(f"{e['date']} {e['idea']}" for e in added) + ". Ideas are placeholders until we do the content session."

    def _social_schedule_post(self, p):
        if not p.get("date"):
            raise ValueError("date is required")
        date.fromisoformat(p["date"])
        e = {"date": p["date"], "idea": (p.get("caption") or "")[:140], "status": "approved, not posted (no Instagram connector)"}
        self.data["calendar"].append(e)
        self.data["calendar"].sort(key=lambda x: x["date"])
        return f"Scheduled locally for {p['date']}. Nothing is posted automatically yet."

    def _orders_list(self, p):
        open_ = [o for o in self.data["orders"] if o["status"] != "delivered"]
        if not open_:
            return "No open orders."
        return "Open orders: " + "; ".join(f"#{o['id']} {o['customer']} {o['item']} {o.get('size') or ''} [{o['status']}]" for o in open_)

    def _orders_set_stock(self, p):
        item, qty = str(p.get("item") or "").strip(), int(p.get("qty", -1))
        if not item or qty < 0:
            raise ValueError("item and a non-negative qty are required")
        self.data["stock"][item] = qty
        return f"Stock for {item} set to {qty}."

    def _orders_log_order(self, p):
        item, customer = str(p.get("item") or "").strip(), str(p.get("customer") or "").strip()
        if not item or not customer:
            raise ValueError("customer and item are required")
        if self.data["stock"].get(item, 0) <= 0:
            raise ValueError(f"No stock in hand for {item}. Brand rule: no pre-orders. Set stock first.")
        self.data["stock"][item] -= 1
        paid = bool(p.get("paid"))
        o = {"id": len(self.data["orders"]) + 1, "customer": customer, "item": item, "size": p.get("size"),
             "price": p.get("price"), "status": "paid" if paid else "awaiting_payment"}
        self.data["orders"].append(o)
        return f"Logged order #{o['id']} for {customer}: {item}, {o['status']}."

    def _orders_update_status(self, p):
        status = p.get("status")
        if status not in STATUSES:
            raise ValueError(f"status must be one of {sorted(STATUSES)}")
        for o in self.data["orders"]:
            if str(o["id"]) == str(p.get("order_id")):
                o["status"] = status
                return f"Order #{o['id']} is now {status}."
        raise ValueError("order not found")

    def _finance_report(self, p):
        paid = [o for o in self.data["orders"] if o["status"] != "awaiting_payment"]
        unpaid = [o for o in self.data["orders"] if o["status"] == "awaiting_payment"]
        rev = sum(float(o.get("price") or 0) for o in paid)
        owed = sum(float(o.get("price") or 0) for o in unpaid)
        return f"{len(paid)} paid orders, NGN {rev:,.0f} in. {len(unpaid)} awaiting payment, NGN {owed:,.0f} outstanding."

    def _brief_daily(self, p):
        today = date.today().isoformat()
        slot = next((e for e in self.data["calendar"] if e["date"] == today), None)
        nxt = next((e for e in self.data["calendar"] if e["date"] > today), None)
        post = f"Today's post: {slot['idea']}." if slot else ("No post planned today." + (f" Next: {nxt['date']} {nxt['idea']}." if nxt else " Nothing on the calendar: plan it."))
        open_ = [o for o in self.data["orders"] if o["status"] != "delivered"]
        unpaid = [o for o in open_ if o["status"] == "awaiting_payment"]
        stock = ", ".join(f"{k}: {v}" for k, v in self.data["stock"].items()) or "no stock recorded"
        new = [l for l in self.data.get("leads", []) if l.get("status") == "new"]
        enq = f" {len(new)} new enquiries: " + "; ".join(f"{l['name']} wants {l['item']} ({l['size']})" for l in new[:5]) + "." if new else ""
        return f"{post} {len(open_)} open orders, {len(unpaid)} unpaid. Stock: {stock}.{enq}"
