---
name: automation-release
description: Rules for an automation session that changes code in the main baqylau folder. Use them at the start and at the end of each automation skill (for example claude-code-update), so that the session commits and deploys only its own change and keeps the uncommitted work of the user safe.
---

# automation-release — commit and deploy the change of an automation

An automation session works in the main baqylau folder, on `main`. The user has
uncommitted work (WIP) in the same folder. The session works with no person to
answer it. These rules keep the WIP safe.

## 1. At the start of the session

1. Make sure that the branch is `main`:

   ```sh
   git branch --show-current
   ```

   If it is not `main`, change nothing. End the run (section 5) with the result
   "stopped: the branch is <branch>, not main".
2. Save the list of the files that had changes before you started. Each file in
   this list has WIP of the user:

   ```sh
   git status --porcelain > /tmp/automation-<name>-wip.txt
   ```

## 2. Rules for the whole session

- Do not use `git stash`, `reset`, `checkout`, `restore`, `switch`, `rebase` or `clean`.
- Do not use `git add -A`, `git add .` or `git commit -a`.
- Do not push.
- Change only what your task needs. Do not edit, format or repair a file only
  because it has WIP.
- Do not ask the user a question and wait. If you cannot continue, end the run
  (section 5) with the reason.

## 3. Stage only your change

- A new file, or a file that is not in the WIP list: `git add <path>`.
- A file in the WIP list: stage the file at `HEAD` plus only your edit. The WIP
  stays in the working tree:

  ```sh
  git show HEAD:<path> > /tmp/automation-staged
  # Make the same edit in /tmp/automation-staged that you made in <path>.
  git update-index --cacheinfo 100644,"$(git hash-object -w /tmp/automation-staged)",<path>
  ```

  Then `git diff --cached <path>` must show only your edit, and `git diff <path>`
  must show only the WIP.
- Before the commit, `git diff --cached --stat` must show only your files.

## 4. Gate, commit and deploy

1. Run the gate:

   ```sh
   make lint
   make test-python
   ```

2. Run each failed test again one time, alone
   (`.venv/bin/python -m pytest -q <test id>`). Some tests fail only under the
   full parallel load. If the test passes alone, it is not a failure: write its
   name in the result and continue.
3. Read each failure that stays:
   - A failure in a file that you changed: repair it. If you cannot, do not
     commit. End the run with the reason.
   - A failure in a file that you did not change comes from the WIP. Write down
     the file. It does not stop the commit, but it stops the deploy.
4. Make one commit. Write the title like the titles in `git log --oneline -10`,
   in Simplified Technical English.
5. Deploy only when the gate had no failure. The dashboard runs the working tree,
   which includes the WIP, so a WIP failure stops the deploy.

   ```sh
   make build-frontend
   launchctl kickstart -k gui/$(id -u)/top.zhambyl.baqylau-dashboard
   bin/baqylau-dashboard status --port 8377
   ```

   The restart does not stop this session: its window belongs to kitty.

## 5. End the run

Run the `finish` command from your prompt one time, also when you stop early.
Without it, the automation starts no new session, and the user gets a warning.
Write the result in one line. Tell:

- the commit hash and its title, or "no commit";
- "deployed", or "not deployed" and the reason;
- the files of each gate failure that came from the WIP;
- what the user must do, if anything.
