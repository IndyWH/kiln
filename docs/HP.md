# The HP by cable

The HP runs GermOS. A serial cable joins it to mlrig. The disk guard keeps Claude away from every device but the Crucial, this cable too, and that stays so. Instead a small helper holds the cable and passes on three fixed orders. The owner installs it, once:

    sudo ~/Projects/kiln/scripts/hp/install.sh

(`remove` after it takes it all away again.)

| Command | What it does |
|---|---|
| `hp up`, `hp down` | start and stop the helper |
| `hp count` | a sign of life: GermOS's counts |
| `hp undo` | takes back the last change of a part: a part in charge goes back to running beside the old one. It closes the app that is running |
| `hp restart` | restarts GermOS and waits until it is ready |
| `hp watch`, `hp log` | what the HP says, now and before |

## How it is held

- `hp-lined` runs as its own user, `kiln-hp`, in a sealed unit: this one device, no network, no home folder. Anything that is not one of the three orders, to the letter, is refused and not sent. So it cannot type into another system on the HP, such as Ubuntu with a login on its serial line.
- Only the owner's account can reach it. Project windows and the GermOS builder cannot, nor read its log.
- **This is a rule for Claude, not a lock.** Claude has sudo, so it could change the helper and install it again. It does not: the owner installs it. The sentry reports any change.
- It is not started with mlrig. While it runs, the day's programs (hp-day.py, hp-helper.py) cannot open the cable: `hp down` first.
- Its log, /var/log/kiln-hp/line.log, holds what is typed on the HP. Only root reads it; it is for this machine only, never for GitHub.
- A new order, such as taking a new part, is a change of the helper: tests, the reviewer, and the owner installs it again.
- It cannot switch the HP on. That needs the smart plug.
