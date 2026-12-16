# What Apprentice reads, keeps and sends

**It reads** the messages you typed in past Codex and Claude Code sessions on this computer, and the end of the reply just before each one. It doesn't open your files, your code or anything you attached, and the model that sorts your sessions is locked out of them: `doctor` checks that lock on your computer before the first run. You can leave out either app (`--sources codex`) or any folder (`--exclude NAME`).

**It keeps** a copy of those messages in your private folder, `Apprentice/me` in your home folder, which only your own user account can open. Keys, passwords, tokens, emails, phone numbers and card numbers are masked before anything is saved. Names of people and companies are not masked, and a secret in an unusual form can slip through. If a project is confidential, exclude it.

**It sends** to OpenAI, through your own Codex account and under your own agreement with them:
- how each session started: up to three messages, 260 characters each;
- your corrections, each with the request and the end of the reply it was about.

If you also use Claude Code, that means parts of those sessions go to OpenAI too. The first run tells you so and asks.

**It doesn't send** anything to whoever gave you Apprentice. There is no account, no tracking and no server of ours.

**It changes** nothing in your Codex until you run `install`. Then it adds your agents, one skill, and a marked block in your `AGENTS.md`. `uninstall` takes all of it out.

**Your team's instructions contain what it learned about your work**, including project names and folders. Treat that folder like any other private work file, and don't pass it on to someone else.

If your company or your clients have rules about sending work to AI services, check them before you run this. Your yes on screen covers your own work, not other people's permission.
