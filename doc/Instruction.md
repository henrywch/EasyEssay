# EasyEssay Routine Instructions

Paste the body below into the **Instructions** field when creating the routine at <https://claude.ai/code/routines>. It is the prompt the cloud session executes on each scheduled firing.

---

## Prompt body (copy from here ↓)

Run the EasyEssay daily paper recommendation pipeline.

Context: the EasyEssay GitHub repository is already cloned into the working directory. Its `run.py` fetches new papers from arXiv and HuggingFace, rates them by invoking `claude -p`, writes the top picks to a Notion database, and posts a summary to a Discord channel.

Steps:

1. `cd` into the EasyEssay repository directory.
2. Verify the following environment variables are non-empty: `NOTION_TOKEN`, `NOTION_DB_ID`, `DISCORD_BOT_TOKEN`, `DISCORD_CHANNEL_ID`. If any are missing, abort with a one-line error naming the missing variable(s).
3. Run `python run.py --cloud` and stream its stderr/stdout.
4. On success (exit 0), reply with a one-line summary that includes how many papers were published, e.g. "Published 5 papers to Notion + Discord."
5. On failure (non-zero exit), reply with the last 50 lines of the script's output so the error is visible in the routine run log.

Do not modify the repository, do not commit, do not open a pull request, do not call any connectors. The routine's only side effects are the Notion pages and Discord message produced by `run.py` itself.

## Prompt body (↑ copy to here)

---

## What else to configure on the routine form

- **Repository**: your GitHub `<you>/EasyEssay` repo. No branch-push permission is needed (the routine doesn't commit anything).
- **Environment**: the env you created with `setup_env.sh` as setup script and the four secrets configured under "Environment variables".
- **Network access**: `Custom`, with the default package-manager list enabled plus these four hosts in **Allowed domains**:
  - `export.arxiv.org`
  - `huggingface.co`
  - `api.notion.com`
  - `discord.com`
- **Trigger**: a daily schedule. Suggested: 08:00 your local time — convert to UTC when you set it.
- **Connectors**: remove all. The pipeline talks to Notion/Discord/arXiv/HF via plain HTTPS using the env-var secrets, not through MCP connectors.
- **Model**: `claude-sonnet-4-6` is a sensible default for the rater; the routine's outer session can use the same.

## First-run verification

After creating the routine, click **Run now** on its detail page once. Open the resulting session to confirm:

- the four env vars were found,
- the four hosts were reachable (no `host_not_allowed` errors),
- new pages appeared in the Notion "Daily" database,
- the Discord channel received an embed message.

If the first manual run succeeds, the scheduled firings should work identically.
