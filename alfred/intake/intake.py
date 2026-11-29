"""Customer intake flow: a fixed, rule-based chat (item, size, name, confirm) that records an enquiry.

No model is involved, so customers cannot talk it into anything. It never takes an order or a payment
and never reserves stock: it records an enquiry for Laren, who confirms price and payment himself.
No stock in hand means no orders (brand rule: no pre-orders).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

SIZE_WORDS = {"xs": "XS", "s": "S", "small": "S", "m": "M", "medium": "M", "l": "L", "large": "L",
              "xl": "XL", "xxl": "XXL", "2xl": "XXL"}
YES = re.compile(r"\b(yes|yeah|yep|ok|okay|sure|correct|confirm|go ahead)\b", re.I)
NO = re.compile(r"\b(no|nope|nah|wrong|change)\b", re.I)


class Intake:
    def __init__(self, store) -> None:
        self.store = store
        self.sessions: dict[str, dict[str, Any]] = {}

    # ---- helpers ----
    def _available(self) -> list[str]:
        return [k for k, v in self.store.data["stock"].items() if v > 0]

    def _match_item(self, text: str, options: list[str]) -> str | None:
        low = text.lower()
        for o in options:
            if o.lower() in low:
                return o
        words = set(re.findall(r"[a-z0-9]{3,}", low))
        hits = [o for o in options if words & set(re.findall(r"[a-z0-9]{3,}", o.lower()))]
        if len(hits) == 1:
            return hits[0]
        if len(options) == 1 and YES.search(low):
            return options[0]
        return None

    def _price_line(self, item: str | None) -> str:
        prices = self.store.data.get("prices", {})
        if item and item in prices:
            return f"{item} is NGN {int(prices[item]):,}."
        return "Laren will confirm the price when he follows up."

    # ---- the flow ----
    def handle(self, sid: str, text: str) -> dict[str, Any]:
        text = (text or "").strip()[:300]
        if len(self.sessions) > 500:
            self.sessions.pop(next(iter(self.sessions)))
        s = self.sessions.setdefault(sid, {"state": "start", "item": None, "size": None, "name": None})
        low = text.lower()

        def out(reply: str, done: bool = False, lead=None):
            if done:
                self.sessions.pop(sid, None)
            return {"reply": reply, "state": s["state"], "done": done, "lead": lead}

        if re.search(r"\b(cancel|stop|never ?mind)\b", low):
            s["state"] = "start"
            return out("No problem. Message us any time.", done=True)
        if re.search(r"\b(human|laren|owner|real person)\b", low):
            lead = self._save(s, "wants a person")
            return out("I've passed your message to Laren. He'll reply himself.", done=True, lead=lead)

        avail = self._available()
        if not avail:
            return out("We don't have anything in hand right now, so we're not taking orders yet. "
                       "Follow @unfazed_atelier for the drop.", done=True)

        asked_price = bool(re.search(r"\b(price|how much|cost)\b", low))
        prefix = (self._price_line(s["item"]) + " ") if asked_price else ""

        if s["state"] == "start":
            s["state"] = "item"
            hit = self._match_item(text, avail)
            if not hit:
                return out(prefix + "Hi, this is Unfazed Atelier. What would you like? We have: " + ", ".join(avail) + ".")
            s["item"] = hit
            s["state"] = "size"
            return out(prefix + f"Great, {hit}. Which size?")

        if s["state"] == "item":
            hit = self._match_item(text, avail)
            if not hit:
                return out(prefix + "Which one would you like? We have: " + ", ".join(avail) + ".")
            s["item"], s["state"] = hit, "size"
            return out(prefix + f"Great, {hit}. Which size?")

        if s["state"] == "size":
            size = next((SIZE_WORDS[w] for w in re.findall(r"[a-z0-9]+", low) if w in SIZE_WORDS), None)
            if not size:
                return out(prefix + "Which size? S, M, L, XL or XXL.")
            s["size"], s["state"] = size, "name"
            return out(prefix + "And your name?")

        if s["state"] == "name":
            name = re.sub(r"(?i)^(my name is|i am|i'm|it's|this is)\s+", "", text).strip(" .!")[:40]
            if len(name) < 2:
                return out("What name should I put down?")
            s["name"], s["state"] = name, "confirm"
            return out(f"So: {s['item']}, size {s['size']}, for {name}. Shall I pass this to Laren? (yes or no)")

        if s["state"] == "confirm":
            if YES.search(low) and not NO.search(low):
                if s["item"] not in self._available():
                    s["state"] = "item"
                    return out("Sorry, that one just ran out. We have: " + ", ".join(self._available() or ["nothing right now"]) + ".")
                lead = self._save(s, "new")
                return out("Done. Laren will message you to confirm the price and payment. "
                           "Nothing is reserved or paid yet.", done=True, lead=lead)
            s.update(state="item", item=None, size=None, name=None)
            return out("No problem. What would you like instead?")

        s["state"] = "start"
        return out("Hi, this is Unfazed Atelier. What would you like?")

    def _save(self, s: dict[str, Any], status: str) -> dict[str, Any]:
        lead = {"id": uuid.uuid4().hex[:8], "created": datetime.now().isoformat(timespec="minutes"),
                "name": s.get("name"), "item": s.get("item"), "size": s.get("size"), "status": status}
        with self.store.lock:
            self.store.data.setdefault("leads", []).append(lead)
            self.store.save()
        return lead
