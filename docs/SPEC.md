# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy, our policy wording and our claims manual. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, and the sections of the policy wording and the claims manual that apply
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

Our goal is to handle claims straight through, as accurately as our handlers do.

## How the agent works the queue

Our claims are getting harder, with more documents, more rules to weigh and more to look up, so the agent organizes its own work.

- One run works the whole queue. We start the agent once and it works every waiting claim, choosing the order itself, then finishes with a short summary for the handlers. For trials we can start a run capped at a number of claims, with the rest left waiting. We can also run it on one named claim.
- The agent plans its work as a to-do list and keeps it up to date as it goes. Each item is to do, in progress, done or left for a handler.
- Each claim is handed to a fresh helper that works that one claim from a clean start and reports back in a line: the decision and payout, or what went wrong. Every step on a claim is recorded on that claim.
- The agent is not handed whole documents. For each claim it finds and reads the sections of the policy wording and the claims manual that it needs.
- Problems are put right automatically. A claim that fails before it is decided goes back in the queue to be tried again, and a claim that fails twice is left for a handler. One bad claim never stops a run or leaves a claim stuck in progress, and no claim is ever decided or paid twice. Before it finishes, the agent checks that it has not missed a waiting claim within its cap.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- The to-do list for the current run, so we can see what the agent means to do and how far it has got, and the summary it writes at the end.
- Each claim in full, with the agent's decision and its reasons, and the sections of the wording and the manual it read.
- What the agent is doing on a claim while it works, step by step.
- The agent's instructions for running the queue and for working a claim, read only.

## Rules

- A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay.
- Decisions follow the policy wording. Where the wording leaves a question open, they follow the claims manual.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-in. Everyone who uses the screens sees everything.
- No real payments.
- No messages to customers.
- A way for a handler to take back a claim left for them from the screens. Handlers deal with those claims by hand.
