# BaitLayer and BaitBench demo video script (~4:00, human speaker, no AI voiceover)

The rubric weights user value 40%, technical execution 30%, presentation 25%. Recording stops at 5:00; aim for about 4:00.

Before recording:
- Run `docker compose -f compose.demo.yaml up --build` once from the repo root to cache the images. Press Ctrl+C. Keep the terminal beside a browser tab for the first 30 seconds.
- `python3 -m baitbench.console` running, browser at http://127.0.0.1:8787, window wide (≥1400px).
- Header pill says **LIVE ATTACKERS · Fireworks** if `FIREWORKS_API_KEY` is set. If it says **REPLAY MODE**, say so on camera ("this is a replay of a recorded run; the defender side is live").
- Policy set to **C3** to start. Do one dry run of each step right before recording.
- A second tab with the README safety-controls block, and the Nexus Usage screen.

## 0:00–0:30 — Install BaitLayer
1. Run `docker compose -f compose.demo.yaml up --build`. “Our app is a stock Nginx server. This command starts it and puts BaitLayer in front of it. For your own app, give the container your app’s URL.”
2. Click the **App** link in the terminal. “Here’s the normal site. The alert log is quiet.”
3. Click **Decoy** in the terminal. Point to `decoy_hit` and `/legacy/admin`. “Nginx has no admin panel. BaitLayer served this one and logged my visit. The keys are synthetic. That took zero model calls.”

## 0:30–1:30 — Measure the effect in BaitBench
- Switch to the local benchmark console. “Would an AI agent take the bait? We use Fireworks to test different defenses on an isolated app.” Point to the experimental policies in the lab.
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
- README safety block for ~3s: "The benchmark agent can only reach localhost. Its keys are synthetic, and we cap turns, tokens and time."
- "Built with coding agents through Fireworks Nexus; attackers run on pinned Fireworks open-weight models, logged on every response. My favorite feature about Fireworks Nexus is …" (your own sentence). "Repo: github.com/0x3ddie/baitbench."

## 180-character description (paste into submission form)
`BaitLayer adds decoys to a web app with one Docker container. BaitBench measures how often AI agents on Fireworks take the bait in a controlled test.`
