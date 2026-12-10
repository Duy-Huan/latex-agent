# Plan (version 2): work on the laptop, run on the home PC

Status: **phases 1–4 are done**, released in **1.10.0**. Not done: forwarding the `localhost` callback port for agent CLIs (section 7). Not yet accepted on two real machines.

## 1. Goals

- The home PC and the laptop **install LeafGit in exactly the same way**, in the `ai-agents` toolbox. The PC only additionally turns on server mode.
- Scan the machine's Tailscale and ZeroTier networks to **pick a server**, without typing addresses.
- When choosing a project, the interface shows clearly which projects are on **this machine** and which are on a **server** (as Orca does).
- A server's projects: source code, TeX Live, Git, plugins and agents (claude, agy, codex) all run on the PC. The laptop only carries the interface.
- Shutting the laptop down or losing the network: the job on the PC keeps running.

## 2. How the two machines connect

```
LAPTOP (toolbox ai-agents)                    HOME PC (toolbox ai-agents)
browser                                       sshd runs on the host
 ├─ 127.0.0.1:8765  projects on the laptop    LeafGit server 127.0.0.1:8765
 └─ 127.0.0.1:8801  projects on the PC ──┐     ├─ projects, TeX Live, Git, plugins
        relay port                       └─ SSH -L ─>└─ tmux: claude / agy / codex / shell
                                  (Tailscale or ZeroTier)
```

- SSH goes to the PC's **host**; LeafGit commands on the PC are called with `toolbox run -c ai-agents lgit …` (the toolbox name is configurable). The toolbox shares the network with the host, so the tunnel reaches the server directly.
- Neither machine opens a port to the network: LeafGit still listens on `127.0.0.1` only.
- **One relay port per server** on the laptop (8801, 8802…). This port:
  - answers exactly one API group itself, the list of machines and projects (`/api/hosts/…`),
  - **forwards everything else untouched** to the PC, including the web pages, API, WebSockets and terminals.
- When the tunnel is lost, this port **reports an error and never does the work on the laptop instead**. So nothing runs on the wrong machine.
- The interface in use is the PC's, so it always matches the PC's API version. If the two machines differ in version, it warns and suggests `lgit update`.

## 3. Scanning and picking a server

`lgit connect scan` (and the **Scan network** button in Settings → Remote):

| Network | How it is scanned | Result |
|---|---|---|
| Tailscale | `tailscale status --json` on the host, no root needed | Machine name, operating system, address, online/offline |
| ZeroTier | `zerotier-cli` demands root, so it is not used. Take the address range of the `zt*` interface and try port 22 on each address | The addresses with SSH; the machine name is obtained after signing in |

- For every machine with SSH, try `lgit --version` with the SSH key (no password prompt):

```
#  NETWORK    MACHINE    ADDRESS        SSH        LEAFGIT
1  tailscale  home-pc    100.x.y.z      ready      1.10.0 (server running)
2  zerotier   (unknown)  10.147.x.y     needs key  ?
```

- The ZeroTier scan runs only when you press the button, only inside your ZeroTier network, and only for ranges of /22 or smaller (for a larger range, enter the address by hand). Think twice on a network shared with other people.
- After you pick a machine, LeafGit saves the name, address, SSH user and toolbox name. No password is saved. If there is no key yet, it prints the `ssh-copy-id` command.

```bash
lgit connect scan                # scan both networks
lgit connect add home            # pick from the list just scanned
lgit connect home                # start the server on the PC if needed, open the tunnel, open the browser
lgit connect list | stop home | remove home
lgit serve on|off|status         # on the PC
```

## 4. Project picker

The project name button in the header opens the picker, on both ports:

```
┌ Open project ─────────────────────────────────── [Search…] ┐
│ THIS MACHINE  (laptop)                                     │
│   ● paper-icml        main     clean                       │
│     thesis            draft    3 changes                   │
│ SERVER  home-pc · tailscale · ● online       [Disconnect]  │
│     journal-q1        main     clean                       │
│     survey-hsi        main     agent running               │
│ SERVER  lab-box · zerotier · ○ offline       [Connect]     │
│     (last known list, dimmed)                              │
│ [+ Add server…]  [Scan network]                            │
└────────────────────────────────────────────────────────────┘
```

- Picking a server's project switches the browser to that server's port; picking a project on this machine goes back to 8765.
- While on a server: the header **changes colour** and reads `SERVER: home-pc`.
- New projects are added on a server by browsing folders in the interface (a zenity dialog would appear on the PC's screen, so it is not used).

## 5. Jobs survive shutting down the laptop

- Each terminal/agent runs in a **tmux** session on the PC (`tmux` is added to the RPM dependencies). The web terminal only attaches to that session.
- Works: closing the laptop, losing the network, `lgit update`, restarting the server — the job keeps running; reattaching shows the history; you can also attach by SSHing into the PC.
- Does not work: the PC rebooting or sleeping.
- The bug where a terminal froze while nobody was connected was fixed separately in 1.10.0, without waiting for this plan.

## 6. Prerequisites on the PC

| Prerequisite | Current PC |
|---|---|
| `sshd` on the host | running |
| Tailscale, ZeroTier | running |
| `loginctl enable-linger` | enabled |
| Does not suspend by itself | not checked |
| SSH sign-in with a key | not checked |

`lgit serve status` checks these and prints the commands to run; LeafGit does not change SSH, the firewall or root permissions itself.

## 7. Signing in remotely

| Service | How |
|---|---|
| Overleaf, NotebookLM | Firefox opens **on the laptop**, cookies travel over SSH to the PC, are checked and stored on the PC, and are not kept on the laptop |
| GitHub | Device code, works as is |
| claude, agy, codex | Sign in from a terminal on the PC; for tools that need a `localhost` callback, forward an extra temporary port |

## 8. Safety

- Only someone who can SSH into the PC can use it; the interface has a terminal, so that right equals a shell.
- `lgit serve on` generates a token (a file readable by the owner only), `connect` fetches it over SSH, and the relay attaches it to requests itself. Other programs on the PC cannot call the server without the token.
- The relay keeps today's Host/Origin checks, so a foreign web page cannot call it.

## 9. Limitations

- The "active project" on a server is shared: with the interface open on both the PC and the laptop, switching projects affects both. The first version only warns.
- The same paper on both machines: turn on Overleaf auto-sync on one machine only.

## 10. Phases and acceptance

| Phase | Content | Accepted when |
|---|---|---|
| 1 | tmux for terminals and agents | After a server restart the job still runs, and reattaching shows the history |
| 2 | `lgit serve`, `lgit connect` (scan, add, connect), token | From the laptop, compile and run `claude` on the PC |
| 3 | Relay port, project picker, Settings → Remote | See and switch between laptop / PC projects |
| 4 | Sign-in from the laptop, folder browsing, automatic reconnect | Finish a whole paper from the laptop without touching the PC |

Real acceptance: with the laptop on another network, give an agent a long job, close the lid, open it again and find the job finished. This needs a laptop with LeafGit installed, on the same tailnet or ZeroTier network.

## 11. Decided

- One shared project picker, through the relay.
- ZeroTier: scan port 22, plus manual address entry.
- tmux.
- Transfer Firefox cookies from the laptop to the PC in server mode.
- Do not start the server automatically after a reboot.
- Release everything together in 1.10.0.

## 12. Interfaces between the parts (for parallel work)

`leafgit/remote.py` (does not depend on the web):

```python
@dataclass
class Remote:
    name: str; address: str; user: str; network: str  # tailscale | zerotier | manual
    toolbox: str = "ai-agents"; port: int = 8801      # relay port on the laptop

class RemoteError(RuntimeError): ...

list_remotes(config_dir) -> list[Remote]
add_remote(config_dir, name, address, user, network="manual", toolbox="ai-agents") -> Remote
remove_remote(config_dir, name) -> None
scan() -> list[dict]      # network, name, address, os, online, ssh ("ready"|"needs key"|"closed"), leafgit, running
connect(config_dir, name) -> dict      # {"url": "http://127.0.0.1:8801"}
disconnect(config_dir, name) -> None
status(config_dir, name) -> dict       # connected, url, version, error
remote_projects(config_dir, name) -> list[dict]  # name, path, branch, changes, active, cached
```

The relay is a separate process, started by `remote.connect`:

```
python -P -m leafgit.relay --name N --listen 8801 --upstream <port at the near end of the tunnel> \
    --token-file <file 0600> --config-dir <dir>
```

API for the interface (answered on the laptop, both on port 8765 and on the relay port):

| Path | Job |
|---|---|
| `GET /api/hosts` | `{"here": "local" or the server name, "local": {url, projects}, "remotes": [Remote + status + projects]}` |
| `POST /api/hosts/scan` | `{"found": [...]}` |
| `POST /api/hosts` `{name,address,user,network,toolbox}` | add |
| `POST /api/hosts/{name}/connect` / `disconnect` | connect / disconnect |
| `DELETE /api/hosts/{name}` | delete |
| `POST`/`GET /api/hosts/{name}/login/{overleaf\|notebooklm}` | sign in for a server, runs on the laptop |
