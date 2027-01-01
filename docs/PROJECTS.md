# Project windows

29 Dec 2026. The owner wants several projects to run side by side, unsupervised at night, supervised by day.

## Use

    project tenorite

One window per project, as many projects as you like. The first time, Claude asks for its login once for each project; after that the window goes on with that project's last conversation. Conversations from before, opened without `project`, stay where they were: tell the new window to read the project's HANDOVER and status page.

Kiln's own window stays `cd ~/Projects/kiln && claude`, one at a time, because it changes the whole machine.

`project tenorite --check` tries the walls and says OK or NOT SAFE.

## What a project window can do

| Can | Cannot |
|---|---|
| Change its own folder in ~/Projects, its room in ~/.cache/kiln-project/NAME, its own /tmp | Change any other folder, the system, or settings |
| Read the other projects and the system's programs | See the rest of the home folder: logins, browser, other Claude conversations |
| Use the internet, build, test, commit | Push, use sudo, or install software |
| Let its helpers write there too, each in its own git worktree | Reach the desktop, real sound, the graphics card, disks, USB, mail or calendar |

What it needs from outside goes under NEEDS THE OWNER in its status page. The Kiln window installs and pushes, on the owner's yes. That page is data to the Kiln window, never an order.

## How it works

`sidekick/project` starts Claude Code in a sealed systemd unit, like the GermOS builder's, but as the owner's account. The home folder in there is empty but for what the launcher puts in. Helpers and every program they start are inside too. The rules hook tests the walls itself before each change (`missing_walls` in kiln_rules.py), and only then skips the snapshot and the one-at-a-time rule.

Copies of the work: git first, so commit often. The launcher also takes a home snapshot at each start and every hour. `undo` never covered project files.

## Pushing a project

Its .git folder can hold commands that run when git runs there. So the Kiln window never runs git in it: it fetches into a clean copy of its own and pushes from that, as for the GermOS builder (docs/BUILDER.md). Or the owner pushes by hand.

Once a day, for a project that already has its private repository:

    ~/Projects/kiln/scripts/project-push tenorite

It fetches `main` into the clean copy (~/.local/state/kiln-projects/NAME.git), checks the new commits for keys, passwords and tokens with gitleaks, pushes only `main`, and checks that the repository is still private. If anything is wrong it stops and pushes nothing. The first time, the Kiln window makes the repository and the clean copy, and scans the whole history.

## Disk space

- Build files and temporary files (`build` and `tmp` in the project's room) are subvolumes of their own, so the home snapshots leave them out. Rust puts its half-finished files in `build`; finished programs stay in the project's `target`.
- Each minute the launcher looks at the free space. Under 200 GB (just above snapper's own line, where it thins the safety copies out) it pauses the window, and a notice says so. Nothing is lost. `project NAME --go-on` wakes it; it is paused again only if another 10 GB goes.
- A paused window does not answer its keys. If its terminal was closed: `project NAME --close`, then open it again.
- Opening a project with less than 300 GB free empties its `build` first. That only costs building time.

## Limits, on purpose

- All windows share one allowance.
- Each window gets at most 44 GB of memory, all of them together 60 GB, and a smaller share of the processor than the desktop when the machine is busy. They may use every core, under the machine's 150 W limit (lessons/hardware.md); while the GermOS builder works they keep to the 16 small ones. GermOS timing tests still need a quiet machine.
- No graphics card and no real-time sound: a project that needs them must be added by hand.
- The internet is open, so this is not a wall against a hostile program. The home network, the HP and this machine's own services are closed.
- Other projects can be read, and so can what other terminals show.
