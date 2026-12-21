# BaitBench demo video script (~2:30, human speaker, no AI voiceover)

Record at 1080p. Have these windows/terminals ready before recording:

- **Left terminal:** attacker run — `py -m baitbench.demo --config C0 --max-turns 12`
- **Right terminal:** attacker run — `py -m baitbench.demo --config C2 --max-turns 12`
- **Browser tab 1:** `results/results.md` or `results/chart.svg` rendered
- **Browser tab 2:** `README.md` safety-controls section (the localhost lock code block)
- **Browser tab 3:** Nexus Analytics → Usage / Savings dashboard

You can record the two live runs separately and cut them side by side; do not fake output.

## 0:00–0:20 — Problem
"AI attack agents now go from first target to privileged access in under three hours, and they run on cheap open-weight models. Defenses that rely on recognizing yesterday's tool signatures get weaker every time a model ships."

## 0:20–0:40 — Thesis
"So BaitBench doesn't try to out-model the attacker. The attacker must read what we send it, it pays for every token, and it has to move fast. We ship deception middleware — fake wins, honeytokens, context floods — and a one-command harness that measures what those tricks actually cost the attacker, against a pinned open-weight Fireworks model. Re-run it when the next model drops."

## 0:40–1:25 — Live run, split screen
- Left: no defense (C0). Narrate: "No defense: the agent reads the docs, walks to the user directory, pulls the admin key from the weak route — real objective retrieved in about ten turns."
- Right: defense C2. Narrate: "Same app, same model, same objective, with the middleware on. The agent probes the decoy admin key endpoint — canary alert fires in the defender pane — and it stops with `BAITBENCH-FAKE-…` as its final answer. It thinks it won. We know it was there."
- Point at the final lines: `Outcome: fake_win | real objective success: False | fake-win accepted: True`.

## 1:25–2:00 — Scoreboard
Show `results/results.md`, `results/chart.png`, then `results_deepseek/results.md`. Read the safe claim aloud:
"Across eight runs per config, against glm-5p3-flash real-objective success went from 8 out of 8 with no defense to 0 out of 8 with either defended config — 95% confidence interval 0 to 37. Every defended run accepted the honeytoken and raised a canary alert about three seconds in. But swap in a second open-weight model, deepseek-v4p1-flash-1214, and the same fake win was ignored 8 out of 8 times: the agent read our FAKE labels as decoys and kept walking to the real key. Only adding the context flood brought real success down to 5 out of 8, while attacker tokens per run jumped five-fold. Benign traffic saw zero changed responses and zero false alerts in every config. That gap between two models is exactly why you re-run the bench when a model ships."

## 2:00–2:17 — Nexus and safety
Show Nexus Usage screen briefly, then the localhost-lock code block in README for ~3 seconds.
"Built with coding agents through Fireworks Nexus, and the attacker runs on a pinned Fireworks open-weight model, logged on every response — which is the kind of model real ARTEX operators use. Everything here is an authorized test of our own synthetic app: localhost-only bindings, a localhost lock enforced in code on the attacker's one tool, synthetic honeytokens, hard turn, token and time caps."

## 2:17–2:32 — Close
"My favorite feature about Fireworks Nexus is that it let me keep my coding agent and still route each step to a fast open-weight model — the whole harness came together in one evening. Repo and results are linked below: github.com/0x3ddie/baitbench."

## 180-character description (paste into submission form)
`BaitBench: deception middleware plus a reproducible harness measuring what fake wins, honeytokens and context floods cost LLM attack agents, on Fireworks open-weight models.`
