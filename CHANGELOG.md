# Changes

## 1.1.1, 17 December 2026

- Editing a rule clears the old automatic matcher, so an approved rewording cannot keep enforcing the old wording.
- Client scopes with similar names or non-Latin names keep separate rule files.
- Preview builds use a separate folder and cannot be installed or overwrite the live folder.
- Installation respects alternate Codex and Claude Code homes. Maintenance commands keep the chosen profile and installation path.
- Claude export instructions load the folder's rules when opened from another project.
- The privacy check resolves relative paths before testing access to an existing file.
- Account checks stop waiting after their deadline, including incomplete responses. The budget check selects the actual weekly window.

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
