# Mimic

A Windows-first desktop app that copies a Discord server into another one: roles, permission
overwrites, channels, emojis, stickers, the name and icon, and optionally the message history.

Paste a token, pick the source server and the destination server, review the plan, run it.
No terminal, no console window, no token written to disk.

## What it copies

| Piece | Notes |
| --- | --- |
| Name and icon | JSON `PATCH /guilds/{id}`; an icon failure is a warning, not a failed run |
| Roles | Everyone and bot-managed roles are skipped, colours and permissions kept |
| Categories and channels | Text, voice, announcement, forum, stage; topics, slowmode, bitrate, user limit |
| Permission overwrites | Rewritten to the new role ids; member overwrites are dropped and counted |
| Emojis and stickers | Up to the target server's own limits, capped before upload |
| Messages | Optional. Replayed through a per-channel webhook so the original author name and avatar survive |

Mention ids (`<@&id>`, `<#id>`, `<@id>`) are rewritten to the new snowflakes. An id with no
mapping is left alone rather than stripped.

## Token handling

- The token lives in memory for the length of the session. It is never written to `config.json`,
  never logged, never sent anywhere except `discord.com`.
- `config.json` stores window geometry and the option switches only.
- The token field shows a mask (`ab12cd...9f3e`) once the identity is confirmed, and the raw
  string is cleared out of the widget.
- One user token can drive both sides. "Advanced" in the Token step takes a separate bot token
  for the destination; a destination token must be a bot token, because a user token cannot
  create channels in a server it does not own.

## Requirements

- Python 3.11 or newer
- A Discord user token, or a bot token with the permissions the run needs
- The destination server must already exist and the account must have Manage Server on it

## Run from source

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
python -m mimic_gui
```

The GUI is the default entry point. The command line is there for headless machines:

```bash
python -m mimic_gui --help
python -m mimic_gui --version
python -m mimic_gui --diag
```

`--diag` prints the environment, the resolved config path and the API reachability check, and
never touches a server.

## Build

Windows:

```powershell
.\build.ps1
```

Linux:

```bash
./build.sh
```

Both produce `dist/Mimic.zip` containing exactly `Mimic.exe` (or `Mimic`) and `README.txt`.
The frozen build has no console window: a crash at startup shows a dialog and writes
`mimic_error.log` next to the executable.

## Tests and checks

```bash
ruff check . && ruff format --check .
mypy --strict src/
pytest -x -q
```

Tests cover the pure parts only: token normalisation and masking, overwrite remapping, mention
rewriting, plan construction, and the cancel switch.

## Credits

Built and maintained by [UniQ](https://github.com/uniqlovedb4).

- [ozy](reference/mimic.py) - `mimic.py`, the engine specification this build ports
- [seregonwar](https://github.com/seregonwar/DiscordServerManager) - GUI reference
- [LoapCoderZ](https://github.com/LoapCoderZ/Server-Cloner-Discord) - direct-API cloner
- [mnaljm](https://github.com/mnaljm/discord-server-backup) - backup and restore
- [Ghalbeyou](https://github.com/Ghalbeyou/DiscoCloner) - baseline

`reference/` keeps the original sources read during the port. Nothing in it is imported,
copied, or shipped; `RESEARCH.md` lists what each one contributed and which defects of the
original engine this build fixes.

## License

MIT.
