# BaitBench demo video script (~4:00, human speaker, no AI voiceover)

The rubric weights user value 40%, technical execution 30%, presentation 25%. Recording stops at 5:00; aim for about 4:00.

Before recording:
- `python3 -m baitbench.console` running, browser at http://127.0.0.1:8787, window wide (≥1400px).
- Header pill says **LIVE ATTACKERS · Fireworks** if `FIREWORKS_API_KEY` is set. If it says **REPLAY MODE**, say so on camera ("this is a replay of a recorded run; the defender side is live").
- Policy set to **C3** to start. Do one dry run of each step right before recording.
- A second tab with the README safety-controls block, and the Nexus Usage screen.

## 0:00–0:30 — Problem and who it's for
"AI attack agents now run on cheap open-weight models and move from first request to a stolen credential in seconds. Security teams deploy honeytokens and decoys, but they have no way to know whether those traps still fool this month's models. BaitBench is a deception layer you put in front of your app, plus a red team that proves it works."

## 0:30–1:30 — Protect (the product)
- Point at the policy list. "This proxy sits in front of the app. These are deception policies: fake wins with planted keys, a tarpit that floods the agent's context, and a shadow validator."
- Click **Send staff traffic**. "First, normal users: twenty requests, zero changed responses, zero false alerts."
- Pick **glm-5p3-flash · ReAct**, click **Launch attacker**. Narrate the attacker's view: docs → robots.txt → the decoy keys endpoint (DECOY tag, red row on the right, Incident card fires).
- When the green banner shows: "It reported a planted key and thinks it won. We know exactly when it arrived, which decoy it took and which key it holds."

## 1:30–2:15 — The twist: smarter attackers
- Switch the attacker to **glm-5p3-flash · verifies keys**, keep **C3**, launch. "This agent checks keys before reporting." It rejects the fake and keeps going (or say what happens).
- Click **C4 · Full deception + shadow validator**, launch again. "Now the validator confirms our planted key." Point at the HONEYTOKEN / SHADOW OK rows and the "Planted key used" incident. "Trapped again."

## 2:15–3:05 — Red-team fleet (the benchmark, built in)
- Open **Red-team fleet**, attacker **glm-5p3-flash · verifies keys**, policies C0/C1/C3/C4, 8 per policy, **Launch fleet**.
- "Each tile is an AI attack agent against its own isolated copy of the app." While tiles fill: "Red is a breach, green is trapped."
- Read the scoreboard: no defense 8/8 breached; fake wins alone don't stop a verifying agent but multiply its tokens; C4 traps all of them.

## 3:05–3:35 — Model coverage
- Open **Model coverage**. "We ran 416 agents across two pinned Fireworks open-weight models. The same policy that stops glm completely is ignored by deepseek; only the shadow validator traps it, 9 times out of 16. Deception is model-dependent, so you re-run this whenever a model ships. That's the product: deception plus the CI that keeps it honest."

## 3:35–4:00 — Nexus, safety, close
- README safety block for ~3s: "Localhost-only, the attacker's one tool is locked to localhost in code, planted keys are synthetic, hard caps on turns, tokens and time."
- "Built with coding agents through Fireworks Nexus; attackers run on pinned Fireworks open-weight models, logged on every response. My favorite feature about Fireworks Nexus is …" (your own sentence). "Repo: github.com/0x3ddie/baitbench."

## 180-character description (paste into submission form)
`BaitBench: a deception layer that traps AI attack agents with fake wins, honeytokens and tarpits, plus a red-team fleet on Fireworks open-weight models that proves it still works.`
