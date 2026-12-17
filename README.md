# Apprentice

One command that turns your past Codex sessions into a team of agents that fits your work, and the manager that runs them.

You've been working with AI agents for a while, and you've told them the same things more than once. Apprentice reads those past sessions, works out what you really use AI for, and sets your Codex up around it.

```text
$ ./apprentice organize

Your team, from 16 past sessions (1.2 minutes):
  manager: the one you talk to
  bakery_analyst: Bakery Cost and Production Analyst (5 sessions, 10 messages)
  storefront: Marketing and Online Orders (6 sessions, 10 messages)
  operations: Bakery Operations Assistant (5 sessions, 8 messages)
  checker: holds their drafts to your own corrections
6 projects mapped
6 rules from your own corrections wait for your yes or no
```

That's a real run on an invented bakery owner. A developer or a researcher gets a different team, because their sessions are different.

- **A map of your work.** Every project you've worked on, what it is, and which folder it lives in.
- **A team that fits you.** Up to seven agents, each made for a kind of work you really do. If you never ask for marketing, you don't get a marketing agent.
- **A manager.** You talk to one agent. It hands each piece to the right one, puts the answers together and brings you one result.
- **A checker.** It holds the team's drafts to the things you've corrected before, and runs the checks again. Quick questions skip it, so they stay quick.

## What you need

- A Mac. Linux should work too (see [what's been tested](#whats-been-tested)).
- Python 3.9 or newer. There is nothing else to install.
- [Codex](https://developers.openai.com/codex), signed in.
- A few weeks of past sessions in Codex or Claude Code. With fewer than three there is nothing to learn from yet.

## Start

```bash
git clone https://github.com/ibrahimGamal01/apprentice.git
cd apprentice
./apprentice organize
```

No git? Download the zip from the [latest release](https://github.com/ibrahimGamal01/apprentice/releases/latest) and open Terminal in that folder. Put it somewhere it can stay, because you come back to it for the weekly refresh.

It checks your computer, asks your first name, then shows you exactly what it will read and send, with your own numbers, and waits for your yes. A minute or two later it lists your team. Nothing in your Codex has changed yet.

When you like what you see:

```bash
./apprentice install
```

Open a new Codex session and ask for something, the way you always do. That's all there is to learn.

If it shouldn't read a confidential project or client, name the folder before you start:

```bash
./apprentice organize --exclude client-folder-name
```

## Your corrections become rules, if you say so

Apprentice also writes down the rules it thinks it sees in your corrections. None of them count until you approve them:

```bash
./apprentice review
./apprentice review --approve r001 r004 --reject r002
./apprentice build
./apprentice install
```

To inspect rules that are still waiting for approval, run `./apprentice build --preview`. It writes a separate preview folder; previews cannot be installed. Editing a rule removes its old automatic matcher, so the guide or checker uses the new wording instead.

## Once a week

Your work changes, and the team should change with it. This reads your new sessions, updates the team and tells you who joined and who left. It never touches a rule you've already decided on.

```bash
./apprentice evolve
```

## Taking it out

```bash
./apprentice uninstall
```

Your Codex goes back to how it was: your own instructions and your own agents are never changed or replaced. To remove what Apprentice learned as well, delete your private folder, `Apprentice/me` in your home folder.

## Is it better than plain Codex?

Where your own way of doing things matters, yes. On ordinary requests it's about the same.

We took 12 real requests from one person's December and gave each one, twice, to plain Codex, to a single agent with that person's folder of habits, and to the team. The team only knew that person's work up to the end of November. Another model judged every pair without knowing which was which, in both orders, and a win only counts when it chose the same answer both times.

| The team against | Won | Lost | Too close to call |
| --- | --- | --- | --- |
| Plain Codex, on requests where an agent had got it wrong before | 7 | 0 | 0 |
| Plain Codex, on ordinary requests | 8 | 8 | 0 |
| A single agent with the person's folder, on all of them | 13 | 6 | 3 |

It costs more. A typical answer took just under two minutes instead of half a minute, and used about four times the Codex allowance. And it's a small test: one person, twelve requests, and a judge from the same model family. If you run `prove` on your own work, we'd like to hear what you get.

## Your privacy

Before anything is sent, you see what it is and say yes. Keys, passwords, emails and phone numbers are masked before anything is saved. The model that sorts your sessions is locked out of every file on your computer, and `./apprentice doctor` proves that lock before the first run. There is no account, no tracking and no server of ours. The full list of what it reads, keeps and sends is in [PRIVACY.md](PRIVACY.md).

## Good to know

- Agents prepare, you decide. The team is told never to send, publish, deploy, pay or delete without you. That is an instruction, not a lock, so keep Codex's own permission settings the way you want them.
- Apprentice stops before your weekly Codex use passes 80 percent. To change that, set `APPRENTICE_MAX_WEEKLY_PCT`.
- Now and then OpenAI's own filter stops a harmless request. Ask again.
- One private folder per person. If you set this up for several people, each of them runs it on their own computer and account.

## What's been tested

| | |
| --- | --- |
| Codex on a Mac | The whole way, from the first yes to the uninstall |
| Codex on Linux (Ubuntu 26.04) | The automatic tests and the privacy lock, on every change. Nobody has run the whole setup yet. On Ubuntu 24.04 the system blocks Codex's sandbox, so Apprentice stops and says so |
| Claude Code (`./apprentice install --runtime claude`) | It installs, loads the agents and uninstalls cleanly. A full request hasn't been tested |
| Windows | Not supported |

Every command is in `./apprentice --help`. To work on it, start with [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Copyright 2026 Ibrahim Gamal. An open-source licence hasn't been chosen yet, so until then all rights are reserved. If you want to use it in your company, open an issue and ask.
