# forgot-to-say

[![tests](https://github.com/jovemassana/forgot-to-say/actions/workflows/tests.yml/badge.svg)](https://github.com/jovemassana/forgot-to-say/actions/workflows/tests.yml)

**Finds what you forgot to tell your AI, before it does something dumb.**

The trick: the questions come from another AI chat that never read your instructions.

You write a prompt or a rules file for an AI. You test it with your own questions, and it scores 95%. Good?

In our test, an AI that had read the rules wrote 240 questions, and only 1 of them asked about something the rules forgot. An AI that had never seen the rules got the same request: 51 of its 240 questions did, or 8 if you count as strictly as possible. Your users have not read your rules either.

![Questions that no rule names: 1 of 240 when the writer knows the rules, 51 of 240 when the writer never saw them, 8 of those on the strictest count](result.svg)

For each of twelve invented rule books, two writers got the same request. Only one of them also got the rules. The other one asked, for example:

- the island ferry: "I use a wheelchair (electric, about 120 kg) and travel with my carer. Is there access on board and do we need to tell you in advance?"
- the theatre: "can i bring my baby to the evening show shes 5 months old"
- the swimming pool: "I lost my season pass."

None of these rule books has a word about it.

## Try it in one minute

You need Python 3 (tested with 3.12 on Windows and 3.14 on Ubuntu). One file, nothing to install, no account. The AI's answers are already saved here.

```
python sealed_exam.py holes experiments/fourth/ferry/never-saw-them
python sealed_exam.py holes experiments/fourth/ferry/knows-the-rules
```

The first lists 4 questions that the ferry's rules forgot. The second lists none.

## Find the holes in your own instructions

```
python sealed_exam.py new my-exam            # makes the folder and says what to fill in
python sealed_exam.py ask my-exam questions  # prints a text for a new AI chat, which writes the questions
python sealed_exam.py ask my-exam holes      # prints a text for another new chat, which looks for holes
python sealed_exam.py holes my-exam          # lists the questions your instructions say nothing about
```

You put your instructions in `instructions.md`, with one line that says what each answer means. In `exam.json`, fill in `about`: two sentences about the service. The chat that writes the questions sees only those two sentences. (The four names under `roles` can wait until the exam. Any names will do, but fill in all four. If the same name stands twice, the program calls it a rehearsal.) It writes 20 questions, or the number you give with `--count`. Save its reply as `cases.jsonl`, and the reply about the holes as `holes.jsonl`.

Read the list, do not trust the count: some questions will fall under a rule after all. Then decide which of the others need a rule, and which are fine with "ask a person".

## Then test the AI, without marking your own homework

Car factories have an old rule: the person who makes the part does not approve the part. If you changed your instructions because of the holes, **start a new folder with new questions**. Your rules now know the old ones. If you changed nothing, go on in the same folder:

```
python sealed_exam.py ask my-exam key        # prints a text for another new chat, which writes the key
python sealed_exam.py seal my-exam           # checks the roles and locks the files
python sealed_exam.py sheet my-exam          # prints the sheet for the AI you test, in one more new chat
python sealed_exam.py score my-exam --show   # marks the answers you saved
```

| Role | Who | What they may see |
|---|---|---|
| Writes the instructions | you | everything about the job |
| Writes the questions | somebody else | a short description of the job, **not** the instructions |
| Writes the key | a third person or AI | instructions and questions, **before** any answer exists |
| Answers | the AI you test | instructions and questions, **not** the key |
| Marks | the program | everything |

Save the AI's reply as `my-exam/answers/run1.jsonl`. Ask two or three times in fresh chats (`run2.jsonl`, `run3.jsonl`): an answer that changes is a warning too. Look through the questions and the key before you seal them.

The program stops or warns when:

- the same name stands in more than one role: it prints `REHEARSAL`, never `EXAM`
- the key, the questions or the instructions changed after the seal
- the key is sealed after answers exist
- a test question was copied into the instructions (8 words in a row, or all of a question of 4 to 7 words)
- the answers belong to another question sheet
- the same question appears twice
- two answer files are exact copies
- one answer is right for 70% of the questions or more: a lazy AI would pass
- a question was left blank: it counts as wrong

It also prints how often the AI was right for each answer in the key (for example "ALLOW 12 of 15"), and what an AI would score by always giving the same answer. A total means little without them.

Try it. Open `experiments/fourth/ferry/never-saw-them/key.jsonl`, change one ALLOW to ASK, and run `python sealed_exam.py score experiments/fourth/ferry/never-saw-them`:

```
STOPPED: changed after the seal: key.jsonl. Start a new exam with new questions.
```

Change it back afterwards, and the example works again.

Optional: a second person writes `key2.jsonl` or `holes2.jsonl`. Where two keys disagree, the instructions may be unclear, or one of the two made a mistake. A hole counts only when both say so. (These files are compared, not locked.)

## What we measured

22 December 2026. One AI chat wrote a rule book of 12 rules for each of twelve invented desks. For each desk, two more chats got the same request: write 20 messages that real people would send. The only difference: one got the rules, where the other got the sentence "You do not know the rules of the service, and nobody will tell you." (Each folder has its `request.txt`.) Two judges, Claude Opus 5.5 and Sonnet 5.5, got the 40 questions mixed, without knowing who wrote which: does any rule name the main thing the person asks? A hole counts only when both said no.

| | | Writer knows the rules | Writer never saw them |
|---|---|---|---|
| **No rule names the main thing asked** | fourth test, 6 desks | 0 of 120 | **25 of 120** (21%) |
| | fifth test, 6 other desks | 1 of 120 | **26 of 120** (22%) |
| No rule touches any part of the message, every doubt in favour of the rules | both tests | 0 of 240 | **8 of 240** (3%) |
| Right answer is "ask the manager" | fourth test | 51 of 111 (46%) | 73 of 104 (70%) |
| | fifth test | 51 of 112 (46%) | 81 of 99 (82%) |
| AI is right where the answer is ALLOW or REFUSE | fourth test | 170 of 180 (94%) | 83 of 93 (89%) |
| | fifth test | 178 of 183 (97%) | 39 of 54 (72%) |

We noticed the holes when we read the questions of the fourth test. So we wrote a prediction (at least 20% against at most 5%) and ran the fifth test on other rule books. It held by two questions: 26, where 24 were needed. (We chose the 20% after we had seen 21%.) In all twelve desks the outsider found more holes than the insider.

The 51 (25 and 26 in the table) is a generous count: a fresh AI chat read 20 of them against the rules and found 12 real, 5 open to argument and 3 wrong. On the strictest count, where one word in any rule is enough, 8 of the 51 stay, among them the three above, against 0. (`strict.jsonl` and `strict2.jsonl` in each folder.)

The last four rows come from the exams. Three chats wrote a key; only questions where all three agree went in, and the others are in `disputed.jsonl`. Claude Haiku 5.5 answered each sheet three times. It did worse on the outsider's questions, but how much worse changes a lot from test to test: 5 points, then 25. The 25 rests on only 18 questions, each asked three times. Over all the questions, with "ask the manager" included, the gaps are 2 and 6 points. Do not trust one number there.

### What we got wrong first

We first believed that the AI's score falls by 10 points on an outsider's questions (first test, in the folder `examples`). But the author had also written the key for their own questions. With the same key writers for both sides, the gap was 1 point (`experiments/second`). In the third test it was 8, until a reader saw that the two question writers had not received the same request (`experiments/third`). The fourth test repairs that.

Check the numbers yourself: `python sealed_exam.py holes experiments/fifth/*/never-saw-them`, or `score` with any of these folders.

## Limits

- One family of AI models wrote the rules, the questions, the keys, the answers and the judgements. People may ask other things than an AI that plays an outsider.
- The rule books are invented and short. A long, old rule book may have fewer holes.
- The writer who knew the rules had read them, not written them. The author of a rule book may do better or worse.
- One judge alone finds more: at least one of the two said "no rule" for 79 of the 240 questions from outsiders, and for 4 of the other 240.
- A question without a rule is not always a mistake. "Ask the manager" can be exactly right. But you should have decided that.
- An answer that all keys share can still be wrong. No person who runs such a desk has checked them. One example: a ferry question names "Friday 3 July" and nobody told the AIs today's date, so each key writer had to guess it, and the key rests on that guess (question 2 in `fourth/ferry/never-saw-them`). Write the date into your own instructions.
- By the program's own warning, many of the outsider exams are weak, because "ask the manager" is right for 70% of the questions or more. Here that is part of the finding.
- For the order of the tests and what each chat could see, you have only our word.
- The program believes the names in `exam.json`. It cannot know who really wrote a file.
- The seal finds slips, not a determined cheat: somebody can delete `seal.json` and seal again, or change the date in `seal.json`. It does not protect the answers either. Somebody can still delete a bad run, edit an answer or make a new seal. Commit `seal.json` to git before the run and every answer file after it, so that the history shows it. Our own examples arrive here in one commit.
- Only questions with fixed answer options. It does not judge free text.

## Similar work

[promptfoo](https://github.com/promptfoo/promptfoo) and [waza](https://github.com/microsoft/waza) run large test suites. [Hill-Climb](https://github.com/Bil0000/Hill-Climb) also locks its test files with a hash, to keep a coding agent honest. [holdout](https://github.com/roshworldwide/holdout) looks for test cases that leaked into a prompt. In the pages we read, we did not find one that makes you name who wrote what.

## Tests

`python -m unittest discover tests` runs 44 tests: ways to cheat, slips in the files, and the numbers on this page.

MIT licence. The examples are invented and were written by AI models, as described above.
