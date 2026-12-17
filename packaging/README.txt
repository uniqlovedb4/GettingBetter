Mimic 1.0.0 - Discord server cloner
===================================

Copy a Discord server you can read into a server you own: channels, roles,
categories, permission overwrites and messages.

Mimic.exe is a single file. There is no installer, no console window and no
runtime to install. Double-click it and the window opens.


WHAT YOU NEED
-------------
- A Discord user token, or a bot token. Paste it into the app; it is kept in
  memory for the session and never written to disk.
- Read access to the source server.
- Manage Channels, Manage Roles and Manage Webhooks on the destination server.

The destination is normally a bot token, because webhooks and channel creation
need a bot. Open Advanced on the first screen to paste a separate one.


WHAT IT COPIES
--------------
- Server name and icon
- Roles, with colours, hoisting and permissions
- Categories and channels, in order, with topics, slowmode, NSFW flags
- Permission overwrites, remapped to the new role and channel ids
- Messages, replayed through a temporary webhook so the original author name
  and avatar survive, with @mentions remapped and attachments re-uploaded

It does not copy emojis, stickers, boosts, audit logs or voice states.


IF IT CRASHES
-------------
A file named mimic_error.log is written next to Mimic.exe. That file has the
traceback; the dialog only shows the summary.


LICENCE
-------
MIT. Built on mimic.py by ozy. Credits and source links are in the repository
README.
