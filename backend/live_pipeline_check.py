
import json

from app.orchestrator import process_user_request


def main():
    print("=" * 60)
    print("LOCALPILOT - LIVE PIPELINE TEST")
    print("=" * 60)

    user_request = input(
        "\nEnter your request: "
    ).strip()

    if not user_request:
        print("Please enter a valid request.")
        return

    print("\nProcessing request...")
    print("Contacting Groq and executing approved tools.\n")

    result = process_user_request(user_request)

    print("=" * 60)
    print("TASK SUMMARY")
    print("=" * 60)

    print(f"Task ID       : {result.task_id}")
    print(f"Task Status   : {result.status.value}")
    print(f"Task Type     : {result.plan.task_type.value if result.plan else 'Unavailable'}")

    if result.plan:
        print(
            f"Actions Planned: {len(result.plan.actions)}"
        )

        print("\nPLANNING SUMMARY:")
        print(result.plan.reasoning_summary)

        print("\nPLANNED ACTIONS:")

        for index, action in enumerate(
            result.plan.actions,
            start=1,
        ):
            print(f"\nAction {index}")
            print(f"Tool        : {action.tool_name.value}")
            print(f"Description : {action.description}")
            print(
                "Arguments   : "
                f"{json.dumps(action.arguments, indent=2)}"
            )

    print("\nEXECUTION RESULTS:")

    for index, tool_result in enumerate(
        result.results,
        start=1,
    ):
        print(f"\nResult {index}")
        print(f"Success : {tool_result.get('success')}")
        print(f"Tool    : {tool_result.get('tool_name')}")

        if tool_result.get("success"):
            print("Data:")
            print(
                json.dumps(
                    tool_result.get("data"),
                    indent=2,
                    default=str,
                )
            )
        else:
            print(f"Error Code    : {tool_result.get('error_code')}")
            print(f"Error Message : {tool_result.get('error_message')}")

    if result.error_message:
        print("\nTASK ERROR:")
        print(result.error_message)

    print("\n" + "=" * 60)
    print("LIVE PIPELINE TEST FINISHED")
    print("=" * 60)


if __name__ == "__main__":
    main()
