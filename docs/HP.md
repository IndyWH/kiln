# The HP by cable: Claude's hands and eyes

The HP runs GermOS. A serial cable joins it to mlrig. The disk guard keeps Claude away from every device but the Crucial, this cable too, and that stays so. Instead a small helper holds the cable. It lets Claude see the HP's screen as text, type, click and restart, by the rules below. The owner installs it, once for each new version:

    sudo ~/Projects/kiln/scripts/hp/install.sh

(`remove` after it takes it all away again.)

| Command | What it does |
|---|---|
| `hp up`, `hp down` | start and stop the helper |
| `hp count`, `hp facts` | a sign of life; what GermOS says about itself |
| `hp look` | the HP's screen, as text |
| `hp undo` | takes back the last change of a part. It closes the app that is running |
| `hp restart` | restarts GermOS and waits until it is ready |
| `hp last` | how the last order ended |
| `hp resume WORDS` | lets Claude go on after the owner's stop |
| `hp watch`, `hp log` | what the HP says, now and before |

Claude has the same as tools, from the server `hp-mcp`: look, facts, type, press, open_app, close_app, click, restart, give_seed, last, hands_resume. Look, type and give_seed need GermOS seed 5; click needs seed 6.

## The owner comes first

- **A key or a mouse move on the HP stops Claude**, when Claude is at work there or comes within five seconds of it. Claude then stays stopped, for everything but looking, until the owner has answered in the chat, also when the helper or mlrig is started again. Those words go into the log. (From GermOS seed 5 on. Seed 4 holds Claude back only for five seconds after a key.)
- Claude never types on a line the owner has begun, and never rubs it out.
- `! hands off`, typed on the HP, shuts Claude out: no typing and no looking. `! hands on` lets it in again. Only the owner can type these.
- The HP's screen says `claude` while Claude works.
- **What Claude looks at goes to Anthropic**, as everything Claude reads does.

## A new version of GermOS

Claude can give the HP a new version over the cable, but only one the owner has let in, by its file:

    sudo ~/Projects/kiln/scripts/hp/install.sh seed FILE

(`unseed` takes every version off the list again.) It is sent, checked, started once, and kept only when it is that version which answers, has shown its screen and can take a next version. Otherwise GermOS goes back to the old one by itself. A version that was kept and hangs at a later start needs the USB stick.

## How it is held

- `hp-lined` runs as its own user, `kiln-hp`, in a sealed unit: this one device, no network, no home folder. It makes every line for GermOS itself, with a check sum. Anything that is not one of its orders, to the letter, is refused and not sent. So it cannot type into another system on the HP, such as Ubuntu with a login on its serial line.
- `hp-mcp` only passes words on. The rules are in the helper, so they hold for every Claude window at once.
- Only the owner's account can reach it. Project windows and the GermOS builder cannot, nor read its log.
- **This is a rule for Claude, not a lock.** Claude has sudo, so it could change the helper and install it again. It does not: the owner installs it. The sentry reports any change.
- It is not started with mlrig. While it runs, the day's programs (hp-day.py, hp-helper.py) cannot open the cable: `hp down` first.
- Its log, /var/log/kiln-hp/line.log, holds what is typed on the HP. Only root reads it; it is for this machine only, never for GitHub. Nor is anything `look` shows.
- The line's language is GermOS's stage9/HANDS.md. A new order is a change of the helper: tests, the reviewer, and the owner installs it again.
- It cannot switch the HP on. That needs the smart plug.
