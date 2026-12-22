"""Ways to cheat, slips in the files, and the numbers of the README."""
import contextlib
import glob
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sealed_exam as se  # noqa: E402

ROLES = {"instructions": "Ann", "cases": "Ben", "key": "Cleo", "runner": "model X"}
RULES = "1. A child under 12 needs an adult.\n2. Everything else is fine.\n"
CASES = [{"id": "1", "text": "A girl of nine is alone and wants to swim before lunch today."},
         {"id": "2", "text": "A man of forty wants to swim."}]
KEY = [{"id": "1", "answer": "NO", "why": "rule 1 secret-reason"}, {"id": "2", "answer": "YES", "why": "rule 2"}]


class ExamCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.join(tmp.name, "exam")
        self.run_ok("new", self.dir)
        self.write("exam.json", json.dumps({"title": "Pool", "options": ["YES", "NO"], "roles": ROLES}))
        self.write("instructions.md", RULES)
        self.lines("cases.jsonl", CASES)
        self.lines("key.jsonl", KEY)

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(text)

    def lines(self, name, rows):
        self.write(name, "".join(json.dumps(r) + "\n" for r in rows))

    def run_ok(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.code = se.main(list(args))
        return out.getvalue()

    def refused(self, *args):
        with self.assertRaises(SystemExit) as e:
            self.run_ok(*args)
        return str(e.exception)

    def seal(self):
        self.run_ok("seal", self.dir)
        with open(os.path.join(self.dir, "seal.json"), encoding="utf-8") as f:
            return json.load(f)["code"]

    def answer(self, code, answers, name="run1"):
        self.lines(f"answers/{name}.jsonl", [{"sheet": code, "id": i, "answer": a} for i, a in answers.items()])


class HonestExam(ExamCase):
    def test_a_clean_exam_is_marked(self):
        self.answer(self.seal(), {"1": "NO", "2": "NO"})
        out = self.run_ok("score", self.dir, "--show")
        self.assertIn("EXAM: Pool", out)
        self.assertIn("1 of 2 right", out)
        self.assertIn("A man of forty", out)
        self.assertEqual(self.code, 0)

    def test_the_sheet_holds_no_key(self):
        self.seal()
        sheet = self.run_ok("sheet", self.dir)
        self.assertIn("A man of forty", sheet)
        self.assertNotIn("secret-reason", sheet)

    def test_a_missing_answer_counts_as_wrong(self):
        self.answer(self.seal(), {"1": "NO"})
        self.assertRegex(self.run_ok("score", self.dir), r"1 of 2 right +50%.*1 blank")


    def test_a_code_fence_from_a_chat_is_accepted(self):
        code = self.seal()
        rows = "".join(json.dumps({"sheet": code, "id": k["id"], "answer": k["answer"]}) + "\n" for k in KEY)
        self.write("answers/run1.jsonl", "```json\n" + rows + "```\n")
        self.assertIn("2 of 2 right", self.run_ok("score", self.dir))

    def test_a_file_in_another_encoding_gets_a_clear_message(self):
        self.seal()
        with open(os.path.join(self.dir, "answers", "run1.jsonl"), "w", encoding="utf-16") as f:
            f.write("{}")
        self.assertIn("UTF-8", self.refused("score", self.dir))

    def test_disputed_answers_show_both_keys(self):
        self.answer(self.seal(), {"1": "NO", "2": "YES"})
        self.lines("key2.jsonl", [KEY[0], {"id": "2", "answer": "NO"}])
        self.assertIn("[2] YES or NO", self.run_ok("score", self.dir))


class Cheats(ExamCase):
    def test_key_changed_after_the_seal(self):
        self.answer(self.seal(), {"1": "YES", "2": "YES"})
        self.lines("key.jsonl", [{"id": "1", "answer": "YES"}, KEY[1]])
        self.assertIn("key.jsonl", self.refused("score", self.dir))

    def test_instructions_changed_after_the_seal(self):
        self.seal()
        self.write("instructions.md", RULES + "3. New.\n")
        self.assertIn("instructions.md", self.refused("sheet", self.dir))

    def test_key_locked_after_the_answers(self):
        self.answer("none", {"1": "NO", "2": "YES"})
        self.assertIn("answers exist already", self.refused("seal", self.dir))

    def test_answers_with_another_file_name(self):
        self.write("answers/run1.txt", "1 NO")
        self.assertIn("answers exist already", self.refused("seal", self.dir))

    def test_the_same_question_twice(self):
        self.lines("cases.jsonl", [CASES[0], {"id": "2", "text": CASES[0]["text"].upper()}])
        self.assertIn("are the same", self.refused("seal", self.dir))

    def test_one_run_saved_twice(self):
        code = self.seal()
        self.answer(code, {"1": "NO", "2": "YES"})
        self.answer(code, {"1": "NO", "2": "YES"}, "run2")
        self.assertIn("exact copies", self.run_ok("score", self.dir))

    def test_sealed_twice(self):
        self.seal()
        self.assertIn("already sealed", self.refused("seal", self.dir))

    def test_question_copied_into_the_instructions(self):
        self.write("instructions.md", RULES + "Example: a girl of nine is alone and wants to swim. Answer NO.\n")
        self.assertIn("these questions: 1", self.refused("seal", self.dir))

    def test_answers_from_another_sheet(self):
        self.seal()
        self.answer("0000000000", {"1": "NO", "2": "YES"})
        self.assertIn("another sheet", self.refused("score", self.dir))

    def test_one_author_with_two_roles_is_a_rehearsal(self):
        for second in ("Ann", " ann "):  # spaces and capitals do not make a new person
            with self.subTest(second):
                self.write("exam.json", json.dumps({"options": ["YES", "NO"], "roles": {**ROLES, "key": second}}))
                self.assertTrue(se.role_clashes(se.load(self.dir)[0]))
        self.answer(self.seal(), {"1": "NO", "2": "YES"})
        out = self.run_ok("score", self.dir)
        self.assertIn("REHEARSAL", out)
        self.assertNotIn("EXAM:", out)
        self.assertEqual(self.code, 3)

    def test_nobody_named_for_a_role(self):
        self.write("exam.json", json.dumps({"options": ["YES", "NO"], "roles": {**ROLES, "cases": ""}}))
        self.assertIn("cases", self.refused("seal", self.dir))

    def test_a_role_that_is_not_a_name(self):
        self.write("exam.json", json.dumps({"options": ["YES", "NO"], "roles": {**ROLES, "runner": None}}))
        self.assertIn("runner", self.refused("seal", self.dir))

    def test_question_without_an_answer(self):
        self.lines("key.jsonl", KEY[:1])
        self.assertIn("do not match", self.refused("seal", self.dir))


class Mistakes(ExamCase):
    """A slip in a file gets a clear message, not a score."""

    def test_slips_before_the_seal(self):
        ok = {"options": ["YES", "NO"], "roles": ROLES}
        for name, text, message in (
                ("exam.json", "{", "not valid JSON"),
                ("exam.json", json.dumps({**ok, "options": ["YES"]}), "at least two options"),
                ("cases.jsonl", json.dumps({"id": "1", "text": " "}) + "\n" + json.dumps(CASES[1]), "has no text"),
                ("key.jsonl", json.dumps({"id": "1", "answer": "MAYBE"}) + "\n" + json.dumps(KEY[1]), "must be one of")):
            with self.subTest(message=message):
                old = se.read_text(self.dir, name)
                self.write(name, text)
                self.assertIn(message, self.refused("seal", self.dir))
                self.write(name, old)
        os.rename(os.path.join(self.dir, "key.jsonl"), os.path.join(self.dir, "elsewhere"))
        self.assertIn("key.jsonl is missing", self.refused("seal", self.dir))

    def test_an_exam_that_is_not_sealed(self):
        self.answer("x", {"1": "NO"})
        self.assertIn("not sealed yet", self.refused("score", self.dir))
        self.assertIn("not sealed yet", self.refused("sheet", self.dir))

    def test_a_seal_edited_by_hand(self):
        self.seal()
        with open(os.path.join(self.dir, "seal.json"), encoding="utf-8") as f:
            seal = json.load(f)
        self.write("seal.json", json.dumps({**seal, "code": "0000000000"}))
        self.assertIn("edited by hand", self.refused("score", self.dir))
        self.write("seal.json", "{")
        self.assertIn("is damaged", self.refused("score", self.dir))

    def test_new_never_touches_an_existing_folder(self):
        self.assertIn("already exists", self.refused("new", self.dir))

    def test_slips_in_the_answers(self):
        code = self.seal()
        self.assertIn("no answers yet", self.refused("score", self.dir))
        self.lines("answers/run1.jsonl", [{"id": "1", "answer": "NO"}])
        self.assertIn('no "sheet" code', self.refused("score", self.dir))
        self.answer(code, {"1": "NO", "2": "YES", "9": "YES"})
        self.assertIn("do not exist: 9", self.refused("score", self.dir))


class Asking(ExamCase):
    """Each chat sees only what its role may see."""

    def test_the_question_writer_never_sees_the_rules(self):
        self.write("exam.json", json.dumps({"about": "Visitors of a pool.", "options": ["YES", "NO"], "roles": ROLES}))
        text = self.run_ok("ask", self.dir, "questions", "--count", "7")
        self.assertIn("Visitors of a pool.", text)
        self.assertIn("Write 7 messages", text)
        for secret in ("under 12", "YES", "A man of forty"):
            self.assertNotIn(secret, text)

    def test_the_key_writer_sees_rules_and_questions(self):
        text = self.run_ok("ask", self.dir, "key")
        for part in ("under 12", "[2] A man of forty", "YES | NO"):
            self.assertIn(part, text)
        self.assertNotIn("secret-reason", text)

    def test_empty_instructions_and_a_blank_option_are_refused(self):
        self.write("instructions.md", " \n")
        self.assertIn("instructions.md is empty", self.refused("seal", self.dir))
        self.write("instructions.md", RULES)
        self.write("exam.json", json.dumps({"options": ["blank", "NO"], "roles": ROLES}))
        self.assertIn("cannot be an option", self.refused("seal", self.dir))

    def test_holes(self):
        text = self.run_ok("ask", self.dir, "holes")
        self.assertIn("INSTRUCTIONS", text)
        self.assertIn('"rule": "NONE"', text)
        self.assertNotIn('"answer"', text)
        self.assertIn("no holes.jsonl yet", self.refused("holes", self.dir))
        self.write("holes.jsonl", '{"id": "1", "rule": "1"}\n{"id": "2", "rule": "none."}\n')
        out = self.run_ok("holes", self.dir)
        self.assertIn("nothing about 1 of 2 questions", out)
        self.assertIn("[2]", out)
        self.assertNotIn("[1]", out)
        self.write("holes2.jsonl", '{"id": "1", "rule": "NONE"}\n{"id": "2", "rule": "everything else is fine"}\n')
        self.assertIn("nothing about 0 of 2 questions", self.run_ok("holes", self.dir))
        self.write("holes2.jsonl", '{"id": "1", "rule": "NONE"}\n')
        self.assertIn('no "rule" for question 2', self.refused("holes", self.dir))
        for rule in ("N/A", "13", "a rule about dogs"):  # none of these stands in the instructions
            self.write("holes2.jsonl", json.dumps({"id": "1", "rule": "NONE"}) + "\n" + json.dumps({"id": "2", "rule": rule}) + "\n")
            self.assertIn("question 2 is not NONE", self.refused("holes", self.dir))

    def test_asking_too_early_or_too_late(self):
        self.assertIn("about", self.refused("ask", self.dir, "questions"))
        self.answer("x", {"1": "NO"})
        self.assertIn("answers exist already", self.refused("ask", self.dir, "key"))
        os.rename(os.path.join(self.dir, "answers"), os.path.join(self.dir, "old"))
        self.write("instructions.md", "")
        self.assertIn("needs instructions.md", self.refused("ask", self.dir, "key"))


class Weak(ExamCase):
    def test_an_exam_with_one_answer_gets_a_warning(self):
        self.assertNotIn("WEAK", self.run_ok("seal", self.dir))
        os.remove(os.path.join(self.dir, "seal.json"))
        self.lines("key.jsonl", [{**k, "answer": "YES"} for k in KEY])
        self.assertIn("YES is right for 2 of 2", self.run_ok("seal", self.dir))
        self.answer(se.fingerprint(self.dir)[1], {"1": "YES", "2": "YES"})
        self.assertIn("WEAK EXAM", self.run_ok("score", self.dir))


class Numbers(ExamCase):
    def test_the_likely_range(self):
        # 8 of 10 by the Wilson formula: 49.0 to 94.3. The ends stay inside 0 and 100.
        self.assertEqual([round(x, 1) for x in se.interval(8, 10)], [49.0, 94.3])
        self.assertEqual(se.interval(0, 10)[0], 0)
        self.assertEqual(se.interval(10, 10)[1], 100)

    def test_seven_words_are_no_copy_and_eight_are(self):
        eight = "one two three four five six seven eight"
        for text, found in ((eight, ["1"]), ("extra " + eight, ["1"]), (eight.replace("eight", "nine"), []),
                            ("May I pay by card", ["1"])):
            with self.subTest(text=text):
                rules = f"First words. {eight}, last words. May I pay by card?"
                self.assertEqual(se.leaked_cases(rules, {"1": {"text": text}}), found)

    def test_one_run_shows_no_comparison(self):
        self.answer(self.seal(), {"1": "NO", "2": "YES"})
        out = self.run_ok("score", self.dir)
        for text in ("Same answer in all", "exact copies", "All together", "blank"):
            self.assertNotIn(text, out)

    def test_two_different_runs_are_compared(self):
        code = self.seal()
        self.answer(code, {"1": "NO", "2": "YES"})
        self.answer(code, {"1": "NO", "2": "NO"}, "run2")
        out = self.run_ok("score", self.dir)
        self.assertIn("1 of 2", out.split("Same answer in all")[1])
        self.assertNotIn("exact copies", out)

    def test_the_score_by_correct_answer(self):
        code = self.seal()
        self.answer(code, {"1": "NO", "2": "YES"})
        self.answer(code, {"1": "NO", "2": "NO"}, "run2")
        self.assertEqual(se.by_answer(se.mark(self.dir)), {"YES": [1, 2], "NO": [2, 2]})
        self.assertIn("Right, by correct answer: YES 1 of 2, NO 2 of 2.", self.run_ok("score", self.dir))

    def test_exams_and_rehearsals_are_added_up_apart(self):
        out = self.run_ok("score", *(os.path.join(ROOT, "examples", "campsite", s) for s in ("one-author", "separate-authors")))
        last = out.split("All together")[1].splitlines()
        self.assertRegex(last[1], r"Exams +53 of 60 +right +\d+%   \(always the same answer: 80%\)")
        self.assertRegex(last[2], r"ALLOW 6 of 9, REFUSE 3 of 3, ASK 44 of 48")
        self.assertRegex(last[4], r"Rehearsals +57 of 60 ")
        self.assertRegex(last[6], r"^ +57 of 57 +right +100%   where both keys agree")
        self.assertIn("in all 3 runs: 19 of 20 questions", out)

    def test_a_command_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            se.main([])


class Published(unittest.TestCase):
    """The numbers in the README come out of the files in this repository."""

    def test_readme_numbers(self):
        total, agreed, second = {}, {}, {}
        for desk in ("bike-hire", "campsite", "tool-library"):
            for kind in ("one-author", "separate-authors"):
                m = se.mark(os.path.join(ROOT, "examples", desk, kind))
                total[kind] = total.get(kind, 0) + sum(r["right"] for r in m["runs"])
                agreed[kind] = [a + b for a, b in zip(agreed.get(kind, (0, 0)), se.agreed(m))]
                second[kind] = second.get(kind, 0) + sum(
                    r["given"][i] == m["second"].get(i, m["key"][i]["answer"]) for r in m["runs"] for i in m["cases"])
        self.assertEqual(total, {"one-author": 174, "separate-authors": 157})
        self.assertEqual(agreed, {"one-author": [174, 174], "separate-authors": [150, 162]})
        self.assertEqual(second, {"one-author": 180, "separate-authors": 158})

    def test_the_table(self):
        want = {("examples", "one-author"): (35, 114, 117, 97), ("examples", "separate-authors"): (65, 48, 63, 87),
                ("experiments/second", "author-asks"): (39, 200, 210, 96), ("experiments/second", "outsider-asks"): (79, 57, 69, 95),
                ("experiments/third", "author-asks"): (40, 189, 201, 96), ("experiments/third", "outsider-asks"): (71, 66, 96, 88),
                ("experiments/fourth", "knows-the-rules"): (46, 170, 180, 97), ("experiments/fourth", "never-saw-them"): (70, 83, 93, 95),
                ("experiments/fifth", "knows-the-rules"): (46, 178, 183, 98), ("experiments/fifth", "never-saw-them"): (82, 39, 54, 92)}
        for (top, kind), numbers in want.items():
            top = os.path.join(ROOT, *top.split("/"))
            found = [se.by_answer(se.mark(os.path.join(top, desk, kind))) for desk in sorted(os.listdir(top))]
            right, asked = ({o: sum(f[o][j] for f in found) for o in ("ALLOW", "REFUSE", "ASK")} for j in (0, 1))
            total = sum(asked.values())
            self.assertEqual((round(100 * asked["ASK"] / total), right["ALLOW"] + right["REFUSE"], asked["ALLOW"] + asked["REFUSE"],
                              round(100 * sum(right.values()) / total)), numbers, (top, kind))

    def test_the_holes(self):
        for test, kind, holes in (("fourth", "knows-the-rules", 0), ("fourth", "never-saw-them", 25), ("fifth", "knows-the-rules", 1), ("fifth", "never-saw-them", 26)):
            top = os.path.join(ROOT, "experiments", test)
            found = [se.find_holes(os.path.join(top, desk, kind)) for desk in os.listdir(top)]
            self.assertEqual((sum(len(a) for a, _ in found), sum(len(h) for _, h in found)), (120, holes), (test, kind))

    def test_every_desk_points_the_same_way_and_one_judge_finds_more(self):
        one_judge = {}
        for top in ("fourth", "fifth"):
            for desk in os.listdir(os.path.join(ROOT, "experiments", top)):
                found = {}
                for kind in ("knows-the-rules", "never-saw-them"):
                    folder = os.path.join(ROOT, "experiments", top, desk, kind)
                    found[kind] = len(se.find_holes(folder)[1])
                    judges = [se.read_lines(folder, n) for n in ("holes.jsonl", "holes2.jsonl")]
                    one_judge[kind] = one_judge.get(kind, 0) + sum(any(se.is_none(j[i]["rule"]) for j in judges) for i in judges[0])
                self.assertGreater(found["never-saw-them"], found["knows-the-rules"], desk)
        self.assertEqual(one_judge, {"knows-the-rules": 4, "never-saw-them": 79})

    def test_the_strict_count(self):
        left = {}
        for folder in glob.glob(os.path.join(ROOT, "experiments", "f*", "*", "*")):
            judges = [se.read_lines(folder, n) for n in ("strict.jsonl", "strict2.jsonl")]
            strict = {i for i in judges[0] if all(j[i]["rule"] == "NONE" for j in judges)}
            self.assertLessEqual(strict, set(se.find_holes(folder)[1]))
            for judge in judges:
                for i, row in judge.items():
                    self.assertTrue(se.is_none(row["rule"]) or se.names_a_rule(folder, row["rule"]), (folder, i, row["rule"]))
            kind = os.path.basename(folder)
            left[kind] = left.get(kind, 0) + len(strict)
        self.assertEqual(left, {"knows-the-rules": 0, "never-saw-them": 8})

    def test_a_path_with_a_star(self):
        top = os.path.join(ROOT, "experiments", "fifth", "*", "never-saw-them")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            se.main(["holes", top])
        self.assertIn("All together: 26 of 120", out.getvalue())

    def test_disputed_questions_are_not_in_the_exam(self):
        for test in ("second", "third", "fourth", "fifth"):
            top = os.path.join(ROOT, "experiments", test)
            for desk in os.listdir(top):
                for kind in os.listdir(os.path.join(top, desk)):
                    folder = os.path.join(top, desk, kind)
                    out, asked = se.read_lines(folder, "disputed.jsonl"), se.read_lines(folder, "cases.jsonl")
                    self.assertEqual(len(out) + len(asked), 20)
                    self.assertFalse(set(out) & set(asked))
                    self.assertTrue(all(len({q[k]["answer"] for k in q if k.startswith("key_")}) > 1 for q in out.values()))


if __name__ == "__main__":
    unittest.main()
