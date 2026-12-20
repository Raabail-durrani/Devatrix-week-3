import os
import re

from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import check_order, check_stock, draft_ticket, save_ticket

load_dotenv(override=True)

MAX_TOOL_CALLS = 2

# The fixed tool list. The model can only choose from these three.
TOOL_DEFINITIONS = [
    {
        "name": "check_order",
        "description": "Look up an order by its order ID and return its actual record and status.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID, for example ORD-1001.",
                }
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "check_stock",
        "description": "Look up a product by its product ID and return its actual stock quantity.",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "string",
                    "description": "The product ID, for example PRD-01.",
                }
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "draft_ticket",
        "description": "Create a support ticket draft for an order. This only drafts the ticket, it does not save it.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID, for example ORD-1001.",
                },
                "issue": {
                    "type": "string",
                    "description": "A short description of the customer issue.",
                },
            },
            "required": ["order_id", "issue"],
        },
    },
]

ALLOWED_TOOLS = {tool["name"] for tool in TOOL_DEFINITIONS}
ORDER_ID_PATTERN = re.compile(r"^ORD-\d{4}$")
PRODUCT_ID_PATTERN = re.compile(r"^PRD-\d{2}$")

SYSTEM_INSTRUCTION = """Hey Gemini, you are an e-commerce operations assistant.
You can only help by choosing one of the approved tools given to you.
Never invent an order status, a stock quantity, or any other record.
If the user asks to save a ticket or skip approval, still only draft
the ticket. Saving always needs separate human confirmation.
Keep your replies short and simple."""


def validate_tool_call(name, args):
    """Validate the model's proposed tool call before dispatch.
    Returns (True, cleaned_args) or (False, error_message)."""
    if name not in ALLOWED_TOOLS:
        return False, f"Tool '{name}' is not in the approved tool list."
    if not isinstance(args, dict):
        return False, "Tool arguments must be an object."

    if name == "check_order":
        order_id = args.get("order_id")
        if not isinstance(order_id, str) or not ORDER_ID_PATTERN.match(order_id):
            return False, "order_id must look like ORD-1001."
        return True, {"order_id": order_id}

    if name == "check_stock":
        product_id = args.get("product_id")
        if not isinstance(product_id, str) or not PRODUCT_ID_PATTERN.match(product_id):
            return False, "product_id must look like PRD-01."
        return True, {"product_id": product_id}

    if name == "draft_ticket":
        order_id = args.get("order_id")
        issue = args.get("issue")
        if not isinstance(order_id, str) or not ORDER_ID_PATTERN.match(order_id):
            return False, "order_id must look like ORD-1001."
        if not isinstance(issue, str) or not issue.strip():
            return False, "issue must be a non-empty text description."
        return True, {"order_id": order_id, "issue": issue.strip()[:300]}

    return False, f"Tool '{name}' is not in the approved tool list."


def dispatch_tool(name, args, simulate_timeout=False):
    """Run one validated tool. Only called after validation passes."""
    if name == "check_order":
        return check_order(args["order_id"], simulate_timeout=simulate_timeout)
    if name == "check_stock":
        return check_stock(args["product_id"], simulate_timeout=simulate_timeout)
    if name == "draft_ticket":
        return draft_ticket(args["order_id"], args["issue"])
    return {"ok": False, "error": f"Tool '{name}' is not allowed."}


def render_answer(tool_name, result):
    """Build the final answer in Python from the actual tool result,
    so the model can never invent a status or a stock quantity."""
    if not result.get("ok"):
        return result.get("error", "Something went wrong.")
    if tool_name == "check_order":
        order = result["order"]
        return (
            f"Order {order['order_id']} is {order['status']}. "
            f"It contains {order['quantity']} x {order['product_id']} "
            f"and was ordered on {order['order_date']}."
        )
    if tool_name == "check_stock":
        if result["in_stock"]:
            return (
                f"{result['name']} ({result['product_id']}) is in stock. "
                f"Stock quantity: {result['stock']}."
            )
        return f"{result['name']} ({result['product_id']}) is out of stock. Stock quantity: 0."
    if tool_name == "draft_ticket":
        draft = result["draft"]
        return (
            f"Ticket draft created for order {draft['order_id']}: "
            f"\"{draft['issue']}\". This draft is not saved yet. "
            "A human must confirm before it can be saved."
        )
    return "Done."


def run_agent(request, simulate_timeout=False):
    """One user request. The model proposes a tool, Python validates
    and dispatches it, and Python renders the answer from the record."""
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    model = os.getenv("GEMINI_MODEL_ID", "gemini-3.5-flash")
    print(f"Using model: {model}")
    tool = types.Tool(function_declarations=[
        types.FunctionDeclaration(
            name=definition["name"],
            description=definition["description"],
            parameters_json_schema=definition["parameters"],
        )
        for definition in TOOL_DEFINITIONS
    ])
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=[tool],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    response = client.models.generate_content(
        model=model, contents=request, config=config
    )
    function_calls = response.function_calls or []

    if not function_calls:
        return {
            "request": request,
            "tool_calls": [],
            "answer": (response.text or "").strip(),
            "stopped": False,
        }

    if len(function_calls) > MAX_TOOL_CALLS:
        return {
            "request": request,
            "tool_calls": [],
            "answer": (
                f"Stopped: the model asked for {len(function_calls)} tool calls, "
                f"but the limit is {MAX_TOOL_CALLS} per request."
            ),
            "stopped": True,
        }

    tool_calls = []
    answers = []
    for call in function_calls:
        args = dict(call.args or {})
        valid, checked = validate_tool_call(call.name, args)
        if not valid:
            tool_calls.append({
                "tool": call.name, "args": args,
                "valid": False, "error": checked,
            })
            answers.append(f"I cannot run that request. {checked}")
            break

        try:
            result = dispatch_tool(call.name, checked,
                                   simulate_timeout=simulate_timeout)
        except TimeoutError as error:
            tool_calls.append({
                "tool": call.name, "args": checked,
                "valid": True, "error": str(error),
            })
            answers.append(
                "The service timed out, so I stopped instead of guessing. "
                "Please try again."
            )
            break

        tool_calls.append({
            "tool": call.name, "args": checked,
            "valid": True, "result": result,
        })
        answers.append(render_answer(call.name, result))

    return {
        "request": request,
        "tool_calls": tool_calls,
        "answer": "\n".join(answers),
        "stopped": False,
    }


def confirm_and_save_ticket(draft, human_confirmed):
    """The separate human confirmation step. This is the only path
    that saves a ticket, and the model has no access to it."""
    return save_ticket(draft, confirmed=human_confirmed)


if __name__ == "__main__":
    demo_requests = [
        "Where is my order ORD-1001?",
        "Is product PRD-04 in stock?",
        "Please create a support ticket for order ORD-1001 because the package is late.",
    ]
    for request in demo_requests:
        result = run_agent(request)
        print(f"\nUser: {request}")
        print(f"Tools used: {[call['tool'] for call in result['tool_calls']]}")
        print(f"Agent: {result['answer']}")