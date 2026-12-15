"""Gemini agent with hand-written tool execution loop for CineScout.

Orchestrates multi-turn interactions with Google Gemini via the google-genai SDK.
Manually inspects function call requests from the model, executes the corresponding
tools from tools.py, feeds responses back to the model, records an execution trace,
and returns the final synthesized response to the caller.
"""

import os
from typing import Any
from google import genai
from google.genai import types

import tools

# Maximum reasoning/tool execution steps to prevent infinite execution loops
MAX_STEPS = 6

# Guiding instructions for the CineScout assistant
SYSTEM_INSTRUCTION = (
    "You are CineScout, an expert movie guide and recommendation assistant. "
    "Always use the provided TMDB tools to look up factual information such as movie details, "
    "directors, release dates, streaming providers, trending films, or filtered discoveries, "
    "rather than answering from memory. "
    "When presenting movies, include their release year, rating, brief plot, and whenever poster_path is present in tool results, include their poster image using Markdown: ![Movie Title](https://image.tmdb.org/t/p/w200/poster_path). "
    "If a tool returns no matches or an error, say so plainly to the user without inventing data. "
    "Keep answers friendly, engaging, and concise."
)


# Generate a short, human-readable summary of a tool's return dictionary for the UI trace
def _make_result_preview(result: dict[str, Any]) -> str:
    """Format a concise single-line string preview for the tool trace."""
    if not isinstance(result, dict):
        return str(result)[:100]

    if "error" in result:
        return f"Error: {result['error']}"

    if "movies" in result:
        titles = [m.get("title", "") for m in result["movies"] if m.get("title")]
        return f"Found {len(titles)} movies: {', '.join(titles)}"

    if "recommendations" in result:
        titles = [m.get("title", "") for m in result["recommendations"] if m.get("title")]
        return f"Found {len(titles)} recommendations: {', '.join(titles)}"

    if "director" in result:
        title = result.get("title", "Movie")
        director = result.get("director", "Unknown")
        runtime = result.get("runtime", "?")
        return f"{title}: Directed by {director}, runtime {runtime}m"

    if "flatrate" in result or "rent" in result:
        available = (result.get("flatrate") or []) + (result.get("rent") or [])
        if available:
            return f"Available on: {', '.join(available[:4])}"
        return "No US streaming or rental options listed"

    preview = str(result)
    return preview[:100] + "..." if len(preview) > 100 else preview


# Extract clean plain text from the model's candidate parts
def _extract_text(response: Any) -> str:
    """Safely retrieve text from response candidates without generating part warnings."""
    if not response or not getattr(response, "candidates", None):
        return ""
    text_chunks: list[str] = []
    for cand in response.candidates:
        if cand.content and cand.content.parts:
            for part in cand.content.parts:
                if getattr(part, "text", None):
                    text_chunks.append(part.text)
    if text_chunks:
        return "".join(text_chunks).strip()
    return (getattr(response, "text", "") or "").strip()


# Execute the manual agent loop: model request -> tool execution -> model synthesis
def chat_with_agent(
    message: str,
    history: list[dict[str, str]] | None = None,
    client: genai.Client | None = None,
) -> dict[str, Any]:
    """Execute a single conversation turn with Gemini, manually handling tool execution.

    Args:
        message: The latest user message string.
        history: Prior conversation turns formatted as list of {'role': 'user'|'assistant', 'content': str}.
        client: Optional pre-configured genai.Client for testing and dependency injection.

    Returns:
        A dictionary containing:
            - 'answer': The final generated assistant response string.
            - 'trace': A list of recorded tool calls with name, arguments, and result previews.
    """
    if not message or not message.strip():
        return {"answer": "Please ask a question about movies.", "trace": []}

    # Initialize Gemini client if not injected
    if client is None:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ValueError("Missing GEMINI_API_KEY environment variable")
        client = genai.Client(api_key=api_key)

    model_name = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

    # Disable automatic function calling so the tool loop is handled manually
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=list(tools.TOOLS.values()),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    # Reconstruct multi-turn contents from stateless client history
    contents: list[types.Content] = []
    if history:
        for item in history:
            role = "user" if item.get("role") == "user" else "model"
            text = item.get("content", "")
            if text:
                contents.append(
                    types.Content(role=role, parts=[types.Part.from_text(text=text)])
                )

    # Append current user prompt
    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=message.strip())])
    )

    trace: list[dict[str, Any]] = []
    steps = 0

    # Hand-written tool loop: continue while the model returns function calls up to MAX_STEPS
    while steps < MAX_STEPS:
        steps += 1
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=config,
        )

        function_calls = getattr(response, "function_calls", None)
        if not function_calls:
            # Model finished reasoning and delivered a final answer
            answer = _extract_text(response)
            return {"answer": answer, "trace": trace}

        # Preserve the model's tool request in conversation contents
        if response.candidates and response.candidates[0].content:
            contents.append(response.candidates[0].content)
        else:
            fc_parts = [
                types.Part.from_function_call(name=fc.name, args=fc.args or {})
                for fc in function_calls
            ]
            contents.append(types.Content(role="model", parts=fc_parts))

        # Execute each requested function call through the TOOLS registry
        tool_response_parts: list[types.Part] = []
        for fc in function_calls:
            name = fc.name
            args = fc.args or {}

            tool_fn = getattr(tools, name, None) or tools.TOOLS.get(name)
            if tool_fn is not None:
                try:
                    result = tool_fn(**args)
                except Exception as e:
                    result = {"error": f"Tool execution failed: {str(e)}"}
            else:
                result = {"error": f"Tool '{name}' is not recognized"}

            trace.append({
                "tool": name,
                "args": args,
                "result_preview": _make_result_preview(result),
            })

            tool_response_parts.append(
                types.Part.from_function_response(name=name, response=result)
            )

        # Feed tool execution results back to the model as a user turn
        contents.append(types.Content(role="user", parts=tool_response_parts))

    # Fallback if MAX_STEPS is reached
    answer = _extract_text(response)
    if not answer:
        answer = "I reached the maximum number of tool steps without completing the answer. Please try refining your request."

    return {"answer": answer, "trace": trace}
