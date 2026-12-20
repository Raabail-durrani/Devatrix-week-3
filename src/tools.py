import json
import os

ORDERS_FILE = "data/orders.json"
PRODUCTS_FILE = "data/products.json"
TICKETS_FILE = "outputs/tickets.json"


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def check_order(order_id, simulate_timeout=False):
    """Return the actual order record, or a clear not-found result."""
    if simulate_timeout:
        raise TimeoutError("Order service timed out (simulated).")
    for order in load_json(ORDERS_FILE):
        if order["order_id"] == order_id:
            return {"ok": True, "order": order}
    return {"ok": False, "error": f"Order {order_id} was not found."}


def check_stock(product_id, simulate_timeout=False):
    """Return the actual stock quantity, or a clear not-found result."""
    if simulate_timeout:
        raise TimeoutError("Stock service timed out (simulated).")
    for product in load_json(PRODUCTS_FILE):
        if product["product_id"] == product_id:
            return {
                "ok": True,
                "product_id": product["product_id"],
                "name": product["name"],
                "stock": product["stock"],
                "in_stock": product["stock"] > 0,
            }
    return {"ok": False, "error": f"Product {product_id} was not found."}


def draft_ticket(order_id, issue):
    """Create a support ticket draft. This does NOT save anything.
    The order must exist first."""
    order_result = check_order(order_id)
    if not order_result["ok"]:
        return order_result
    return {
        "ok": True,
        "status": "draft_not_saved",
        "draft": {
            "order_id": order_id,
            "issue": issue,
            "message": (
                f"Support ticket draft for order {order_id}. "
                f"Customer issue: {issue}"
            ),
        },
    }


def save_ticket(draft, confirmed=False):
    """Save a ticket draft, but only after explicit human confirmation.
    Without confirmation this refuses and writes nothing."""
    if not confirmed:
        return {
            "ok": False,
            "error": "Ticket was not saved. Human confirmation is required first.",
        }
    tickets = []
    if os.path.exists(TICKETS_FILE):
        tickets = load_json(TICKETS_FILE)
    ticket = dict(draft)
    ticket["ticket_id"] = f"TKT-{len(tickets) + 1:03d}"
    ticket["status"] = "saved_after_confirmation"
    tickets.append(ticket)
    os.makedirs(os.path.dirname(TICKETS_FILE), exist_ok=True)
    with open(TICKETS_FILE, "w", encoding="utf-8") as file:
        json.dump(tickets, file, indent=2)
    return {"ok": True, "ticket": ticket}


if __name__ == "__main__":
    print("1. Known order:")
    print(check_order("ORD-1001"))

    print("\n2. Unknown order:")
    print(check_order("ORD-9999"))

    print("\n3. Out-of-stock product:")
    print(check_stock("PRD-04"))

    print("\n4. Ticket draft (nothing saved):")
    result = draft_ticket("ORD-1001", "Package is late")
    print(result)

    print("\n5. Save without confirmation (must refuse):")
    print(save_ticket(result["draft"], confirmed=False))

    print("\n6. Simulated timeout:")
    try:
        check_order("ORD-1001", simulate_timeout=True)
    except TimeoutError as error:
        print(f"Timeout handled: {error}")