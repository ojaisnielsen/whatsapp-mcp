# Docker on a Synology NAS (HTTP transport)

One container runs the WhatsApp bridge and the MCP server. Other containers on the
private Docker network `mcp` reach it at `http://whatsapp-mcp:3000/mcp`. No port is
published on the NAS, and the bridge API stays on loopback inside the container.

```
claude-rc ──HTTP + Bearer──▶ whatsapp-mcp:3000/mcp ──loopback──▶ bridge ──▶ WhatsApp
```

`/volume1/docker/whatsapp-mcp` holds everything: checkout, `.env` and `data/`
(mounted as `/data`). `data/store/` contains the linked-device credentials and your
messages, unencrypted. Treat it like a password, including in backups.

## Deploy

1. Clone the fork into `/volume1/docker/whatsapp-mcp`, then there:
   ```bash
   cp .env.docker.example .env && chmod 600 .env
   openssl rand -hex 32     # value for MCP_HTTP_TOKEN in .env
   mkdir data               # as your NAS user, not with sudo
   mkdir -m 700 /volume1/docker/mcp-outbox   # same; once, shared with the client container
   ```
   Set `PUID`/`PGID` in `.env` (`id -u` / `id -g`). Decide on `WHATSAPP_FULL_HISTORY`
   now: it only takes effect while linking.
2. The external network `mcp` must exist (`sudo docker network create mcp`, once).
3. Container Manager → Project → Create, path `/volume1/docker/whatsapp-mcp`, use the
   existing `compose.yaml`. Or: `sudo docker compose up -d --build`.
   The first build compiles Go and SQLite and takes a while.
4. Link WhatsApp. In Container Manager, open a `bash` terminal in the container and run
   `pair`, or over SSH:
   ```bash
   sudo docker exec -it whatsapp-mcp pair
   ```
   On the phone: Settings → Linked devices → Link a device. The code refreshes
   itself; scan the newest one. If it looks broken, widen the terminal.
5. In the Claude Code container:
   ```bash
   claude mcp add --scope user --transport http whatsapp http://whatsapp-mcp:3000/mcp --header "Authorization: Bearer <MCP_HTTP_TOKEN>"
   ```

## Claude Code permissions

Messages are written by other people, so treat them as untrusted input. Allow the read
tools and leave everything that acts on your account to ask first:

```json
{
  "permissions": {
    "allow": [
      "mcp__whatsapp__connection_status",
      "mcp__whatsapp__search_contacts",
      "mcp__whatsapp__get_contact",
      "mcp__whatsapp__list_messages",
      "mcp__whatsapp__list_chats",
      "mcp__whatsapp__get_chat",
      "mcp__whatsapp__get_direct_chat_by_contact",
      "mcp__whatsapp__get_contact_chats",
      "mcp__whatsapp__get_last_interaction",
      "mcp__whatsapp__get_message_context",
      "mcp__whatsapp__view_media"
    ],
    "ask": [
      "mcp__whatsapp__send_message",
      "mcp__whatsapp__send_reaction",
      "mcp__whatsapp__send_file",
      "mcp__whatsapp__send_audio_message",
      "mcp__whatsapp__mark_messages_read"
    ]
  }
}
```

## Good to know

- Read tools query the local copy, so they return old messages without an error while
  WhatsApp is disconnected. Scheduled skills should call `connection_status` first.
- File paths are resolved inside this container. `send_file` and `send_audio_message`
  only accept files under `/outbox`, or `/data/outbox` for converted voice messages.
  `/outbox` is `/volume1/docker/mcp-outbox` on the NAS, read-only here. The Claude Code
  container mounts it read/write at the same path, so it can put a file there, send it
  and delete it. `download_media`
  returns a path Claude can't open; use `view_media`.
- `transcribe_audio` needs a transcription service, which isn't included. See the
  README for `WHATSAPP_TRANSCRIPTION_*`.
- The container log omits message text. `WHATSAPP_BRIDGE_VERBOSE=true` logs it all.
- Memory is capped at `MEM_LIMIT` (256 MB) without swap. If the container restarts or a
  tool call dies, check `sudo dmesg | grep -i "killed process"`, raise it in `.env` and
  run `sudo docker compose up -d`.
- The health check fails if the bridge stops, not if WhatsApp is unlinked.
- `Cannot write to /data` although the owner looks right: the share's ACL grants access
  through the administrators group, which the container lacks. Give your user explicit
  Read & Write on `data/` (File Station → Properties → Permission).
- Status `outdated`: WhatsApp stopped accepting this client version. Merge upstream and
  rebuild. Linking again doesn't help.
- After changing `MCP_HTTP_PORT` or the container name, set `MCP_HTTP_ALLOWED_HOSTS`
  (default `whatsapp-mcp,localhost,127.0.0.1`) if clients get a 421.
