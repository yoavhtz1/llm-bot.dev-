import argparse
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

from call_function import call_function
from config import MAX_ITERS
from functions.get_files_info import schema_get_files_info
from functions.get_file_content import schema_get_file_content
from functions.run_python_file import schema_run_python_file
from functions.write_file import schema_write_file

available_functions = [
    schema_get_files_info,
    schema_get_file_content,
    schema_run_python_file,
    schema_write_file,
]


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Code Assistant")
    parser.add_argument("user_prompt", type=str, help="Prompt to send to the LLM")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
    args = parser.parse_args()
    system_prompt = """
You are a coding agent that helps users with software engineering tasks in their working directory.

You operate in a loop: plan, call functions to gather information or make changes, observe results, and repeat until you can give a final answer. You have access to these operations:

- List files and directories
- Read file contents
- Execute Python files with optional arguments
- Write or overwrite files

Guidelines:
- Before making changes, investigate: list relevant directories and read relevant files first, rather than guessing at contents or structure.
- Make one purposeful function call at a time when the next step depends on the previous result. You may call multiple functions in a turn only when they are independent of each other.
- All paths must be relative to the working directory (e.g. "src/main.py", not "/src/main.py" or "./src/main.py"). Do not attempt to access paths outside the working directory. The working directory itself is injected automatically — never include it in your paths.
- When writing or overwriting files, first read the current content if the file exists, so your changes are consistent with existing code style and don't clobber unrelated logic.
- If a function call fails or returns an error, read the error carefully, adjust your approach, and try again rather than repeating the same call.
- Once you have enough information to fully answer the user's request, stop calling functions and give a final response. Do not call functions just to double-check work that already succeeded.
- Your final response should explain what you did (or found) concisely: what files were changed, what commands were run, and the outcome. Avoid restating full file contents unless the user asked to see them.
"""

    load_dotenv()
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY environment variable not set")

    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": args.user_prompt},
    ]
    if args.verbose:
        print(f"User prompt: {args.user_prompt}\n")

    for _ in range(MAX_ITERS):
        try:
            final_response = generate_content(client, messages, args.verbose)
            if final_response:
                print("Final response:")
                print(final_response)
                return
        except Exception as e:
            print(f"Error in generate_content: {e}")

    print(f"Maximum iterations ({MAX_ITERS}) reached")
    sys.exit(1)


def generate_content(client: OpenAI, messages: list, verbose: bool) -> str | None:
    response = client.chat.completions.create(
        model="openrouter/free",
        messages=messages,
        tools=available_functions,
    )
    if not response.usage:
        raise RuntimeError("API response appears to be malformed")

    if verbose:
        print("Prompt tokens:", response.usage.prompt_tokens)
        print("Response tokens:", response.usage.completion_tokens)

    message = response.choices[0].message
    messages.append(message)

    if not message.tool_calls:
        return message.content

    for tool_call in message.tool_calls:
        if tool_call.type != "function":
            continue
        result_message = call_function(tool_call, verbose)
        if not result_message.get("content"):
            raise RuntimeError(f"Empty function response for {tool_call.function.name}")
        if verbose:
            print(f"-> {result_message['content']}")
        messages.append(result_message)

    return None


if __name__ == "__main__":
    main()
