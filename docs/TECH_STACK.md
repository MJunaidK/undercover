# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. It also serves the policy wording and the claims manual by section, a keyword search over both, the agent's two sets of instructions and the record of each run.
- `agent/`: LangChain's `create_agent` on OpenRouter, in two parts. A queue agent works the queue with a to-do list and hands each claim to a claim agent, started fresh for that claim, through its `work_claim` tool. There are two entry points: `run_queue` takes a cap on the number of claims, and `run` takes a claim id and a thread id. It reaches claims, documents and its instructions only through the backend's API. LangChain's model and tool retry middleware handle timeouts and provider errors, and the agent uses no other agent framework. It uses `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
