# Changes

## 1.1.0, 17 December 2026

First public version.

- Automatic tests on macOS and Linux, including the privacy lock with the real Codex.
- A sample client (`tests/sample_client.py`), so anyone can try it without their own work.
- The release zip holds exactly what is in this repository.

## 1.0.0, 15 December 2026

First packaged version.

- `organize`: one command that maps your projects and creates the agents that fit your work, with a manager and a checker.
- `install` and `uninstall` for Codex, leaving everything that was already there as it was.
- `doctor`: checks the computer before anything else.
- A notice with your own numbers, and nothing sent before your yes.
- The model that sorts your sessions can't open any file on your computer, and `doctor` proves it before the first run.
- `evolve` learns only from new corrections and never touches a rule you've already decided on.
- `--exclude` and `--sources` to leave work out.
