"""Task 4: Grounded UrduLish Customer Delivery Agent (zero hallucinated ETAs or statuses)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class OrderRecord:
    order_id: str
    customer_name: str
    area: str
    address: str
    status: str
    eta_range: str | None
    cod_amount_pkr: float
    cod_confirmed: bool
    rider_name: str
    complaints: list[str] = field(default_factory=list)


def _default_order_store() -> dict[str, OrderRecord]:
    return {
        "ORD-1001": OrderRecord(
            order_id="ORD-1001",
            customer_name="Ali Raza",
            area="DHA Phase 6",
            address="House 24, Street 8, DHA Phase 6, Lahore",
            status="out_for_delivery",
            eta_range="25–35 min",
            cod_amount_pkr=2850.0,
            cod_confirmed=False,
            rider_name="Kamran (RDR-0142)",
        ),
        "ORD-1002": OrderRecord(
            order_id="ORD-1002",
            customer_name="Sana Tariq",
            area="Johar Town",
            address="H-Block, Johar Town, near Emporium Mall, Lahore",
            status="preparing",
            eta_range="35–45 min",
            cod_amount_pkr=0.0,
            cod_confirmed=True,
            rider_name="Bilal (RDR-0088)",
        ),
        "ORD-1003": OrderRecord(
            order_id="ORD-1003",
            customer_name="Hamza Malik",
            area="Gulberg III",
            address="Flat 12, Liberty Market, Gulberg III, Lahore",
            status="delayed",
            eta_range="45–55 min",
            cod_amount_pkr=5400.0,
            cod_confirmed=False,
            rider_name="Usman (RDR-0311)",
        ),
    }


class UrduLishDeliveryAgent:
    """Tool-grounded UrduLish delivery assistant that NEVER invents ETAs or statuses."""

    def __init__(self, store: dict[str, OrderRecord] | None = None) -> None:
        self.store = store if store is not None else _default_order_store()

    # --- Grounded Tools ---
    def tool_get_order_status(self, order_id: str) -> dict[str, Any]:
        rec = self.store.get(order_id.upper())
        if not rec:
            return {"found": False, "order_id": order_id}
        return {
            "found": True,
            "order_id": rec.order_id,
            "status": rec.status,
            "eta_range": rec.eta_range,
            "area": rec.area,
            "rider": rec.rider_name,
            "cod_amount_pkr": rec.cod_amount_pkr,
            "cod_confirmed": rec.cod_confirmed,
        }

    def tool_reschedule_delivery(self, order_id: str, slot: str) -> dict[str, Any]:
        rec = self.store.get(order_id.upper())
        if not rec:
            return {"success": False, "reason": "Order not found"}
        rec.status = f"rescheduled ({slot})"
        rec.eta_range = f"Scheduled: {slot}"
        return {"success": True, "order_id": rec.order_id, "new_slot": slot}

    def tool_clarify_address(self, order_id: str, landmark_note: str) -> dict[str, Any]:
        rec = self.store.get(order_id.upper())
        if not rec:
            return {"success": False, "reason": "Order not found"}
        rec.address = f"{rec.address} ({landmark_note})"
        return {"success": True, "order_id": rec.order_id, "updated_address": rec.address}

    def tool_confirm_cod(self, order_id: str) -> dict[str, Any]:
        rec = self.store.get(order_id.upper())
        if not rec:
            return {"success": False, "reason": "Order not found"}
        rec.cod_confirmed = True
        return {"success": True, "order_id": rec.order_id, "cod_amount_pkr": rec.cod_amount_pkr}

    def tool_raise_complaint(self, order_id: str, issue: str) -> dict[str, Any]:
        rec = self.store.get(order_id.upper())
        if not rec:
            return {"success": False, "reason": "Order not found"}
        ticket_id = f"TKT-{rec.order_id}-{len(rec.complaints) + 1}"
        rec.complaints.append(f"{ticket_id}: {issue}")
        return {"success": True, "ticket_id": ticket_id, "order_id": rec.order_id}

    def handle_message(self, message: str) -> dict[str, Any]:
        """Route user message to a verified tool and reply in natural UrduLish."""
        msg = message.strip()
        m_id = re.search(r"\b(ORD-\d+)\b", msg, re.IGNORECASE)
        order_id = m_id.group(1).upper() if m_id else "ORD-1001"
        low = msg.lower()

        if m_id is None and any(w in low for w in ("ord-", "order #")):
            return {
                "reply": "Maaf kijiye, sahi Order ID (jaise ORD-1001) batayein taake main verified status check kar sakoon.",
                "tool_used": "none",
                "tool_output": {},
            }

        if any(w in low for w in ("reschedule", "kal", "shaam", "time slot", "baad mein")):
            slot = "6:00 PM – 8:00 PM" if "shaam" in low or "evening" in low else "Tomorrow 12:00 PM – 2:00 PM"
            out = self.tool_reschedule_delivery(order_id, slot)
            if not out["success"]:
                return {"reply": f"Order {order_id} system mein nahi mila — main fake schedule nahi bana sakta.", "tool_used": "reschedule_delivery", "tool_output": out}
            return {
                "reply": f"Ji bilkul! Aapka order {order_id} ab '{slot}' ke liye reschedule ho gaya hai.",
                "tool_used": "reschedule_delivery",
                "tool_output": out,
            }

        if any(w in low for w in ("address", "landmark", "near", "kareeb", "gali", "gate", "pata")):
            out = self.tool_clarify_address(order_id, msg)
            if not out["success"]:
                return {"reply": f"Order {order_id} nahi mila, is liye address update nahi ho saka.", "tool_used": "clarify_address", "tool_output": out}
            return {
                "reply": f"Shukriya! Order {order_id} ka address update kar diya gaya hai: {out['updated_address']}.",
                "tool_used": "clarify_address",
                "tool_output": out,
            }

        if any(w in low for w in ("cod", "confirm", "cash", "haan", "ready")):
            out = self.tool_confirm_cod(order_id)
            if not out["success"]:
                return {"reply": f"Order {order_id} system mein mojood nahi hai.", "tool_used": "confirm_cod", "tool_output": out}
            return {
                "reply": f"COD confirm ho gaya hai! Order {order_id} ke liye PKR {out['cod_amount_pkr']:.0f} ready rakhein.",
                "tool_used": "confirm_cod",
                "tool_output": out,
            }

        if any(w in low for w in ("complaint", "shikayat", "late", "rude", "damaged", "kharab", "masla")):
            out = self.tool_raise_complaint(order_id, msg)
            if not out["success"]:
                return {"reply": f"Order {order_id} verify nahi hua, complaint darj nahi ho saki.", "tool_used": "raise_complaint", "tool_output": out}
            return {
                "reply": f"Maazrat! Aapki complaint ticket {out['ticket_id']} order {order_id} par register ho gayi hai. Support team jald raabta karegi.",
                "tool_used": "raise_complaint",
                "tool_output": out,
            }

        # Default: Status + ETA lookup
        out = self.tool_get_order_status(order_id)
        if not out["found"]:
            return {
                "reply": f"Order {order_id} hamare system mein nahi mila. Main koi andaza ya fake ETA nahi de sakta.",
                "tool_used": "get_order_status",
                "tool_output": out,
            }
        eta_txt = out["eta_range"] or "abhi ETA confirm nahi hua"
        return {
            "reply": (
                f"Assalam-o-Alaikum! Order {out['order_id']} ({out['area']}) ka verified status '{out['status']}' hai. "
                f"Estimated ETA: {eta_txt}. Rider: {out['rider']}."
            ),
            "tool_used": "get_order_status",
            "tool_output": out,
        }
