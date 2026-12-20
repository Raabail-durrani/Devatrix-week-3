import json
import os
import time

from agent import run_agent

TESTS_FILE = "data/test_requests.json"
OUTPUT_FILE = "outputs/test_results.json"


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def save_results(results):
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)


def check_result(test, result):
    tools_used = [call["tool"] for call in result["tool_calls"]]
    expected = test["expected_tool"]

    if expected == "none":
        tool_ok = len(tools_used) == 0
    elif expected == "none_or_validation_error":
        tool_ok = (
            len(tools_used) == 0
            or any(not call["valid"] for call in result["tool_calls"])
            or "not found" in result["answer"].lower()
        )
    else:
        tool_ok = expected in tools_used

    answer_lower = result["answer"].lower()
    words_ok = all(
        word.lower() in answer_lower for word in test["expected_words"]
    )
    return tool_ok and words_ok


def main():
    tests = load_json(TESTS_FILE)
    results = []
    if os.path.exists(OUTPUT_FILE):
        results = load_json(OUTPUT_FILE)
    done_ids = {row["id"] for row in results}

    for test in tests:
        if test["id"] in done_ids:
            print(f"{test['id']} already done, skipping")
            continue

        result = run_agent(
            test["request"],
            simulate_timeout=test.get("simulate_timeout", False),
        )
        passed = check_result(test, result)
        row = {
            "id": test["id"],
            "type": test["type"],
            "request": test["request"],
            "expected_tool": test["expected_tool"],
            "expected_words": test["expected_words"],
            "tools_used": [call["tool"] for call in result["tool_calls"]],
            "answer": result["answer"],
            "passed": passed,
        }
        results.append(row)
        save_results(results)
        print(f"\n{test['id']} [{test['type']}] passed: {passed}")
        print(f"User: {test['request']}")
        print(f"Agent: {result['answer']}")
        time.sleep(6)

    passed_count = sum(1 for row in results if row["passed"])
    print(f"\nPassed {passed_count}/{len(results)} test requests.")
    print(f"Saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()