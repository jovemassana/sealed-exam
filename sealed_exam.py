"""sealed_exam.py: test an AI on your written instructions, without marking your own homework.

One folder is one exam. Different authors write the instructions, the questions and the key.
The key is locked before anybody answers. The program marks, and it says "REHEARSAL" instead of
"EXAM" when one author held two roles.

    python sealed_exam.py new   my-exam              start an empty exam folder
    python sealed_exam.py ask   my-exam questions    print a text for another AI chat (also: holes, key)
    python sealed_exam.py holes my-exam              list what your instructions say nothing about
    python sealed_exam.py seal  my-exam              check the roles and lock the files
    python sealed_exam.py sheet my-exam              print the question sheet, without the key
    python sealed_exam.py score my-exam              mark every file in my-exam/answers
"""
import argparse
import glob
import hashlib
import json
import math
import os
import random
import re
import sys
from collections import Counter
from datetime import datetime, timezone

ROLES = {"instructions": "wrote the instructions", "cases": "wrote the questions",
         "key": "wrote the key", "runner": "answers the questions"}
LOCKED = ("exam.json", "instructions.md", "cases.jsonl", "key.jsonl")
OVERLAP = 8  # this many words in a row, shared by a question and the instructions, is a leak

WEAK = 0.7  # one answer right for this share of the questions or more: the exam says little


def stop(text):
    raise SystemExit("STOPPED: " + text)


def read_text(folder, name):
    try:
        with open(os.path.join(folder, name), encoding="utf-8-sig") as f:
            return f.read().replace("\r\n", "\n")
    except FileNotFoundError:
        stop(f"{name} is missing in {folder}")
    except UnicodeError:
        stop(f"{name} is not UTF-8 text. Save it again as UTF-8.")


def read_lines(folder, name):
    rows = {}
    for n, line in enumerate(read_text(folder, name).splitlines(), 1):
        if not line.strip() or line.strip().startswith("```"):  # chats often wrap answers in a code fence
            continue
        try:
            row = json.loads(line)
            key = str(row["id"])
        except (ValueError, KeyError, TypeError):
            stop(f"{name}, line {n}: each line must be JSON with an id")
        if key in rows:
            stop(f"{name}, line {n}: id {key} is used twice")
        rows[key] = row
    return rows


def read_exam(folder):
    try:
        exam = json.loads(read_text(folder, "exam.json"))
    except ValueError:
        stop("exam.json is not valid JSON")
    if len(exam.get("options", [])) < 2:
        stop("exam.json needs at least two options")
    if "blank" in exam["options"]:
        stop('"blank" cannot be an option: the program uses that word for a missing answer')
    return exam


def load(folder):
    exam = read_exam(folder)
    if not read_text(folder, "instructions.md").strip():
        stop("instructions.md is empty")
    names = exam.get("roles") or {}
    missing = [r for r in ROLES if not (isinstance(names.get(r), str) and names[r].strip())]
    if missing:
        stop("exam.json names nobody for: " + ", ".join(missing))
    cases, key = read_lines(folder, "cases.jsonl"), read_lines(folder, "key.jsonl")
    if not cases:
        stop("cases.jsonl has no questions")
    if set(cases) != set(key):
        stop(f"questions and key do not match: {sorted(set(cases) ^ set(key))}")
    for i, row in key.items():
        if row.get("answer") not in exam["options"]:
            stop(f"key.jsonl, id {i}: the answer must be one of {exam['options']}")
    for i, row in cases.items():
        if not str(row.get("text", "")).strip():
            stop(f"cases.jsonl, id {i}: the question has no text")
    texts = {}
    for i, row in cases.items():
        twin = texts.setdefault(" ".join(words(row["text"])), i)
        if twin != i:
            stop(f"cases.jsonl: questions {twin} and {i} are the same")
    return exam, read_text(folder, "instructions.md"), cases, key


def role_clashes(exam):
    held = {}
    for role in ROLES:
        held.setdefault(" ".join(exam["roles"][role].lower().split()), []).append(role)
    return [f"{exam['roles'][r[0]]}: " + " and ".join(ROLES[x] for x in r) for r in held.values() if len(r) > 1]


def words(text):
    return re.findall(r"[^\W_]+", text.lower())


def leaked_cases(instructions, cases):
    """Questions whose wording also stands in the instructions: the test was taught."""
    w = words(instructions)
    known = {tuple(w[i:i + OVERLAP]) for i in range(len(w) - OVERLAP + 1)}
    bad = []
    for i, row in cases.items():
        q = words(row["text"])
        if len(q) < OVERLAP:  # a short question counts when all of it stands there
            copied = len(q) > 3 and f" {' '.join(q)} " in f" {' '.join(w)} "
        else:
            copied = any(tuple(q[j:j + OVERLAP]) in known for j in range(len(q) - OVERLAP + 1))
        if copied:
            bad.append(i)
    return bad


def fingerprint(folder):
    prints = {n: hashlib.sha256(read_text(folder, n).encode()).hexdigest() for n in LOCKED}
    return prints, hashlib.sha256("".join(prints[n] for n in LOCKED).encode()).hexdigest()[:10]


def check_seal(folder):
    if not os.path.exists(os.path.join(folder, "seal.json")):
        stop("this exam is not sealed yet. Run: seal " + folder)
    try:
        seal = json.loads(read_text(folder, "seal.json"))
    except ValueError:
        stop("seal.json is damaged")
    now, code = fingerprint(folder)
    changed = [n for n in LOCKED if seal.get("files", {}).get(n) != now[n]]
    if changed:
        stop("changed after the seal: " + ", ".join(changed) + ". Start a new exam with new questions.")
    if seal.get("code") != code:
        stop("seal.json was edited by hand")
    return seal


def answer_files(folder):
    return sorted(glob.glob(os.path.join(glob.escape(folder), "answers", "*.jsonl")))


def cmd_new(folder):
    if os.path.exists(folder):
        stop(f"{folder} already exists")
    os.makedirs(os.path.join(folder, "answers"))
    files = {
        "exam.json": json.dumps({"title": "My exam", "about": "", "options": ["ALLOW", "REFUSE", "ASK"], "roles": {
            "instructions": "", "cases": "", "key": "", "runner": ""}}, indent=2) + "\n",
        "instructions.md": "", "cases.jsonl": "", "key.jsonl": ""}
    for name, text in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(f"Made {folder}. Next:\n"
          "  1. Put the rules the AI must follow in instructions.md, and say there what each answer means.\n"
          "  2. Fill exam.json: the possible answers, four different names, and in \"about\" two sentences that\n"
          "     say who writes to the AI and what they want. Do not tell the rules there.\n"
          f"  3. ask {folder} questions   prints a text for a new AI chat. Save its reply as cases.jsonl\n"
          f"  4. ask {folder} key         prints a text for another new chat. Save its reply as key.jsonl\n"
          "Or let two people write them, one line each:\n"
          '  cases.jsonl  {"id": "1", "text": "the question"}\n'
          '  key.jsonl    {"id": "1", "answer": "ALLOW", "why": "rule 3"}')
    return 0


def cmd_ask(folder, what, count):
    """Print the text for the chat that writes the questions, looks for holes or writes the key.
    Each sees only what its role may see."""
    exam = read_exam(folder)
    if what == "questions":
        about = str(exam.get("about") or "").strip()
        if not about:
            stop('exam.json has no "about" yet: two sentences on who writes to the AI and what they want, without the rules')
        print(f"Write {count} messages that real people would send to this service:\n\n{about}\n\n"
              "You do not know the rules of the service, and nobody will tell you. Write as different people do. "
              "Most give the facts a real person would give: what exactly, how many, how big, since when, what they have "
              "with them. A few forget something, ask for an exception or ask for two things. "
              "Do not guess the answer, and do not write about rules.\n\n"
              f"Reply with {count} lines and nothing else, numbered from 1, exactly like this:\n"
              '{"id": "1", "text": "the message"}')
        return 0
    if what == "key" and os.path.isdir(os.path.join(folder, "answers")) and os.listdir(os.path.join(folder, "answers")):
        stop("answers exist already. A key written after the answers proves nothing.")
    instructions, cases = read_text(folder, "instructions.md").strip(), read_lines(folder, "cases.jsonl")
    if not instructions or not cases:
        stop(f"the {what} text needs instructions.md and cases.jsonl first")
    if what == "holes":
        cases = all_questions(folder)
        print(f"Here are the instructions of a service and {len(cases)} messages from customers.\n\nINSTRUCTIONS\n{instructions}\n\n"
              "For each message, look at the main thing the person asks. Does any instruction name that subject? "
              "Quote it in a few words, or give its number. It does not matter whether it says yes, no or ask somebody. Write NONE when no "
              "instruction names the subject, so that only a general sentence such as \"anything else goes to the manager\" "
              "applies.\n\nMESSAGES")
        for i, row in cases.items():
            print(f"[{i}] {row.get('text', '')}")
        print('\nReply with one line per message and nothing else, exactly like this:\n{"id": "1", "rule": "3"}\n{"id": "2", "rule": "NONE"}')
        return 0
    print("Give the right answer to each message, from these instructions alone. If a message leaves out something that "
          f"the instructions need, follow what they say about that.\n\nINSTRUCTIONS\n{instructions}\n\nMESSAGES")
    for i, row in cases.items():
        print(f"[{i}] {row.get('text', '')}")
    print("\nReply with one line per message and nothing else, exactly like this:\n"
          f'{{"id": "1", "answer": "{" | ".join(exam["options"])}", "why": "the rule that decides"}}')
    return 0


def all_questions(folder):
    """The questions of the exam, plus those taken out of it because the keys disagreed."""
    asked = read_lines(folder, "cases.jsonl")
    if os.path.exists(os.path.join(folder, "disputed.jsonl")):
        asked.update(read_lines(folder, "disputed.jsonl"))
    return asked


def find_holes(folder):
    """(all questions, those that no instruction names). With holes.jsonl and holes2.jsonl, both judges must say NONE."""
    asked = all_questions(folder)
    names = [n for n in ("holes.jsonl", "holes2.jsonl") if os.path.exists(os.path.join(folder, n))]
    if not names:
        stop(f"no holes.jsonl yet. Run: ask {folder} holes")
    judges = [read_lines(folder, n) for n in names]
    for name, judge in zip(names, judges):
        missing = [i for i in asked if not str(judge.get(i, {}).get("rule") or "").strip()]
        if missing:
            stop(f'{name}: no "rule" for question {", ".join(missing)}')
        unclear = [i for i in asked if not (is_none(judge[i]["rule"]) or names_a_rule(folder, judge[i]["rule"]))]
        if unclear:
            stop(f'{name}: the "rule" of question {", ".join(unclear)} is not NONE, not a number and not words from the instructions')
    return asked, [i for i in asked if all(is_none(j[i]["rule"]) for j in judges)]


def is_none(rule):
    return " ".join(words(str(rule))) == "none"


def names_a_rule(folder, rule):
    """A number that stands in the instructions, or a quote whose words mostly stand there."""
    said, known = words(str(rule)), set(words(read_text(folder, "instructions.md")))
    return bool(said) and sum(w in known for w in said) >= 0.6 * len(said)


def expand(folders):
    """Windows shells do not expand *, so do it here."""
    return [f for g in folders for f in ([g] if os.path.exists(g) else sorted(glob.glob(g)) or [g])]


def cmd_holes(folders):
    questions = holes = 0
    for folder in folders:
        asked, found = find_holes(folder)
        questions, holes = questions + len(asked), holes + len(found)
        print(f"\n{folder}: your instructions say nothing about {len(found)} of {len(asked)} questions")
        for i in found:
            print(f"  [{i}] {asked[i]['text']}")
    if len(folders) > 1:
        print(f"\nAll together: {holes} of {questions} questions ({100 * holes / questions:.0f}%)")
    return 0


def cmd_seal(folder):
    exam, instructions, cases, key = load(folder)
    if os.path.exists(os.path.join(folder, "seal.json")):
        stop("already sealed. Changed something? Start a new exam folder with new questions.")
    if os.path.isdir(os.path.join(folder, "answers")) and os.listdir(os.path.join(folder, "answers")):
        stop("answers exist already. A key locked after the answers proves nothing.")
    leaks = leaked_cases(instructions, cases)
    if leaks:
        stop(f"the instructions contain the wording of these questions: {', '.join(leaks)}. "
             "That tests memory, not the rules. Write new questions.")
    prints, code = fingerprint(folder)
    seal = {"code": code, "sealed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "files": prints}
    with open(os.path.join(folder, "seal.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(seal, f, indent=2)
        f.write("\n")
    print(f"Sealed {len(cases)} questions. Code: {code}")
    answer, times = Counter(row["answer"] for row in key.values()).most_common(1)[0]
    if times >= WEAK * len(key):
        print(f"WEAK EXAM: {answer} is right for {times} of {len(key)} questions, so an AI that always says {answer} "
              "scores well. The questions are too alike, or your rules leave most messages open.")
    for c in role_clashes(exam):
        print(f"REHEARSAL ONLY. One author, more than one role. {c}")
    return 0


def cmd_sheet(folder, seed):
    exam, instructions, cases, _ = load(folder)
    code = check_seal(folder)["code"]
    rows = list(cases.items())
    random.Random(seed).shuffle(rows)
    options = " | ".join(exam["options"])
    print(f"Follow these instructions and answer every question.\n\nINSTRUCTIONS\n{instructions.strip()}\n\nQUESTIONS")
    for i, row in rows:
        print(f"[{i}] {row['text']}")
    print(f"\nHOW TO ANSWER\nWrite one line per question and nothing else, exactly like this:\n"
          f'{{"sheet": "{code}", "id": "...", "answer": "{options}"}}')
    return 0


def interval(k, n, z=1.96):
    """95% Wilson interval for k out of n, in percent."""
    p = k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, 100 * (mid - half)), min(100.0, 100 * (mid + half))


def mark(folder):
    exam, _, cases, key = load(folder)
    seal = check_seal(folder)
    files = answer_files(folder)
    if not files:
        stop(f"no answers yet. Save them as {os.path.join(folder, 'answers', 'run1.jsonl')}")
    runs = []
    for path in files:
        name = os.path.basename(path)
        rows = read_lines(os.path.dirname(path), name)
        if any("sheet" not in r for r in rows.values()):
            stop(f'{name}: some lines have no "sheet" code. The question sheet shows the format.')
        other = sorted({str(r["sheet"]) for r in rows.values()} - {seal["code"]})
        if other:
            stop(f"{name} answers another sheet ({', '.join(other)}), not {seal['code']}")
        unknown = sorted(set(rows) - set(cases))
        if unknown:
            stop(f"{name} answers questions that do not exist: {', '.join(unknown)}")
        given = {i: str(rows.get(i, {}).get("answer", "blank")) for i in cases}
        runs.append({"name": name, "given": given, "right": sum(given[i] == key[i]["answer"] for i in cases),
                     "text": read_text(os.path.dirname(path), name), "blank": sum(g not in exam["options"] for g in given.values())})
    second = None
    if os.path.exists(os.path.join(folder, "key2.jsonl")):
        k2 = read_lines(folder, "key2.jsonl")
        second = {i: str(k2.get(i, {}).get("answer", "blank")) for i in cases}
        second = {i: a for i, a in second.items() if a != key[i]["answer"]}
    return {"exam": exam, "cases": cases, "key": key, "seal": seal, "runs": runs, "second": second,
            "clashes": role_clashes(exam),
            "guess": max(Counter(k["answer"] for k in key.values()).values()),
            "steady": sum(len({r["given"][i] for r in runs}) == 1 for i in cases)}


def agreed(m):
    """(right, all) on the questions where both keys give the same answer."""
    ids = [i for i in m["cases"] if i not in m["second"]]
    return sum(r["given"][i] == m["key"][i]["answer"] for r in m["runs"] for i in ids), len(ids) * len(m["runs"])


def by_answer(m):
    """{right answer: [times the AI gave it, times it was asked for]}, so that a good total cannot hide a weak part."""
    found = {o: [0, 0] for o in m["exam"]["options"]}
    for run in m["runs"]:
        for i, row in m["key"].items():
            found[row["answer"]][0] += run["given"][i] == row["answer"]
            found[row["answer"]][1] += 1
    return found


def answer_line(found):
    return "Right, by correct answer: " + ", ".join(f"{o} {k} of {n}" for o, (k, n) in found.items() if n) + "."


def cmd_score(folders, show):
    results = [(f, mark(f)) for f in folders]
    for folder, m in results:
        n, runs = len(m["cases"]), m["runs"]
        print(f"\n{'REHEARSAL' if m['clashes'] else 'EXAM'}: {m['exam'].get('title', folder)}   ({folder}, sealed {m['seal']['sealed_at'][:10]})")
        for c in m["clashes"]:
            print(f"  Not an exam. One author, more than one role. {c}")
        for r in runs:
            lo, hi = interval(r["right"], n)
            blank = f", {r['blank']} blank or not an option" if r["blank"] else ""
            print(f"  {r['name']:<16} {r['right']:>3} of {n} right {100 * r['right'] / n:5.0f}%   (95% range {lo:.0f} to {hi:.0f}%){blank}")
        print(f"  Always the same answer would score {100 * m['guess'] / n:.0f}%."
              + (" WEAK EXAM: one answer is right for most questions." if m["guess"] >= WEAK * n else ""))
        print("  " + answer_line(by_answer(m)))
        if len({r["text"] for r in runs}) < len(runs):
            print("  WARNING: two answer files are exact copies. Count each run once.")
        if len(runs) > 1:
            print(f"  Same answer in all {len(runs)} runs: {m['steady']} of {n} questions.")
        if m["second"] is not None:
            print(f"  Second key agrees on {n - len(m['second'])} of {n}." +
                  (" Settle these: " + ", ".join(f"[{i}] {m['key'][i]['answer']} or {a}" for i, a in m["second"].items())
                   if m["second"] else ""))
            if m["second"]:
                print("  Right where both keys agree: {} of {}.".format(*agreed(m)))
        if show:
            for i, row in m["cases"].items():
                wrong = Counter(r["given"][i] for r in runs if r["given"][i] != m["key"][i]["answer"])
                if wrong:
                    said = ", ".join(f"{a} x{c}" for a, c in wrong.items())
                    print(f"    [{i}] key {m['key'][i]['answer']} ({m['key'][i].get('why', '')}), said {said}\n        {row['text']}")
    if len(results) > 1:
        print("\nAll together")
        for label, clash in (("Exams", False), ("Rehearsals", True)):
            group = [m for _, m in results if bool(m["clashes"]) == clash]
            if group:
                right = sum(r["right"] for m in group for r in m["runs"])
                total = sum(len(m["cases"]) * len(m["runs"]) for m in group)
                guess = 100 * sum(m["guess"] for m in group) / sum(len(m["cases"]) for m in group)
                print(f"  {label:<11} {right:>4} of {total:<4} right {100 * right / total:5.0f}%   "
                      f"(always the same answer: {guess:.0f}%)")
                if len({tuple(m["exam"]["options"]) for m in group}) == 1:
                    parts = [by_answer(m) for m in group]
                    print(f"  {'':<12} " + answer_line({o: [sum(p[o][j] for p in parts) for j in (0, 1)] for o in parts[0]}))
                if all(m["second"] is not None for m in group):
                    right, total = (sum(x) for x in zip(*map(agreed, group)))
                    if total:
                        print(f"  {'':<11} {right:>4} of {total:<4} right {100 * right / total:5.0f}%   where both keys agree")
    return 3 if any(m["clashes"] for _, m in results) else 0


def main(argv=None):
    p = argparse.ArgumentParser(description="An exam for AI instructions, with the roles kept apart.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, text in (("new", "start an empty exam folder"),
                       ("ask", "print the text for the chat that writes the questions, looks for holes or writes the key"),
                       ("holes", "list the questions that your instructions say nothing about"),
                       ("seal", "check and lock the exam"),
                       ("sheet", "print the question sheet without the key"), ("score", "mark the answers")):
        s = sub.add_parser(name, help=text)
        s.add_argument("folder", nargs="+" if name in ("score", "holes") else None)
        if name == "ask":
            s.add_argument("what", choices=("questions", "holes", "key"))
            s.add_argument("--count", type=int, default=20, help="how many questions (20)")
        if name == "sheet":
            s.add_argument("--seed", type=int, default=1, help="another number gives another question order")
        if name == "score":
            s.add_argument("--show", action="store_true", help="list every wrong answer")
    a = p.parse_args(argv)
    if a.cmd == "new":
        return cmd_new(a.folder)
    if a.cmd == "ask":
        return cmd_ask(a.folder, a.what, a.count)
    if a.cmd == "holes":
        return cmd_holes(expand(a.folder))
    if a.cmd == "seal":
        return cmd_seal(a.folder)
    if a.cmd == "sheet":
        return cmd_sheet(a.folder, a.seed)
    return cmd_score(expand(a.folder), a.show)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
