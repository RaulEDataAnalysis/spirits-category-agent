"""Asks a local model a question, lets it choose tools, and checks its numbers before showing the answer.

    python agent.py "Which bottle size is growing fastest in grocery?"
"""
import json
import os
import sys

import tools
from checker import unsupported

MODEL = os.getenv("MODEL", "qwen3.5-agent")
MAX_STEPS = 8
MAX_FIXES = 2

RULES = f"""You answer questions about liquor that Iowa club stores (Sam's Club, Costco) and grocery stores (Hy-Vee, Fareway) bought from the state.

Facts about the data:
- Years end in November and run from {tools.FIRST_YEAR} to {tools.LAST_YEAR}. "This year" is 2026 and "last year" is 2025.
- Sales are what stores paid the state, not what shoppers paid.
- Bottle sizes are only available for ready-to-drink cocktails.

Rules:
1. Call a tool before giving any number. Never use numbers from memory.
2. Copy numbers from the tool results. Do not add, subtract, divide or estimate. You may round.
3. If the data cannot answer the question, call cannot_answer. Do not guess.
4. Never say why sales changed. The data shows what happened, not the cause.
5. For the 2027 outlook, lead with the published outlook if there is one, and mention the model's miss.
6. Answer in one to three short sentences. Name the channel and the years."""


def ollama_address():
    """0.0.0.0 lets other devices reach Ollama, but Windows can't connect to it, so use this computer's own address."""
    return (os.getenv("OLLAMA_HOST") or "127.0.0.1:11434").replace("0.0.0.0", "127.0.0.1")


def default_chat(messages):
    import ollama
    return ollama.Client(host=ollama_address()).chat(model=MODEL, messages=messages, tools=tools.SCHEMAS,
                                                     options={"temperature": 0, "num_ctx": 8192})


def ask(question, chat=default_chat, show=lambda *_: None):
    """Returns the answer, its status, the tools used and any numbers that were caught."""
    messages = [{"role": "system", "content": RULES}, {"role": "user", "content": question}]
    results, calls, caught = [], [], []

    def done(status, answer):
        return {"status": status, "answer": answer, "calls": calls, "caught": caught}

    for _ in range(MAX_STEPS):
        message = chat(messages).message
        messages.append(message)

        if message.tool_calls:
            for call in message.tool_calls:
                name, args = call.function.name, dict(call.function.arguments or {})
                result = tools.run(name, args)
                calls.append({"tool": name, "args": args})
                show(f"  tool: {name}({', '.join(f'{k}={v}' for k, v in args.items())})")
                if result.get("cannot_answer"):
                    return done("cannot_answer", f"I can't answer that from this data. {result['reason']}")
                results.append(result)
                messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result)})
            continue

        answer = (message.content or "").strip()
        if not any("error" not in r for r in results):
            problem = "You have not used a tool successfully. Call a tool, or call cannot_answer."
            bad = ["no data used"]
        else:
            bad = unsupported(answer, results)
            problem = (f"These numbers are not in the tool results: {', '.join(bad)}. "
                       "Rewrite the answer using only numbers from the tool results.")
        if answer and not bad:
            return done("verified", answer)
        caught.append(bad or ["empty answer"])
        show(f"  checker: rejected {caught[-1]}")
        if len(caught) > MAX_FIXES:
            break
        messages.append({"role": "user", "content": problem})

    return done("blocked", "I couldn't verify the numbers in my answer, so I'm not showing it.")


if __name__ == "__main__":
    first = " ".join(sys.argv[1:])
    print(f"Model: {MODEL}   Data: {tools.SOURCE}   (press Enter on an empty line to quit)")
    while question := (first or input("\nAsk: ").strip()):
        reply = ask(question, show=print)
        print(f"\n{reply['answer']}\n[{reply['status']}]")
        if first:
            break
