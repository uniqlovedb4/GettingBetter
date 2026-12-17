# RESEARCH

What was read, what was taken, and what was wrong with the thing being ported.

The starting point is `reference/mimic.py` — a 2,615-line single-file console tool. It is the
engine spec: every REST call, every ordering rule, every quirk worth keeping. The four cloned
repos in `reference/` were read for structure and for the ideas listed below. No code was copied
from any of them; everything under `src/` was written for this build.

Reading coverage: `reference/mimic.py` in full; `reference/loapcoderz/main.py` in full;
`reference/ghalbeyou/main.py` in full; `reference/seregonwar/src/` (serverclone engine, interface
components, animations, colours, settings); `reference/mnaljm/src/` (backup chain, manager,
exporter, recreator, client).

---

## 1. Features taken from `mimic.py`

| Feature | Where it lives now | Note |
|---|---|---|
| Token normalisation (trim, strip quotes, strip `Bot ` prefix) | `core/auth.py:normalize_token` | signature fixed, returns `str` not a tuple |
| Token masking for display | `core/auth.py:mask_token` | `ab12cd...9f3e` |
| Windows DPAPI + LevelDB token discovery | `core/auth.py:find_local_token` | Windows only; other platforms return `None` and say so |
| `Authorization` / `Bot ` header switching | `core/auth.py:auth_header` | decided by `/users/@me` `bot` flag |
| Session client with 429 + 5xx retry | `core/client.py:DiscordClient` | retry sleeps are cancellable |
| Discord error body → readable sentence | `core/client.py:format_discord_error` | returns a `str`, never prints |
| Guild id / invite parsing (`parse_guild_or_invite`) | `core/client.py:GuildResolver` | URL, id, `discord.gg/x` |
| CDN icon/emoji/sticker URL build | `core/client.py:cdn_*` | size + extension rules preserved |
| Channel message paging with `before=` | `core/backup.py:collect_messages` | hard 100-message cap removed |
| Source snapshot read (guild, roles, channels, emojis, stickers) | `core/backup.py:read_source_guild` | one `GuildSnapshot` |
| Destructive wipe of roles and channels | `core/wipe.py:wipe_guild` | `@everyone` and managed roles survive |
| Guild rename with fallback when the primary PATCH fails | `core/rebuild.py:rename_guild` | same fallback chain |
| Role create → position PATCH, highest first | `core/rebuild.py:create_roles` | positions set in descending order |
| Emoji / sticker upload | `core/rebuild.py:create_emojis`, `create_stickers` | limit guard, skip on `MAX_EMOJIS` |
| Categories before channels, `parent_id` remap | `core/rebuild.py:create_channels` | two passes |
| Permission overwrite remap across the id change | `core/plan.py:remap_overwrites` | pure, unit tested |
| Webhook message replay with author name + avatar | `core/rebuild.py:replay_messages` | one webhook per channel, deleted after |
| Mention remap inside replayed content | `core/plan.py:remap_mentions` | `<@&id>`, `<@id>`, `<#id>` |
| Attachment re-upload | `core/rebuild.py:replay_messages` | 5 per message, 25 MB each, total byte cap |
| `--diag` self-check | `cli.py:run_diag` | CLI only, not reachable from the GUI |

---

## 2. One idea taken from each repo

- **seregonwar** — options as a first-class dict per run (`clone_roles`, `clone_categories`,
  `clone_text_channels`, `clone_voice_channels`, `clone_messages`, `messages_limit`,
  `clone_name_icon`), and a live stats dict the UI reads while the job runs. Both are the
  backbone of `CloneOptions` and `Counters`.
- **LoapCoderZ** — talk to the REST API directly with `requests` and a single token, no
  `discord.py` gateway. That is the whole transport decision here; no websocket, no bot login.
- **mnaljm** — back up first, then recreate; and offer a *preview* of what would be created and
  deleted before touching anything. `core/plan.py` is that preview, made exact.
- **Ghalbeyou** — the baseline shape: read a guild, then rebuild it. Kept as the mental model,
  nothing else taken (it depends on `discord.py` and a bot login, which this build avoids).

---

## 3. Defects in `mimic.py` that this build fixes

### The eleven enumerated

1. **`normalize_token` returns a two-tuple.** `return raw, tok` at line ~1181 means every caller
   has to remember which element is which, and one of them forgets. Fixed:
   `normalize_token(text) -> str`, raising `AuthError` on anything malformed.
2. **`format_discord_error` prints.** The formatter writes to stdout and returns `None`, so it can
   only be used from the console layer. Fixed: pure `str` return, printing is the caller's job.
3. **`type == 1` member overwrites are not filtered.** Discord only accepts `type` 0 (role) on
   channel creation for a cloner; member overwrites are dropped server-side or 400 the request,
   and the int/`True` comparison is loose enough that `True == 1` matches too. Fixed:
   `remap_overwrites` drops `target_type == "member"` and counts them, one log line, no error.
4. **`input()` for confirmation.** A `console` prompt cannot exist in a windowed build. Fixed: a
   modal `ConfirmDialog` that returns a bool, and `--yes` for the CLI path.
5. **`time.sleep` inside copy loops.** Blocks the thread, so cancel is unobservable for the whole
   sleep. Fixed: `DiscordClient.sleep(seconds)` slices into 50 ms chunks and raises `Cancelled`
   as soon as the event is set.
6. **`run_diag` sits in the library module.** Importing the engine pulls in a self-test that
   writes to stdout. Fixed: moved to `cli.py`, reachable only as `python -m mimic_gui --diag`.
7. **Dead console animation.** `play`, `_detect_truecolor`, `_KeyWatch`, `_Scene`, `_fields` and
   ~950 lines of timing tables do nothing but run on import. Fixed: deleted, not ported.
8. **Non-Windows token finder.** The DPAPI path raises or silently returns garbage elsewhere.
   Fixed: `find_local_token` checks `sys.platform`, returns `None`, and the UI logs
   `local token store not available on this platform`.
9. **No backup size bound.** Every attachment is re-uploaded with no ceiling, so a 2 GB source
   guild fills the disk and the rate limit. Fixed: `CloneOptions.max_attachment_bytes`
   (default 256 MiB) and `skip_attachments`, both surfaced in the Options step.
10. **Bool/int comparison on overwrite type.** `if ow.get("type") == 1` also matches `True`, so
    role overwrites can be dropped by accident. Fixed: explicit `str` discriminants
    (`"role"` / `"member"`) in `models.Overwrite`.
11. **The 100-message cap is hard-coded.** `fetch_channel_messages` stops at 100 with no way to
    ask for more or fewer. Fixed: `messages_limit` per channel and `messages_total_limit` per
    run, both options, `0` meaning unlimited with a warning in the plan.

### Also found, also fixed

12. **No dry run.** The tool starts deleting the moment it is invoked. Fixed: `plan.build_plan`
    produces an exact ordered step list with counts, and the GUI shows it before Start.
13. **Retry sleeps ignore cancel.** The 429 backoff calls `time.sleep` directly and can hold the
    worker for 60 s after the user pressed Cancel. Fixed: same cancellable sleep as (5).
14. **Webhooks are not always cleaned up.** An exception mid-replay leaves a live webhook in the
    destination guild. Fixed: `try/finally` per channel, webhook deleted even on cancel.
15. **No emoji/sticker limit handling.** The create call 400s once the limit is hit and the loop
    keeps going. Fixed: check `guild.emoji_limit` / `sticker_limit` against what already exists
    and stop with one log line.
16. **Attachment count per message is unbounded.** Discord accepts 10 per message; the tool
    sends all of them and takes a 400. Fixed: first 5 per message, named in the log.
17. **Permission integers are passed as strings.** `str(role["permissions"])` round-trips through
    the API as a decimal string that sometimes lands as 0. Fixed: `int(...)` parsed once in
    `models.Role.from_api`, kept as `int` end to end.
18. **`--version` does not exist.** Fixed: `Mimic 1.0.0`, exit 0, works in the frozen binary.
19. **The banner uses box-drawing characters.** On a `cp1252` console that is a
    `UnicodeEncodeError` before anything runs. Fixed: ASCII only in CLI output.
20. **Progress is guessed, not measured.** The console bar advances on fixed sleeps. Fixed:
    progress is `completed_steps / total_steps` from the plan, and a step is only counted when
    its API call returned.

---

Not ported on purpose: the console UI layer (985–1166), the gateway client (`DiscordGateway`),
and the interactive menus. The GUI replaces all three.
