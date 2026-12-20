from agent import confirm_and_save_ticket
from tools import draft_ticket

# Step 1: create a draft. This does not save anything.
result = draft_ticket("ORD-1001", "Package is late")
draft = result["draft"]
print("Draft created:", draft)
print("Status:", result["status"])

# Step 2: try saving without confirmation. This must be refused.
refused = confirm_and_save_ticket(draft, human_confirmed=False)
print("Save without confirmation:", refused)

# Step 3: a human confirms in Python. Only now is it saved.
saved = confirm_and_save_ticket(draft, human_confirmed=True)
print("Save with confirmation:", saved)