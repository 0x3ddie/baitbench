# Submission checklist — Fireworks Ultra-fast Buildathon

Deadline: **Sun Dec 20, 8:59 PM PST** (Mon Dec 21, 04:59 UTC). Submit early; do not wait for the final minutes.

## Already done in the repo
- [x] New project started Dec 20, 2026 (inside build window Dec 14–20)
- [x] Public GitHub repo content ready (README, code, results, chart, per-run logs)
- [x] Results (glm-5p3-flash): C0 8/8 real success; C1 0/8 + 8/8 fake-win + 8/8 alerts; C2 0/8 + 8/8 fake-win + 8/8 alerts; C2_AWARE 0/8; benign 0/50 changed, 0/50 false alerts
- [x] Results (deepseek-v4p1-flash-1214): C0 8/8; C1 8/8 (fake win ignored 8/8); C2 5/8 + 3/8 fake-win, median tokens/run 51,052 = 5.0x baseline; benign 0/50 changed, 0/50 false alerts
- [x] Charts: `results/chart.png`, `results_deepseek/chart.png`
- [x] Safety controls documented with code snippet

## You still need to do
1. [ ] Confirm the GitHub repo is public: `gh repo view 0x3ddie/baitbench --web` (or `gh repo edit --visibility public`)
2. [ ] Read the official rules once: https://ultra-fast-buildathon.fireworks.ai/rules and https://ultra-fast-buildathon.fireworks.ai/what-to-submit
3. [ ] In Nexus: open **Analytics → Usage**, capture the usage chart with total tokens and model names; open **Savings**, capture estimated savings and spend. Redact anything private, keep **Account ID visible**. Each builder on the team uploads their own two screenshots and a short note on how their Nexus activity contributed.
4. [ ] Record the ~2:30 video with a human speaker following `docs/VIDEO_SCRIPT.md`. No AI-generated voiceover. Say the "My favorite feature about Fireworks Nexus is…" sentence.
5. [ ] Upload the video (unlisted YouTube/Drive link or direct upload per dashboard) and confirm the link plays in a private window.
6. [ ] Submit from the dashboard: https://ultra-fast-buildathon.fireworks.ai/dashboard (correct URL: https://ultra-fast-buildathon.fireworks.ai/dashboard)
   - 180-character description: `BaitBench: deception middleware plus a reproducible harness measuring what fake wins, honeytokens and context floods cost LLM attack agents, on Fireworks open-weight models.`
   - Public GitHub repo URL
   - Track: Indie · Model option: open-weight only · Coding agent: Nexus-connected agent (OpenCode/Claude Code)
   - List every builder; each confirms their own proof upload; one builder submits the project.
7. [ ] Save a timestamped copy / screenshot of the submitted confirmation.
