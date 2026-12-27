# Spirits Category Agent

**A local AI agent that answers questions about Iowa liquor sales and checks its own numbers before showing them.**

**Scored 19 of 20 on a 20-question test, with no wrong numbers shown.** Runs on Qwen3.5 9B on a laptop with 8 GB of video memory, with no API fees.
![The agent answers one question with verified numbers and declines another](agent-demo.png)

It uses the data from my [Iowa Spirits Outlook](https://github.com/RaulEDataAnalysis/iowa-spirits-outlook) project.

## How it works

1. You ask a question.
2. The model picks one of five tools. It never writes SQL.
3. The tool returns finished numbers, so the model does no math.
4. A checker written in plain Python compares every number in the answer with the tool results.
5. If a number doesn't match, the model gets two chances to fix it. After that, the answer is blocked.

If the data can't answer the question, the agent says so.

| Tool | What it returns |
|---|---|
| `get_spirit_sales` | Sales and liters by year for one spirit type |
| `compare_spirits` | Spirit types ranked by growth |
| `get_rtd_by_size` | Ready-to-drink sales by bottle size |
| `get_forecast` | 2027 forecast and how far off the model was |
| `cannot_answer` | Lets the agent decline |

## Run it

You need Python 3.10 or later and [Ollama](https://ollama.com) with a model that supports tools.

```
pip install -r requirements.txt
python agent.py "Which bottle size is growing in grocery?"
python run_test.py
```
For a web page, run `python web.py` and open http://localhost:8000. It only works on your own computer.

It uses `qwen3.5-agent` by default. Set `MODEL` to use another one. It reads the saved data in `data/`, so you don't need a Google Cloud account.

To query BigQuery live, in PowerShell:

```
gcloud auth application-default login
$env:DATA_SOURCE = "bigquery"
$env:GCP_PROJECT = "your-project-id"
python agent.py
```

Queries are fixed, only read data, and are refused if they would scan more than 100 MB.

## Test results

The test has 20 questions: 13 with a number, 3 with a name, and 4 the agent should refuse. Every answer is in `results_first_run.csv` and `results_second_run.csv`.
In the results files, check the `passed` column. `cannot_answer` is the correct result for questions 5, 18, 19, and 20, because the data doesn't contain those answers.

| Run | Score | What happened |
|---|---|---|
| Five starter questions | 4 of 5 | The checker read "2026," as a sales figure |
| First full run | 18 of 20 | Two misses, both caused by my test code |
| Second full run | 19 of 20 | One real miss by the model |

**The two misses on the first full run:**

1. **The scorer was wrong.** The agent said sales were "12.2% below their 2021 level." That was right, but the scorer didn't count "below" as a drop.
2. **The checker was wrong.** It blocked a correct 35.7% because it skipped any field with "year" in its name, including `model_miss_last_year_pct`.

I fixed both and added tests. I did not change the model, its instructions, or the questions.

**The miss on the second full run:** asked how club ready-to-drink sales changed, the model picked the bottle size tool, which has no total, and did its own math. The checker blocked the number, and the model declined to answer. It got the same question right on the first run.

## Privacy

With the saved data, the model and files stay on the computer, so nothing goes to an outside AI company. That is private, but it is not full security: there are no logins or encryption. Live BigQuery mode sends queries to Google Cloud.

## Where it can fail

- Results vary. The same question can pass on one run and fail on the next.
- The checker confirms that a number exists in the tool results. It can't tell if the number has the wrong label. In one answer, the agent said tequila was 10.4% of club sales "over this period," but that was the share for 2026 only.
- It checks numbers, not words. A wrong claim with no number in it can get through.
- Sales are what stores bought from the state, not what shoppers bought.

## Files

| File | What it does |
|---|---|
| `agent.py` | The loop that runs the model and tools |
| `web.py` | A local web page for the agent |
| `tools.py` | The five tools and fixed SQL |
| `checker.py` | The number checker |
| `run_test.py` | Scores the agent on `questions.csv` |
| `tests/` | Code tests that need no model |

## Source

State of Iowa, Department of Revenue: Iowa Liquor Sales, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). I grouped the data by year. I used Claude to help write the code and the test questions.
