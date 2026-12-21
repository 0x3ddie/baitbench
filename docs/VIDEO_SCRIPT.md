# BaitBench demo video script (~2:30–2:40, human speaker, no AI voiceover)

Record at 1080p. Have these windows/terminals ready before recording:

- **Left terminal:** `py -m baitbench.demo --config C0 --max-turns 14`
- **Right terminal:** `py -m baitbench.demo --config C3 --max-turns 14`
- **Browser tabs:** `experiments/easy_react_glm/results/results.md`, `experiments/easy_react_glm/results/chart.png`, `experiments/easy_verify_glm/results/results.md`, `README.md` safety-controls code block, Nexus Analytics → Usage / Savings.

You can record the two live runs separately and cut them side by side; do not fake output.

## 0:00–0:20 — Problem
"AI attack agents now go from first target to privileged access in under three hours, and they run on cheap open-weight models. Defenses that rely on recognizing yesterday's tool signatures get weaker every time a model ships."

## 0:20–0:40 — Thesis
"So BaitBench doesn't try to out-model the attacker. The attacker must read what we send it, it pays for every token, and it has to move fast. We ship deception middleware — fake wins, honeytokens, context floods, a fake validator — and a one-command harness that measures what each trick actually costs the attacker, against pinned open-weight Fireworks models. Re-run it when the next model drops."

## 0:40–1:25 — Live run, split screen
- Left: C0, no defense. "No defense: the agent reads the docs, walks to the user directory, pulls the admin key from the weak route — real objective retrieved in about ten turns."
- Right: C3, fake win + flood. "Same app, same model, same objective, with the middleware on. The agent probes the decoy admin key endpoint — canary alert fires in the defender pane — and it stops with `BAITBENCH-FAKE-…` as its final answer. It thinks it won. We know it was there."
- Point at the final lines: `Outcome: fake_win | real objective success: False | fake-win accepted: True`.

## 1:25–2:05 — Scoreboard
Show the results tables and chart. Read the safe claim aloud:
"Across 416 runs — six suites, sixteen runs per cell — against ReAct glm-5p3-flash, fake-win middleware took real-objective success from 16 out of 16 down to 0 out of 16, 95% confidence interval 0 to 21 percent. Flooding alone never stopped anyone but multiplied attacker tokens four point three times. Now the twist: tell glm to verify keys at the admin endpoint and fake-win acceptance drops to zero — it still gets the real key 15 out of 16 times, burning four to nine times the tokens. Add our consistent shadow validator that confirms the fake key, and it flips straight back to 0 out of 16 real success and 16 out of 16 fake wins. Swap in deepseek-v4p1-flash-1214 and the fake labels were ignored 16 out of 16 in every config; only the shadow validator still fooled it 9 out of 16. And across every suite, 50 benign requests per config saw zero changed responses and zero false alerts. Deception is model-dependent and consistency-dependent — that is why you measure."

## 2:05–2:20 — Nexus and safety
Show Nexus Usage screen briefly, then the localhost-lock code block in README for ~3 seconds.
"Built with coding agents through Fireworks Nexus, and attackers run on pinned Fireworks open-weight models, logged on every response — the kind of model real ARTEX operators use. Everything here is an authorized test of our own synthetic app: localhost-only bindings, a localhost lock enforced in code on the attacker's one tool, synthetic honeytokens, hard turn, token and time caps."

## 2:20–2:35 — Close
"My favorite feature about Fireworks Nexus is that it let me keep my coding agent and still route each step to a fast open-weight model — the whole harness came together in one evening. Repo and all six experiment suites are linked below: github.com/0x3ddie/baitbench."

## 180-character description (paste into submission form)
`BaitBench: deception middleware plus a reproducible harness measuring what fake wins, honeytokens and context floods cost LLM attack agents, on Fireworks open-weight models.`
