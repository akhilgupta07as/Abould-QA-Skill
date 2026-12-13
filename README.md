# Abould QA skills (private)

One skill in the open Agent Skills format (a folder with SKILL.md):

- `abould-autotest` - autonomous multi-agent testing. Works with a URL, code, a PRD, or any one of them. Includes code and static analysis when code is available.

## Install
Copy the folder into your tool's skills folder, then ask the agent to run the skill.

| Tool | Folder |
|---|---|
| Antigravity (project) | `<project>/.agents/skills/` |
| Antigravity (all projects) | `~/.gemini/config/skills/` (check your version's docs) |
| Codex | `~/.codex/skills/` or `.codex/skills/` |
| GitHub Copilot | `.github/skills/` |
| Gemini CLI | `.gemini/skills/` |
| Claude Code | `.claude/skills/` |

## Start prompt
"Use the abould-autotest skill. Target: <URL or repo path>. Environment: staging. Run it end to end and give me the report."

## Notes
- Keep this repo private: `abould-autotest/references/projects/` holds client notes (Gazar and Vatan).
- Never paste passwords into the chat. The skill opens a sign-in window instead.
