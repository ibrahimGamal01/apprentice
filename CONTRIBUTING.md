# Working on Apprentice

Python 3.9, standard library only. Run the tests with:

```bash
python3 -m unittest discover -s tests
```

`tests/test_lock.py` uses the real Codex when it's installed (no sign-in needed) and is skipped when it isn't.

To try the whole thing without using anyone's real work, make an invented bakery owner with 16 past sessions. This needs Codex signed in and uses a little of your allowance:

```bash
python3 tests/sample_client.py /tmp/sample
CODEX_HOME=/tmp/sample/.codex codex login
HOME=/tmp/sample ./apprentice organize --name Lina
```

## How it fits together

| Step | File | What it does | Asks a model? |
| --- | --- | --- | --- |
| Check | `pipeline/doctor.py` | The computer check, the notice and the yes. Every step that sends something looks for that yes first, and it asks again when more would be read than was agreed | no |
| Read | `pipeline/observe.py`, `pipeline/scrub.py` | Keeps only what the person typed in Codex and Claude Code, with secrets masked | no |
| Sort | `pipeline/notice.py` | Finds corrections, standing rules and go-aheads, by kind of work | no |
| Design the team | `pipeline/team.py` | A model sorts the sessions and proposes agents. Code counts the evidence and drops any agent with fewer than three sessions | once |
| Learn rules | `pipeline/distil.py` | Turns corrections into proposed rules with their evidence. A second run reads only new corrections and never changes a rule that exists | once per 35 corrections, plus once |
| Review | `pipeline/review.py` | Records each yes and no | no |
| Build | `pipeline/build.py` | Puts each approved rule where it works best: a check that blocks, a duty for the checker, or a line in a guide | no |
| Install | `pipeline/install.py` | Adds the team to Codex or Claude Code and takes it out again without a trace | no |
| Prove | `pipeline/prove.py` | Tries setups on the person's later real work, judged blind in both orders | yes, many times |

`pipeline/llm.py` is the only door to a model. Everything goes through it, is logged, and stops at the weekly limit.

## Three things not to break

- **The privacy lock.** `llm._permit()` replaces Codex's usual sandbox, which can read the whole disk. Sorting calls see the prompt and an empty folder. Test runs can't open the profile, past sessions or any folder the person works in. Don't add `-s` next to it: that flag drops the lock.
- **The person's decisions.** Nothing counts without their yes, and no refresh may change a rule they've decided on.
- **Their own setup.** `install` refuses to overwrite an agent it didn't make, and `uninstall` gives back the exact instructions file that was there.

## Making a release

From a Git checkout, raise `VERSION` and `CHANGELOG.md`, commit, then run `python3 tools/make_release.py`. It packs exactly the files git tracks, refuses if it finds personal data, and runs the tests from the unpacked zip. The release builder needs the checkout's Git file list; it is not a command for an extracted download. Use `--profile` and `--names` to also check for one person's own words and for names that shouldn't be there.
