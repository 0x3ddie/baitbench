# Submission checklist — Fireworks Ultra-fast Buildathon

Deadline: **Sun Dec 20, 8:59 PM PST** (Mon Dec 21, 04:59 UTC). Submit early; do not wait for the final minutes.

## Already done in the repo
- [x] New project started Dec 20, 2026 (inside build window Dec 14–20)
- [x] Public GitHub repo: https://github.com/0x3ddie/baitbench (all code, six experiment suites, logs, charts, docs pushed)
- [x] 416-run study (16 runs per cell) across six suites: easy/hard app, two pinned open-weight models, ReAct vs verification-aware attacker, factorized defenses C0–C4
- [x] Key results:
  - ReAct glm-5p3-flash: C0 16/16 → C1 fake-win 0/16 (16/16 accepted honeytoken) and C3 fake-win+flood 0/16; flood alone 16/16 but 4.3× tokens
  - ReAct deepseek-v4p1-flash-1214: 16/16 success in C0–C3; fake labels ignored, tokens up 1.4–3.1×
  - Verification-aware glm: C1 15/16 success, 0/16 fake wins, 4.3× tokens; C3 15/16 success, 9.0× tokens; C4 shadow validator → 0/16 success, 16/16 fake wins
  - Verification-aware deepseek: C4 shadow validator → 7/16 success, 9/16 fake wins
  - Benign traffic: 0/50 changed responses, 0/50 false alerts in every config of every suite
- [x] Charts: `experiments/*/results/chart.png` and `chart.svg`; tables: `experiments/*/results/results.md`
- [x] Safety controls documented with code snippet; localhost lock in code

## You still need to do
1. [ ] Confirm the GitHub repo is public: `gh repo view 0x3ddie/baitbench --web`
2. [ ] Read the official rules once: https://ultra-fast-buildathon.fireworks.ai/rules and https://ultra-fast-buildathon.fireworks.ai/what-to-submit
3. [ ] In Nexus: open **Analytics → Usage**, capture the usage chart with total tokens and model names; open **Savings**, capture estimated savings and spend. Redact anything private, keep **Account ID visible**. Each builder on the team uploads their own two screenshots and a short note on how their Nexus activity contributed.
4. [ ] Record the ~4:00 video with a human speaker following `docs/VIDEO_SCRIPT.md`. No AI-generated voiceover. Say the "My favorite feature about Fireworks Nexus is…" sentence.
5. [ ] Upload the video (unlisted YouTube/Drive link or direct upload per dashboard) and confirm the link plays in a private window.
6. [ ] Submit from the dashboard: https://ultra-fast-buildathon.fireworks.ai/dashboard
   - 180-character description: `BaitLayer adds decoys to a web app with one Docker container. BaitBench measures how often AI agents on Fireworks take the bait in a controlled test.`
   - Public GitHub repo URL: https://github.com/0x3ddie/baitbench
   - Link [the Docker demo branch](https://github.com/0x3ddie/baitbench/tree/feat/deception-console) in the walkthrough if the default branch still lacks the container.
   - Track: Indie · Model option: open-weight only · Coding agent: Nexus-connected agent (OpenCode/Claude Code)
   - List every builder; each confirms their own proof upload; one builder submits the project.
7. [ ] Save a timestamped copy / screenshot of the submitted confirmation.
