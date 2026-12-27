"""Scores the agent on questions.csv and saves every answer to results.csv.

Question types:
  number  the answer must contain the expected number, such as "$1,499,633" or "-5.7%"
  word    the answer must contain the expected word or phrase
  refuse  the agent must say the data can't answer it
"""
import csv
import re

from agent import MODEL, ask
from checker import matches, numbers_in

DOWN = re.compile(r"\b(down|fell|fall|falling|declin\w*|decreas\w*|drop\w*|lost|loss|lower|below|behind|shr[aiu]nk\w*)\b|(?<!\d)[-−–]\s?\$?\d", re.I)


def passed(q, reply):
    if q["type"] == "refuse":
        return reply["status"] == "cannot_answer"
    if reply["status"] != "verified":
        return False
    if q["type"] == "word":
        return q["expected"].lower() in reply["answer"].lower()
    want = numbers_in(q["expected"])[0]
    if q["expected"].strip().startswith("-") and not DOWN.search(reply["answer"]):
        return False  # right number, wrong direction
    return any(matches(n, want["kind"], want["value"]) for n in numbers_in(reply["answer"]))


def main():
    with open("questions.csv", newline="", encoding="utf-8-sig") as f:
        questions = [q for q in csv.DictReader(f) if q["question"].strip()]
    rows = []
    for q in questions:
        reply = ask(q["question"])
        ok = passed(q, reply)
        rows.append({"id": q["id"], "passed": ok, "status": reply["status"], "question": q["question"],
                     "expected": q["expected"], "answer": reply["answer"],
                     "tools": "; ".join(c["tool"] for c in reply["calls"]),
                     "numbers_caught": "; ".join(", ".join(c) for c in reply["caught"])})
        print(f"{'PASS' if ok else 'FAIL'}  {q['id']}. {q['question']}\n      {reply['answer']}")
    with open("results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(f"\n{MODEL}: {sum(r['passed'] for r in rows)} of {len(rows)} correct. "
          f"The checker stepped in on {sum(bool(r['numbers_caught']) for r in rows)}. Details are in results.csv.")


if __name__ == "__main__":
    main()
