# Ma trận kiểm thử

File này do `tests/qa/run_matrix.py --doc qa/TEST_MATRIX.md` sinh ra; đừng sửa tay.
CI chạy cùng lệnh đó và fail khi có case lỗi, hoặc khi một lệnh, route, MCP tool hay
handler của trang chưa có case nào.

| Bề mặt | Danh mục lấy từ mã | Case | Đạt | Lỗi | Chưa có case |
| --- | --- | --- | --- | --- | --- |
| CLI (`lgit`) | 102 lệnh | 224 | 224 | 0 | 0 |
| HTTP, WebSocket và MCP | 180 route, 64 MCP tool | 473 | 473 | 0 | 0 |
| Web IDE (Playwright) | 308 handler `on*` và các listener gắn bằng JS | 361 | 361 | 0 | 0 |

## Không nằm trong ma trận (không được tính là đạt)

- Tài khoản thật: GitHub, Overleaf, NotebookLM, Google Scholar (ở đây là đồ giả, không mạng).
- Đăng nhập qua Firefox của host (`flatpak-spawn`) và hộp thoại `zenity`.
- Lệnh cần `sudo`: `lgit update`, cập nhật plugin thật (CI chỉ cài/gỡ RPM ở job `install`).
- Nối hai máy thật qua SSH, Tailscale, ZeroTier.
- Agent thật (`claude`, `codex`, `agy`): xem `tests/evals/`; `codex` và `agy` chưa có eval.
- Tổ hợp nhiều thao tác đồng thời, tải lớn, trình duyệt khác Chromium, màn hình hẹp.

"Phủ 100%" nghĩa là mọi mục trong danh mục đều đã chạy ít nhất một case, không phải mọi
đầu vào có thể có. Cột Nhánh: `ok` là đường thành công, `refused` là đường bị từ chối.

## CLI (`lgit`)

| Mục | Case | Nhánh | Kết quả |
| --- | --- | --- | --- |
| auth github | `lgit auth github (gh already signed in)` | ok | đạt |
| auth github | `lgit auth github --logout` | ok | đạt |
| auth notebooklm | `lgit auth notebooklm (no browser)` | refused | đạt |
| auth overleaf | `lgit auth overleaf --cookie overleaf_session2=good` | ok | đạt |
| auth overleaf | `lgit auth overleaf --cookie overleaf_session2=bad` | refused | đạt |
| auth overleaf | `lgit auth overleaf --cookie overleaf_session2=good` | ok | đạt |
| auth status | `lgit auth status` | ok | đạt |
| bib enrich | `lgit bib enrich (no network: reports, does not crash)` | ok | đạt |
| bib enrich | `lgit bib enrich --bib missing.bib` | refused | đạt |
| bib list | `lgit bib list` | ok | đạt |
| bib list | `lgit bib list --bib missing.bib` | refused | đạt |
| bib normalize | `lgit bib normalize --no-scholar` | ok | đạt |
| bib normalize | `lgit bib normalize --bib missing.bib --no-scholar` | refused | đạt |
| bib read | `lgit bib read (no network)` | refused | đạt |
| bib read | `lgit bib read ghost` | refused | đạt |
| bib search | `lgit bib search (no network)` | refused | đạt |
| bib search | `lgit bib search ` | refused | đạt |
| bib verify | `lgit bib verify` | ok | đạt |
| bib verify | `lgit bib verify --bib missing.bib` | refused | đạt |
| bootstrap | `lgit bootstrap $QA/papers/matrix --dir $QA/boot --name boot` | ok | đạt |
| bootstrap | `lgit bootstrap $QA/nowhere --dir $QA/boot2` | refused | đạt |
| clean | `lgit clean` | ok | đạt |
| compile | `lgit compile --clean` | ok | đạt |
| compile | `lgit compile` | ok | đạt |
| compile | `lgit compile --engine word` | refused | đạt |
| config | `lgit config` | ok | đạt |
| config | `lgit config --device box --role secondary` | ok | đạt |
| config | `lgit config --role king` | refused | đạt |
| config | `lgit config --role primary` | ok | đạt |
| connect add | `lgit connect add pc --address 192.0.2.1 --user me` | ok | đạt |
| connect add | `lgit connect add pc --address 192.0.2.2 --user me` | refused | đạt |
| connect add | `lgit connect add -oProxyCommand=x --address h --user u` | refused | đạt |
| connect add | `lgit connect add pc --address -oProxyCommand=x --user u` | refused | đạt |
| connect list | `lgit connect list` | ok | đạt |
| connect list | `lgit connect list` | ok | đạt |
| connect login | `lgit connect login ghost overleaf` | refused | đạt |
| connect login | `connect login: not connected` | refused | đạt |
| connect login | `lgit connect login pc dropbox` | refused | đạt |
| connect open | `lgit connect open ghost` | refused | đạt |
| connect open | `connect open: SSH refused` | refused | đạt |
| connect remove | `lgit connect remove ghost` | refused | đạt |
| connect remove | `lgit connect remove pc` | ok | đạt |
| connect scan | `lgit connect scan` | ok | đạt |
| connect stop | `lgit connect stop ghost` | refused | đạt |
| connect stop | `connect stop when not connected` | ok | đạt |
| daemon | `lgit daemon --once --no-github` | ok | đạt |
| daemon | `lgit daemon --interval -1 --once` | refused | đạt |
| down | `lgit down` | ok | đạt |
| down | `lgit down when stopped` | ok | đạt |
| down | `lgit down` | ok | đạt |
| export-zip | `lgit export-zip --output $QA/out.zip` | ok | đạt |
| export-zip | `lgit export-zip --output $QA/papers/matrix/main.tex/x.zip` | refused | đạt |
| git | `lgit git` | refused | đạt |
| git commit | `lgit git commit -m  ` | refused | đạt |
| git commit | `lgit git commit -m nothing yet` | ok | đạt |
| git commit | `lgit git commit gitcase.tex -m one file` | ok | đạt |
| git commit | `lgit git commit *.zzz -m no such file` | refused | đạt |
| git commit | `lgit git commit -m the rest --push` | ok | đạt |
| git commit | `lgit git commit -m kept here` | ok | đạt |
| git commit | `lgit git commit -m push fails --push` | refused | đạt |
| git push | `lgit git push` | refused | đạt |
| git push | `lgit git push` | ok | đạt |
| git push | `lgit git push -p ghost` | refused | đạt |
| info | `lgit info` | ok | đạt |
| issue approve | `lgit issue approve REV-001` | refused | đạt |
| issue approve | `issue approve: nothing submitted` | refused | đạt |
| issue approve | `lgit issue approve REV-001` | ok | đạt |
| issue export-rebuttal | `lgit issue export-rebuttal` | ok | đạt |
| issue export-rebuttal | `lgit issue export-rebuttal --with-latexdiff HEAD` | ok | đạt |
| issue export-rebuttal | `lgit issue export-rebuttal --with-latexdiff nope` | refused | đạt |
| issue list | `lgit issue list` | ok | đạt |
| issue list | `lgit issue list --status open` | ok | đạt |
| issue new | `lgit issue new --source R1-C1 --type minor-wording --target main.tex#L8-L8 --request Reword.` | ok | đạt |
| issue new | `lgit issue new --source x --type bogus --target main.tex#L1-L1` | refused | đạt |
| issue new | `lgit issue new --source R1-C1 --type minor-wording --target ../etc/passwd#L1-L1` | refused | đạt |
| issue reject | `lgit issue reject REV-001 --note again` | refused | đạt |
| issue reject | `lgit issue reject REV-001 --note again` | ok | đạt |
| issue show | `lgit issue show REV-001` | ok | đạt |
| issue show | `lgit issue show REV-999` | refused | đạt |
| latex lint | `lgit latex lint` | ok | đạt |
| latex lint | `lgit latex lint ghost.tex` | refused | đạt |
| latex outline | `lgit latex outline` | ok | đạt |
| latex outline | `lgit latex outline -p ghost` | refused | đạt |
| latex problems | `lgit latex problems` | ok | đạt |
| latex problems | `lgit latex problems -p ghost` | refused | đạt |
| latex wordcount | `lgit latex wordcount` | ok | đạt |
| latex wordcount | `lgit latex wordcount -p ghost` | refused | đạt |
| link | `lgit link overleaf aaaaaaaaaaaaaaaaaaaaaaaa` | refused | đạt |
| link | `lgit link overleaf cccccccccccccccccccccccc` | refused | đạt |
| link | `lgit link dropbox aaaaaaaaaaaaaaaaaaaaaaaa` | refused | đạt |
| link | `lgit link overleaf aaaaaaaaaaaaaaaaaaaaaaaa` | ok | đạt |
| login | `lgit login --cookie overleaf_session2=good` | ok | đạt |
| login | `lgit login --cookie overleaf_session2=bad` | refused | đạt |
| logs | `lgit logs` | ok | đạt |
| logs | `lgit logs --follow keeps running` | ok | đạt |
| materials import | `lgit materials import $QA/log.txt --kind experiment` | ok | đạt |
| materials import | `lgit materials import $QA/nothing` | refused | đạt |
| materials list | `lgit materials list` | ok | đạt |
| materials list | `lgit materials list --kind nonsense` | refused | đạt |
| materials remove | `lgit materials remove experiment log.txt` | ok | đạt |
| materials remove | `lgit materials remove experiment log.txt` | refused | đạt |
| mcp | `lgit mcp answers initialize over stdio` | ok | đạt |
| mcp | `lgit mcp survives a broken line` | refused | đạt |
| mcp-config | `lgit mcp-config` | ok | đạt |
| memory | `lgit memory` | ok | đạt |
| memory | `lgit memory` | ok | đạt |
| memory | `lgit memory DECISIONS` | ok | đạt |
| memory | `lgit memory --json` | ok | đạt |
| memory | `lgit memory ghost` | refused | đạt |
| monitor | `lgit monitor --events 5` | ok | đạt |
| new | `lgit new t-article -t article --parent $QA/made` | ok | đạt |
| new | `lgit new t-ieee -t ieee --parent $QA/made` | ok | đạt |
| new | `lgit new t-thesis -t thesis --parent $QA/made` | ok | đạt |
| new | `lgit new t-article -t article --parent $QA/made` | refused | đạt |
| new | `lgit new t-bad -t novel --parent $QA/made` | refused | đạt |
| new | `lgit new ../escape -t article --parent $QA/made` | refused | đạt |
| new | `lgit new copy --from-overleaf aaaaaaaaaaaaaaaaaaaaaaaa --parent $QA/made` | ok | đạt |
| new | `lgit new copy2 --from-overleaf cccccccccccccccccccccccc --parent $QA/made` | refused | đạt |
| new | `lgit new bare -t article --no-memory --parent $QA/made` | ok | đạt |
| new | `lgit new --no-memory writes no .agents/` | ok | đạt |
| nlm ask | `lgit nlm ask (degraded: local sources)` | ok | đạt |
| nlm ask | `lgit nlm ask ` | refused | đạt |
| nlm bind | `lgit nlm bind made-up-notebook` | refused | đạt |
| nlm bind | `lgit nlm bind -bad` | refused | đạt |
| nlm list | `lgit nlm list` | refused | đạt |
| nlm status | `lgit nlm status` | ok | đạt |
| nlm status | `lgit nlm status -p ghost` | refused | đạt |
| nlm sync | `lgit nlm sync` | refused | đạt |
| orca connect | `lgit orca connect http://127.0.0.1:9 --token t` | ok | đạt |
| orca connect | `lgit orca connect ftp://x` | refused | đạt |
| orca dispatch | `lgit orca dispatch hello` | refused | đạt |
| orca export-sidecar | `lgit orca export-sidecar --out $QA/sidecar.py` | ok | đạt |
| orca export-sidecar | `lgit orca export-sidecar --out $QA/papers/matrix/main.tex/s.py` | refused | đạt |
| orca send | `lgit orca send ctx_none hello` | refused | đạt |
| orca status | `lgit orca status` | ok | đạt |
| orchestra prompt | `lgit orchestra prompt outline` | ok | đạt |
| orchestra prompt | `lgit orchestra prompt nonsense` | refused | đạt |
| orchestra reset | `lgit orchestra reset` | ok | đạt |
| orchestra status | `lgit orchestra status` | ok | đạt |
| overleaf list | `lgit overleaf list` | ok | đạt |
| overleaf list | `lgit overleaf list --json` | ok | đạt |
| overleaf list | `lgit overleaf list` | refused | đạt |
| plugin list | `lgit plugin list` | ok | đạt |
| plugin reset | `lgit plugin reset overleaf` | ok | đạt |
| plugin reset | `lgit plugin reset ghost` | refused | đạt |
| plugin update | `lgit plugin update (no network)` | refused | đạt |
| plugin update | `lgit plugin update ghost` | refused | đạt |
| project add | `lgit project add second $QA/papers/second` | ok | đạt |
| project add | `lgit project add second $QA/papers/matrix` | refused | đạt |
| project add | `lgit project add bad $QA/nowhere` | refused | đạt |
| project list | `lgit project list` | ok | đạt |
| project remove | `lgit project remove second` | ok | đạt |
| project remove | `lgit project remove second` | refused | đạt |
| project use | `lgit project use matrix` | ok | đạt |
| project use | `lgit project use ghost` | refused | đạt |
| project use | `lgit project use matrix` | ok | đạt |
| ps | `lgit ps` | ok | đạt |
| ps | `lgit ps --json` | ok | đạt |
| pull | `lgit pull` | ok | đạt |
| pull | `lgit pull (Overleaf session expired)` | refused | đạt |
| pull | `lgit pull -p ghost` | refused | đạt |
| push | `lgit push --no-github` | ok | đạt |
| push | `lgit push (Overleaf session expired)` | refused | đạt |
| push | `lgit push (paper without Overleaf)` | refused | đạt |
| register | `lgit register $QA/papers/matrix --name matrix` | ok | đạt |
| register | `lgit register $QA/nowhere` | refused | đạt |
| remote init-hooks | `lgit remote init-hooks` | ok | đạt |
| remote init-hooks | `lgit remote init-hooks --url ftp://x` | refused | đạt |
| remote list | `lgit remote list` | ok | đạt |
| remote open | `lgit remote open (no display: prints the link)` | ok | đạt |
| remote open | `lgit remote open nobody` | refused | đạt |
| remote publish | `lgit remote publish claude https://claude.ai/code/session_1` | ok | đạt |
| remote publish | `lgit remote publish claude javascript:alert(1)` | refused | đạt |
| repo check | `lgit repo check $QA/papers/layout` | ok | đạt |
| repo check | `lgit repo check --all` | ok | đạt |
| repo check | `lgit repo check $QA/nowhere` | refused | đạt |
| repo init | `lgit repo init $QA/papers/layout` | refused | đạt |
| repo init | `lgit repo init $QA/papers/layout --title T --type paper` | ok | đạt |
| repo init | `lgit repo init $QA/papers/matrix --type novel` | refused | đạt |
| repo init-lfs | `lgit repo init-lfs` | ok | đạt |
| repo init-lfs | `lgit repo init-lfs -p ghost` | refused | đạt |
| review import | `lgit review import $QA/reviewer1.md` | ok | đạt |
| review import | `lgit review import $QA/nothing.md` | refused | đạt |
| review list | `lgit review list` | ok | đạt |
| serve import-cookies | `serve import-cookies: empty stdin` | refused | đạt |
| serve import-cookies | `lgit serve import-cookies dropbox` | refused | đạt |
| serve off | `lgit serve off` | ok | đạt |
| serve off | `lgit serve off twice` | ok | đạt |
| serve on | `lgit serve on` | ok | đạt |
| serve open | `lgit serve open (no display: prints the link)` | ok | đạt |
| serve projects | `lgit serve projects` | ok | đạt |
| serve status | `lgit serve status` | ok | đạt |
| serve status | `lgit serve status --json` | ok | đạt |
| serve token | `lgit serve token while off` | refused | đạt |
| serve token | `lgit serve token` | ok | đạt |
| skills add | `lgit skills add mine --content # Mine Be brief.` | ok | đạt |
| skills add | `lgit skills add ../evil --content x` | refused | đạt |
| skills init | `lgit skills init` | ok | đạt |
| skills list | `lgit skills list` | ok | đạt |
| skills remove | `lgit skills remove mine` | ok | đạt |
| skills remove | `lgit skills remove mine` | refused | đạt |
| skills show | `lgit skills show mine` | ok | đạt |
| skills show | `lgit skills show ghost` | refused | đạt |
| status | `lgit status` | ok | đạt |
| status | `lgit status` | ok | đạt |
| status | `lgit status` | ok | đạt |
| sync | `lgit sync --dry-run --no-github` | ok | đạt |
| sync | `lgit sync --no-github` | ok | đạt |
| sync | `lgit sync --direction sideways` | refused | đạt |
| sync | `lgit sync (Overleaf session expired)` | refused | đạt |
| ui | `lgit ui serves the Web IDE` | ok | đạt |
| ui | `lgit ui --port 99999` | refused | đạt |
| unlock | `lgit unlock overleaf` | refused | đạt |
| unlock | `lgit unlock dropbox` | refused | đạt |
| unlock | `lgit unlock overleaf` | ok | đạt |
| unregister | `lgit unregister <bootstrapped>` | ok | đạt |
| unregister | `lgit unregister $QA/nowhere` | refused | đạt |
| up | `lgit up --port 43657` | ok | đạt |
| up | `lgit up twice` | ok | đạt |
| up | `lgit up --port 0` | refused | đạt |
| up | `lgit up before serve on` | ok | đạt |
| update | `lgit update --check (no network)` | refused | đạt |
| update | `lgit update from a source checkout` | refused | đạt |
| worktrees | `lgit worktrees` | ok | đạt |

## HTTP, WebSocket và MCP

| Mục | Case | Nhánh | Kết quả |
| --- | --- | --- | --- |
| DELETE /api/auth/github | `DELETE /api/auth/github -> 200` | ok | đạt |
| DELETE /api/bib/{cite_key} | `DELETE /api/bib/doe2020 -> 200` | ok | đạt |
| DELETE /api/bib/{cite_key} | `DELETE /api/bib/doe2020 -> 404` | refused | đạt |
| DELETE /api/files | `DELETE /api/files -> 200` | ok | đạt |
| DELETE /api/files | `DELETE /api/files -> 404` | refused | đạt |
| DELETE /api/hosts/{name} | `DELETE /api/hosts/pc -> 200` | ok | đạt |
| DELETE /api/hosts/{name} | `DELETE /api/hosts/ghost -> 400` | refused | đạt |
| DELETE /api/links/{service}/lock | `DELETE /api/links/overleaf/lock -> 200` | ok | đạt |
| DELETE /api/links/{service}/lock | `DELETE /api/links/dropbox/lock -> 422` | refused | đạt |
| DELETE /api/materials/{kind}/{name} | `a wrong name must not delete the idea` | refused | đạt |
| DELETE /api/materials/{kind}/{name} | `DELETE /api/materials/experiment/e.csv -> 200` | ok | đạt |
| DELETE /api/materials/{kind}/{name} | `DELETE /api/materials/experiment/e.csv -> 404` | refused | đạt |
| DELETE /api/notebooklm/notes/{note_id} | `DELETE /api/notebooklm/notes/note_e7a5315a -> 200` | ok | đạt |
| DELETE /api/notebooklm/notes/{note_id} | `DELETE /api/notebooklm/notes/ghost -> 404` | refused | đạt |
| DELETE /api/notebooklm/sources | `DELETE /api/notebooklm/sources -> 404` | refused | đạt |
| DELETE /api/orca/workers/{dispatch_id} | `DELETE /api/orca/workers/ctx_x -> 400` | refused | đạt |
| DELETE /api/projects/{name} | `DELETE /api/projects/from-api -> 200` | ok | đạt |
| DELETE /api/projects/{name} | `DELETE /api/projects/ghost -> 404` | refused | đạt |
| DELETE /api/pty/sessions/{session_id} | `DELETE /api/pty/sessions/qa -> 200` | ok | đạt |
| DELETE /api/pty/sessions/{session_id} | `DELETE /api/pty/sessions/qa -> 404` | refused | đạt |
| DELETE /api/skills/{skill_name} | `DELETE /api/skills/mine -> 200` | ok | đạt |
| DELETE /api/skills/{skill_name} | `DELETE /api/skills/mine -> 404` | refused | đạt |
| GET / | `GET / -> 200` | ok | đạt |
| GET /api/agent/actions | `GET /api/agent/actions -> 200` | ok | đạt |
| GET /api/agent/actions | `GET /api/agent/actions -> 422` | refused | đạt |
| GET /api/agent/attachments/{filename} | `GET /api/agent/attachments/9b765ed7_a.png -> 200` | ok | đạt |
| GET /api/agent/attachments/{filename} | `GET /api/agent/attachments/ghost -> 404` | refused | đạt |
| GET /api/agent/models | `GET /api/agent/models -> 200` | ok | đạt |
| GET /api/agent/remotes | `GET /api/agent/remotes -> 200` | ok | đạt |
| GET /api/agent/sessions | `GET /api/agent/sessions -> 200` | ok | đạt |
| GET /api/agent/sessions/{session_id} | `GET /api/agent/sessions/1 -> 200` | ok | đạt |
| GET /api/agent/sessions/{session_id} | `GET /api/agent/sessions/999999 -> 404` | refused | đạt |
| GET /api/agent/sessions/{session_id}/context | `GET /api/agent/sessions/1/context -> 200` | ok | đạt |
| GET /api/agent/sessions/{session_id}/context | `GET /api/agent/sessions/999999/context -> 404` | refused | đạt |
| GET /api/agent/sessions/{session_id}/handoff | `GET /api/agent/sessions/1/handoff -> 200` | ok | đạt |
| GET /api/agent/sessions/{session_id}/handoff | `GET /api/agent/sessions/999999/handoff -> 404` | refused | đạt |
| GET /api/auth/browser-login/{provider} | `GET /api/auth/browser-login/overleaf -> 200` | ok | đạt |
| GET /api/auth/browser-login/{provider} | `GET /api/auth/browser-login/dropbox -> 422` | refused | đạt |
| GET /api/auth/status | `GET /api/auth/status -> 200` | ok | đạt |
| GET /api/bib | `GET /api/bib -> 200` | ok | đạt |
| GET /api/bib | `GET /api/bib -> 400` | refused | đạt |
| GET /api/bib/verify | `GET /api/bib/verify -> 200` | ok | đạt |
| GET /api/bib/verify | `reports the missing .bib` | ok | đạt |
| GET /api/bib/{cite_key}/read | `read without network` | ok | đạt |
| GET /api/bib/{cite_key}/read | `read without network: says why` | refused | đạt |
| GET /api/bib/{cite_key}/read | `read an unknown key` | ok | đạt |
| GET /api/bib/{cite_key}/read | `read an unknown key: says why` | refused | đạt |
| GET /api/daemon/status | `GET /api/daemon/status -> 200` | ok | đạt |
| GET /api/events | `GET /api/events -> 200` | ok | đạt |
| GET /api/events | `GET /api/events -> 422` | refused | đạt |
| GET /api/export-zip | `GET /api/export-zip -> 200` | ok | đạt |
| GET /api/files | `GET /api/files -> 200` | ok | đạt |
| GET /api/files/content | `GET /api/files/content -> 200` | ok | đạt |
| GET /api/files/content | `GET /api/files/content -> 400` | refused | đạt |
| GET /api/files/download | `GET /api/files/download -> 200` | ok | đạt |
| GET /api/files/download | `GET /api/files/download -> 404` | refused | đạt |
| GET /api/git/commit/{sha}/diff | `GET /api/git/commit/479e20ee5d1b22a99681c881f2629cc17d8b3637/diff -> 200` | ok | đạt |
| GET /api/git/commit/{sha}/diff | `GET /api/git/commit/zzzz/diff -> 404` | refused | đạt |
| GET /api/git/file-freshness | `GET /api/git/file-freshness -> 200` | ok | đạt |
| GET /api/git/file-freshness | `outside path: compared as text only` | ok | đạt |
| GET /api/git/status | `no active project yet` | refused | đạt |
| GET /api/git/status | `GET /api/git/status -> 200` | ok | đạt |
| GET /api/git/tree | `GET /api/git/tree -> 200` | ok | đạt |
| GET /api/git/worktree-diff | `GET /api/git/worktree-diff -> 200` | ok | đạt |
| GET /api/git/worktree-diff | `GET /api/git/worktree-diff -> 400` | refused | đạt |
| GET /api/git/worktrees | `GET /api/git/worktrees -> 200` | ok | đạt |
| GET /api/github/issues | `GET /api/github/issues -> 200` | ok | đạt |
| GET /api/github/issues | `GET /api/github/issues -> 400` | refused | đạt |
| GET /api/github/issues/{number} | `GET /api/github/issues/1 -> 200` | ok | đạt |
| GET /api/github/pulls | `GET /api/github/pulls -> 200` | ok | đạt |
| GET /api/github/pulls/{number} | `GET /api/github/pulls/1 -> 200` | ok | đạt |
| GET /api/github/repo | `no GitHub origin` | refused | đạt |
| GET /api/github/repo | `GET /api/github/repo -> 200` | ok | đạt |
| GET /api/host/folders | `GET /api/host/folders -> 200` | ok | đạt |
| GET /api/host/folders | `GET /api/host/folders -> 400` | refused | đạt |
| GET /api/host/open-project | `GET /api/host/open-project -> 200` | ok | đạt |
| GET /api/host/status | `GET /api/host/status -> 200` | ok | đạt |
| GET /api/hosts | `GET /api/hosts -> 200` | ok | đạt |
| GET /api/hosts/{name}/login/{provider} | `GET /api/hosts/pc/login/overleaf -> 200` | ok | đạt |
| GET /api/hosts/{name}/login/{provider} | `GET /api/hosts/ghost/login/overleaf -> 400` | refused | đạt |
| GET /api/ide/diff | `GET /api/ide/diff -> 200` | ok | đạt |
| GET /api/ide/diff | `GET /api/ide/diff -> 200` | ok | đạt |
| GET /api/ide/diff | `GET /api/ide/diff -> 400` | refused | đạt |
| GET /api/ide/scoped-edit/{edit_id} | `selection edit answered: propose` | ok | đạt |
| GET /api/ide/scoped-edit/{edit_id} | `GET /api/ide/scoped-edit/ghost -> 404` | refused | đạt |
| GET /api/ide/scoped-edit/{edit_id} | `selection edit answered: follow-up` | ok | đạt |
| GET /api/ide/scoped-edit/{edit_id} | `selection edit answered: question only` | ok | đạt |
| GET /api/ide/scoped-edit/{edit_id} | `selection edit answered: agent failure` | ok | đạt |
| GET /api/issues | `GET /api/issues -> 200` | ok | đạt |
| GET /api/issues | `GET /api/issues -> 400` | refused | đạt |
| GET /api/issues/{issue_id} | `GET /api/issues/REV-001 -> 200` | ok | đạt |
| GET /api/issues/{issue_id} | `GET /api/issues/REV-999 -> 400` | refused | đạt |
| GET /api/issues/{issue_id}/diff | `diff before a fix` | refused | đạt |
| GET /api/issues/{issue_id}/diff | `GET /api/issues/REV-001/diff -> 200` | ok | đạt |
| GET /api/latex/completions | `GET /api/latex/completions -> 200` | ok | đạt |
| GET /api/latex/outline | `GET /api/latex/outline -> 200` | ok | đạt |
| GET /api/latex/problems | `GET /api/latex/problems -> 200` | ok | đạt |
| GET /api/latex/wordcount | `GET /api/latex/wordcount -> 200` | ok | đạt |
| GET /api/links/{service} | `GET /api/links/overleaf -> 200` | ok | đạt |
| GET /api/links/{service} | `GET /api/links/dropbox -> 422` | refused | đạt |
| GET /api/links/{service} | `list notebooks while signed out` | refused | đạt |
| GET /api/materials | `GET /api/materials -> 200` | ok | đạt |
| GET /api/materials | `GET /api/materials -> 400` | refused | đạt |
| GET /api/materials/content | `GET /api/materials/content -> 200` | ok | đạt |
| GET /api/materials/content | `GET /api/materials/content -> 400` | refused | đạt |
| GET /api/mcp/tools | `GET /api/mcp/tools -> 200` | ok | đạt |
| GET /api/memory | `GET /api/memory -> 200` | ok | đạt |
| GET /api/notebooklm/status | `GET /api/notebooklm/status -> 200` | ok | đạt |
| GET /api/orca/sidecar | `GET /api/orca/sidecar -> 200` | ok | đạt |
| GET /api/orca/status | `GET /api/orca/status -> 200` | ok | đạt |
| GET /api/orchestra/status | `GET /api/orchestra/status -> 200` | ok | đạt |
| GET /api/overleaf/parity | `GET /api/overleaf/parity -> 200` | ok | đạt |
| GET /api/overleaf/parity | `parity with an expired session` | refused | đạt |
| GET /api/pdf | `no PDF before the first compile` | refused | đạt |
| GET /api/pdf | `GET /api/pdf -> 200` | ok | đạt |
| GET /api/projects | `GET /api/projects -> 200` | ok | đạt |
| GET /api/pty/sessions | `GET /api/pty/sessions -> 200` | ok | đạt |
| GET /api/remote-sync/pending | `GET /api/remote-sync/pending -> 200` | ok | đạt |
| GET /api/reviews | `GET /api/reviews -> 200` | ok | đạt |
| GET /api/reviews/{review_file}/matrix | `GET /api/reviews/r1.md/matrix -> 200` | ok | đạt |
| GET /api/reviews/{review_file}/matrix | `GET /api/reviews/ghost.md/matrix -> 404` | refused | đạt |
| GET /api/scm/branches | `GET /api/scm/branches -> 200` | ok | đạt |
| GET /api/scm/changes | `GET /api/scm/changes -> 200` | ok | đạt |
| GET /api/scm/commit | `GET /api/scm/commit -> 200` | ok | đạt |
| GET /api/scm/commit | `GET /api/scm/commit -> 400` | refused | đạt |
| GET /api/scm/file | `GET /api/scm/file -> 200` | ok | đạt |
| GET /api/scm/file | `GET /api/scm/file -> 200` | ok | đạt |
| GET /api/scm/file | `GET /api/scm/file -> 400` | refused | đạt |
| GET /api/scm/files | `GET /api/scm/files -> 200` | ok | đạt |
| GET /api/scm/files | `GET /api/scm/files -> 400` | refused | đạt |
| GET /api/scm/history | `GET /api/scm/history -> 200` | ok | đạt |
| GET /api/scm/history | `GET /api/scm/history -> 400` | refused | đạt |
| GET /api/skills | `GET /api/skills -> 200` | ok | đạt |
| GET /api/skills/{skill_name} | `GET /api/skills/mine -> 200` | ok | đạt |
| GET /api/skills/{skill_name} | `GET /api/skills/ghost -> 404` | refused | đạt |
| GET /api/system/info | `GET /api/system/info -> 200` | ok | đạt |
| GET /api/system/node | `GET /api/system/node -> 200` | ok | đạt |
| GET /api/system/update | `GET /api/system/update -> 200` | ok | đạt |
| GET /api/templates | `GET /api/templates -> 200` | ok | đạt |
| GET /api/vscode/extension.vsix | `GET /api/vscode/extension.vsix -> 200` | ok | đạt |
| GET /api/vscode/info | `GET /api/vscode/info -> 200` | ok | đạt |
| MCP /mcp | `POST /mcp -> 200` | ok | đạt |
| MCP /mcp | `POST /mcp -> 400` | refused | đạt |
| MCP /mcp/sse | `SSE announces its message endpoint` | ok | đạt |
| MCP /mcp/sse | `SSE stream opens` | ok | đạt |
| MCP /mcp/sse | `GET /mcp/sse/nothing -> 404` | refused | đạt |
| PATCH /api/agent/sessions/{session_id}/remote | `PATCH /api/agent/sessions/1/remote -> 200` | ok | đạt |
| PATCH /api/agent/sessions/{session_id}/remote | `PATCH /api/agent/sessions/1/remote -> 400` | refused | đạt |
| PATCH /api/files | `PATCH /api/files -> 200` | ok | đạt |
| PATCH /api/files | `PATCH /api/files -> 404` | refused | đạt |
| POST /api/agent/attachments | `POST /api/agent/attachments -> 201` | ok | đạt |
| POST /api/agent/attachments | `POST /api/agent/attachments -> 422` | refused | đạt |
| POST /api/agent/remotes/publish | `POST /api/agent/remotes/publish -> 201` | ok | đạt |
| POST /api/agent/remotes/publish | `POST /api/agent/remotes/publish -> 400` | refused | đạt |
| POST /api/agent/sessions | `POST /api/agent/sessions -> 201` | ok | đạt |
| POST /api/agent/sessions | `POST /api/agent/sessions -> 422` | refused | đạt |
| POST /api/agent/sessions/hydrate | `POST /api/agent/sessions/hydrate -> 200` | ok | đạt |
| POST /api/agent/sessions/{session_id}/compact | `POST /api/agent/sessions/1/compact -> 200` | ok | đạt |
| POST /api/agent/sessions/{session_id}/compact | `POST /api/agent/sessions/999999/compact -> 404` | refused | đạt |
| POST /api/agent/sessions/{session_id}/messages | `POST /api/agent/sessions/1/messages -> 201` | ok | đạt |
| POST /api/agent/sessions/{session_id}/messages | `POST /api/agent/sessions/999999/messages -> 404` | refused | đạt |
| POST /api/ai/suggest | `POST /api/ai/suggest -> 200` | ok | đạt |
| POST /api/ai/suggest | `POST /api/ai/suggest -> 422` | refused | đạt |
| POST /api/ai/suggest/cancel | `POST /api/ai/suggest/cancel -> 200` | ok | đạt |
| POST /api/auth/browser-login | `POST /api/auth/browser-login -> 422` | refused | đạt |
| POST /api/auth/browser-login | `no desktop` | refused | đạt |
| POST /api/auth/overleaf | `POST /api/auth/overleaf -> 200` | ok | đạt |
| POST /api/auth/overleaf | `POST /api/auth/overleaf -> 401` | refused | đạt |
| POST /api/auth/test | `POST /api/auth/test -> 200` | ok | đạt |
| POST /api/bib/add | `POST /api/bib/add -> 200` | ok | đạt |
| POST /api/bib/add | `POST /api/bib/add -> 400` | refused | đạt |
| POST /api/bib/enrich | `enrich without network` | ok | đạt |
| POST /api/bib/enrich | `POST /api/bib/enrich -> 400` | refused | đạt |
| POST /api/bib/normalize | `POST /api/bib/normalize -> 200` | ok | đạt |
| POST /api/bib/normalize | `POST /api/bib/normalize -> 400` | refused | đạt |
| POST /api/bib/search | `search without network` | refused | đạt |
| POST /api/chat/changes/{change_id}/undo | `POST /api/chat/changes/ce66c50379f5/undo -> 200` | ok | đạt |
| POST /api/chat/changes/{change_id}/undo | `POST /api/chat/changes/ce66c50379f5/undo -> 409` | refused | đạt |
| POST /api/chat/changes/{change_id}/undo | `POST /api/chat/changes/zzz/undo -> 404` | refused | đạt |
| POST /api/clean | `POST /api/clean -> 200` | ok | đạt |
| POST /api/compile | `POST /api/compile -> 200` | ok | đạt |
| POST /api/compile | `POST /api/compile -> 400` | refused | đạt |
| POST /api/compile | `POST /api/compile -> 200` | ok | đạt |
| POST /api/daemon/start | `POST /api/daemon/start -> 200` | ok | đạt |
| POST /api/daemon/start | `POST /api/daemon/start -> 422` | refused | đạt |
| POST /api/daemon/stop | `POST /api/daemon/stop -> 200` | ok | đạt |
| POST /api/files | `POST /api/files -> 201` | ok | đạt |
| POST /api/files | `POST /api/files -> 400` | refused | đạt |
| POST /api/files | `POST /api/files -> 400` | refused | đạt |
| POST /api/files/upload | `POST /api/files/upload -> 201` | ok | đạt |
| POST /api/files/upload | `POST /api/files/upload -> 400` | refused | đạt |
| POST /api/git/commit | `POST /api/git/commit -> 200` | ok | đạt |
| POST /api/git/commit | `POST /api/git/commit -> 400` | refused | đạt |
| POST /api/git/commit | `POST /api/git/commit -> 400` | refused | đạt |
| POST /api/git/commit | `POST /api/git/commit -> 200` | ok | đạt |
| POST /api/git/commit | `make an event` | ok | đạt |
| POST /api/git/merge-branch | `POST /api/git/merge-branch -> 200` | ok | đạt |
| POST /api/git/merge-branch | `POST /api/git/merge-branch -> 400` | refused | đạt |
| POST /api/git/push | `push without an origin` | refused | đạt |
| POST /api/git/push | `push with nothing new` | ok | đạt |
| POST /api/github/issues | `POST /api/github/issues -> 201` | ok | đạt |
| POST /api/github/issues | `POST /api/github/issues -> 400` | refused | đạt |
| POST /api/github/pulls | `POST /api/github/pulls -> 201` | ok | đạt |
| POST /api/github/pulls | `POST /api/github/pulls -> 400` | refused | đạt |
| POST /api/host/open-project | `POST /api/host/open-project -> 202` | ok | đạt |
| POST /api/host/open-project | `POST /api/host/open-project -> 202` | ok | đạt |
| POST /api/host/open-project | `a folder that does not exist ends in an error` | ok | đạt |
| POST /api/hosts | `POST /api/hosts -> 201` | ok | đạt |
| POST /api/hosts | `POST /api/hosts -> 400` | refused | đạt |
| POST /api/hosts/scan | `POST /api/hosts/scan -> 200` | ok | đạt |
| POST /api/hosts/{name}/connect | `SSH refuses the connection` | refused | đạt |
| POST /api/hosts/{name}/connect | `POST /api/hosts/ghost/connect -> 400` | refused | đạt |
| POST /api/hosts/{name}/disconnect | `POST /api/hosts/pc/disconnect -> 200` | ok | đạt |
| POST /api/hosts/{name}/disconnect | `POST /api/hosts/ghost/disconnect -> 400` | refused | đạt |
| POST /api/hosts/{name}/login/{provider} | `sign-in needs a connection` | refused | đạt |
| POST /api/hosts/{name}/login/{provider} | `POST /api/hosts/pc/login/dropbox -> 422` | refused | đạt |
| POST /api/ide/diff/revert-hunk | `POST /api/ide/diff/revert-hunk -> 200` | ok | đạt |
| POST /api/ide/diff/revert-hunk | `POST /api/ide/diff/revert-hunk -> 404` | refused | đạt |
| POST /api/ide/resolve-selection | `POST /api/ide/resolve-selection -> 200` | ok | đạt |
| POST /api/ide/resolve-selection | `POST /api/ide/resolve-selection -> 422` | refused | đạt |
| POST /api/ide/scoped-edit/request | `selection edit: propose` | ok | đạt |
| POST /api/ide/scoped-edit/request | `selection edit: follow-up` | ok | đạt |
| POST /api/ide/scoped-edit/request | `selection edit: question only` | ok | đạt |
| POST /api/ide/scoped-edit/request | `selection edit: agent failure` | ok | đạt |
| POST /api/ide/scoped-edit/request | `POST /api/ide/scoped-edit/request -> 200` | ok | đạt |
| POST /api/ide/scoped-edit/request | `POST /api/ide/scoped-edit/request -> 400` | refused | đạt |
| POST /api/ide/scoped-edit/{edit_id}/accept | `POST /api/ide/scoped-edit/edit_d1adc194df/accept -> 409` | refused | đạt |
| POST /api/ide/scoped-edit/{edit_id}/accept | `POST /api/ide/scoped-edit/edit_711d4501b4/accept -> 200` | ok | đạt |
| POST /api/ide/scoped-edit/{edit_id}/accept | `POST /api/ide/scoped-edit/ghost/accept -> 404` | refused | đạt |
| POST /api/ide/scoped-edit/{edit_id}/propose | `POST /api/ide/scoped-edit/edit_9b281dd158/propose -> 200` | ok | đạt |
| POST /api/ide/scoped-edit/{edit_id}/propose | `POST /api/ide/scoped-edit/ghost/propose -> 404` | refused | đạt |
| POST /api/ide/scoped-edit/{edit_id}/reject | `POST /api/ide/scoped-edit/edit_711d4501b4/reject -> 400` | refused | đạt |
| POST /api/ide/scoped-edit/{edit_id}/reject | `POST /api/ide/scoped-edit/edit_92e197bda1/reject -> 200` | ok | đạt |
| POST /api/ide/scoped-edit/{edit_id}/reject | `POST /api/ide/scoped-edit/edit_9b281dd158/reject -> 200` | ok | đạt |
| POST /api/ide/scoped-edit/{edit_id}/reject | `POST /api/ide/scoped-edit/ghost/reject -> 404` | refused | đạt |
| POST /api/issues | `POST /api/issues -> 201` | ok | đạt |
| POST /api/issues | `POST /api/issues -> 422` | refused | đạt |
| POST /api/issues/{issue_id}/approve | `approve before a fix` | refused | đạt |
| POST /api/issues/{issue_id}/approve | `POST /api/issues/REV-001/approve -> 200` | ok | đạt |
| POST /api/issues/{issue_id}/reject | `POST /api/issues/REV-001/reject -> 200` | ok | đạt |
| POST /api/issues/{issue_id}/reject | `POST /api/issues/REV-001/reject -> 400` | refused | đạt |
| POST /api/latex/lint | `POST /api/latex/lint -> 200` | ok | đạt |
| POST /api/latex/lint | `POST /api/latex/lint -> 422` | refused | đạt |
| POST /api/latex/synctex-forward | `POST /api/latex/synctex-forward -> 200` | ok | đạt |
| POST /api/latex/synctex-forward | `POST /api/latex/synctex-forward -> 422` | refused | đạt |
| POST /api/links/{service} | `POST /api/links/overleaf -> 409` | refused | đạt |
| POST /api/links/{service} | `POST /api/links/overleaf -> 200` | ok | đạt |
| POST /api/links/{service} | `link for MCP sync` | ok | đạt |
| POST /api/materials/text | `POST /api/materials/text -> 200` | ok | đạt |
| POST /api/materials/text | `POST /api/materials/text -> 400` | refused | đạt |
| POST /api/materials/upload | `POST /api/materials/upload -> 200` | ok | đạt |
| POST /api/materials/upload | `POST /api/materials/upload -> 400` | refused | đạt |
| POST /api/mcp/call | `POST /api/mcp/call -> 404` | refused | đạt |
| POST /api/notebooklm/bind | `POST /api/notebooklm/bind -> 502` | refused | đạt |
| POST /api/notebooklm/bind | `bind a notebook the account cannot list` | refused | đạt |
| POST /api/notebooklm/notes | `POST /api/notebooklm/notes -> 200` | ok | đạt |
| POST /api/notebooklm/notes | `POST /api/notebooklm/notes -> 400` | refused | đạt |
| POST /api/notebooklm/query | `degraded answer from local sources` | ok | đạt |
| POST /api/notebooklm/query | `says it is degraded` | refused | đạt |
| POST /api/notebooklm/query | `POST /api/notebooklm/query -> 400` | refused | đạt |
| POST /api/notebooklm/sync-sources | `POST /api/notebooklm/sync-sources -> 400` | refused | đạt |
| POST /api/orca/config | `POST /api/orca/config -> 200` | ok | đạt |
| POST /api/orca/config | `POST /api/orca/config -> 400` | refused | đạt |
| POST /api/orca/dispatch | `POST /api/orca/dispatch -> 400` | refused | đạt |
| POST /api/orca/fleet | `POST /api/orca/fleet -> 400` | refused | đạt |
| POST /api/orca/workers/{dispatch_id}/send | `POST /api/orca/workers/ctx_x/send -> 400` | refused | đạt |
| POST /api/orca/workers/{dispatch_id}/sync | `POST /api/orca/workers/ctx_x/sync -> 400` | refused | đạt |
| POST /api/orchestra/outline | `save outline` | ok | đạt |
| POST /api/orchestra/outline | `POST /api/orchestra/outline -> 422` | refused | đạt |
| POST /api/orchestra/reset | `POST /api/orchestra/reset -> 200` | ok | đạt |
| POST /api/orchestra/review | `POST /api/orchestra/review -> 200` | ok | đạt |
| POST /api/orchestra/review | `POST /api/orchestra/review -> 400` | refused | đạt |
| POST /api/overleaf/login | `POST /api/overleaf/login -> 200` | ok | đạt |
| POST /api/overleaf/login | `POST /api/overleaf/login -> 401` | refused | đạt |
| POST /api/overleaf/pull | `POST /api/overleaf/pull -> 200` | ok | đạt |
| POST /api/overleaf/pull | `/api/overleaf/pull with an expired session` | refused | đạt |
| POST /api/overleaf/pull | `/api/overleaf/pull: names the sign-in` | refused | đạt |
| POST /api/overleaf/push | `POST /api/overleaf/push -> 200` | ok | đạt |
| POST /api/overleaf/push | `/api/overleaf/push with an expired session` | refused | đạt |
| POST /api/overleaf/push | `/api/overleaf/push: names the sign-in` | refused | đạt |
| POST /api/projects | `POST /api/projects -> 201` | ok | đạt |
| POST /api/projects | `POST /api/projects -> 409` | refused | đạt |
| POST /api/projects | `POST /api/projects -> 400` | refused | đạt |
| POST /api/projects | `POST /api/projects -> 201` | ok | đạt |
| POST /api/projects/new | `POST /api/projects/new -> 201` | ok | đạt |
| POST /api/projects/new | `POST /api/projects/new -> 400` | refused | đạt |
| POST /api/projects/new | `POST /api/projects/new -> 400` | refused | đạt |
| POST /api/projects/{name}/activate | `POST /api/projects/matrix/activate -> 200` | ok | đạt |
| POST /api/projects/{name}/activate | `POST /api/projects/ghost/activate -> 404` | refused | đạt |
| POST /api/projects/{name}/activate | `POST /api/projects/matrix/activate -> 200` | ok | đạt |
| POST /api/remote-sync/dispatch | `POST /api/remote-sync/dispatch -> 200` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat /ask answers: sent` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat /ask answers` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat an agent turn edits and reports the diff: sent` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat an agent turn edits and reports the diff` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat /ask with nothing to ask is refused: sent` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat /ask with nothing to ask is refused` | refused | đạt |
| POST /api/remote-sync/dispatch | `chat a failing agent says why: sent` | ok | đạt |
| POST /api/remote-sync/dispatch | `chat a failing agent says why` | refused | đạt |
| POST /api/remote-sync/dispatch | `POST /api/remote-sync/dispatch -> 404` | refused | đạt |
| POST /api/remote-sync/event | `POST /api/remote-sync/event -> 200` | ok | đạt |
| POST /api/remote-sync/event | `POST /api/remote-sync/event -> 422` | refused | đạt |
| POST /api/remote-sync/install | `POST /api/remote-sync/install -> 200` | ok | đạt |
| POST /api/remote-sync/install | `POST /api/remote-sync/install -> 400` | refused | đạt |
| POST /api/reviews | `POST /api/reviews -> 200` | ok | đạt |
| POST /api/reviews | `POST /api/reviews -> 400` | refused | đạt |
| POST /api/reviews/export-rebuttal | `POST /api/reviews/export-rebuttal -> 200` | ok | đạt |
| POST /api/reviews/export-rebuttal | `POST /api/reviews/export-rebuttal -> 404` | refused | đạt |
| POST /api/reviews/upload | `POST /api/reviews/upload -> 200` | ok | đạt |
| POST /api/reviews/upload | `another extension is stored as .md text` | ok | đạt |
| POST /api/reviews/{review_file}/auto-fix | `POST /api/reviews/r1.md/auto-fix -> 200` | ok | đạt |
| POST /api/reviews/{review_file}/auto-fix | `POST /api/reviews/ghost.md/auto-fix -> 404` | refused | đạt |
| POST /api/reviews/{review_file}/parse | `POST /api/reviews/r1.md/parse -> 200` | ok | đạt |
| POST /api/reviews/{review_file}/parse | `POST /api/reviews/ghost.md/parse -> 404` | refused | đạt |
| POST /api/scm/branches | `POST /api/scm/branches -> 201` | ok | đạt |
| POST /api/scm/branches | `POST /api/scm/branches -> 400` | refused | đạt |
| POST /api/scm/branches/switch | `POST /api/scm/branches/switch -> 200` | ok | đạt |
| POST /api/scm/branches/switch | `POST /api/scm/branches/switch -> 200` | ok | đạt |
| POST /api/scm/branches/switch | `POST /api/scm/branches/switch -> 400` | refused | đạt |
| POST /api/scm/branches/switch | `back to main` | ok | đạt |
| POST /api/search/grep | `POST /api/search/grep -> 200` | ok | đạt |
| POST /api/search/grep | `POST /api/search/grep -> 400` | refused | đạt |
| POST /api/search/replace | `POST /api/search/replace -> 200` | ok | đạt |
| POST /api/search/replace | `POST /api/search/replace -> 400` | refused | đạt |
| POST /api/sync/3way | `POST /api/sync/3way -> 200` | ok | đạt |
| POST /api/sync/3way | `POST /api/sync/3way -> 200` | ok | đạt |
| POST /api/sync/3way | `/api/sync/3way with an expired session` | refused | đạt |
| POST /api/sync/3way | `/api/sync/3way: names the sign-in` | refused | đạt |
| POST /api/system/node | `POST /api/system/node -> 200` | ok | đạt |
| POST /api/system/node | `POST /api/system/node -> 422` | refused | đạt |
| POST /api/system/update/check | `update check without network` | ok | đạt |
| POST /api/tikz/blocks | `POST /api/tikz/blocks -> 200` | ok | đạt |
| POST /api/tikz/blocks | `POST /api/tikz/blocks -> 422` | refused | đạt |
| POST /api/tikz/render | `POST /api/tikz/render -> 200` | ok | đạt |
| POST /api/tikz/render | `a broken block is reported` | ok | đạt |
| POST /api/tikz/render | `POST /api/tikz/render -> 422` | refused | đạt |
| PUT /api/agent/sessions/{session_id}/pins | `PUT /api/agent/sessions/1/pins -> 200` | ok | đạt |
| PUT /api/agent/sessions/{session_id}/pins | `PUT /api/agent/sessions/999999/pins -> 404` | refused | đạt |
| PUT /api/files/content | `PUT /api/files/content -> 200` | ok | đạt |
| PUT /api/files/content | `PUT /api/files/content -> 400` | refused | đạt |
| PUT /api/issues/{issue_id}/guidance | `PUT /api/issues/REV-001/guidance -> 200` | ok | đạt |
| PUT /api/issues/{issue_id}/guidance | `PUT /api/issues/REV-999/guidance -> 400` | refused | đạt |
| PUT /api/skills/{skill_name} | `PUT /api/skills/mine -> 200` | ok | đạt |
| PUT /api/skills/{skill_name} | `PUT /api/skills/bad..name -> 400` | refused | đạt |
| WS /ws/events | `events reach a subscriber` | ok | đạt |
| WS /ws/events | `events: foreign Origin refused` | refused | đạt |
| WS /ws/pty | `terminal: foreign Origin refused` | refused | đạt |
| WS /ws/pty | `terminal runs a command` | ok | đạt |
| apply_reviewer_revision | `apply_reviewer_revision(paper_name='matrix', review_file='r1.md')` | ok | đạt |
| apply_reviewer_revision | `apply_reviewer_revision(paper_name='ghost', review_file='r1.md')` | refused | đạt |
| apply_scoped_edit | `apply_scoped_edit(edit_id='edit_e805e50fdd', replacement_latex='\\documentclass{artic')` | ok | đạt |
| apply_scoped_edit | `apply_scoped_edit(edit_id='ghost', replacement_latex='x')` | refused | đạt |
| bind_remote_session | `bind_remote_session(provider='claude', remote_url='https://claude.ai/co')` | ok | đạt |
| bind_remote_session | `bind_remote_session(remote_url='javascript:x')` | refused | đạt |
| check_repo_layout | `check_repo_layout()` | ok | đạt |
| check_repo_layout | `check_repo_layout(project='ghost')` | refused | đạt |
| check_worktree_parity | `check_worktree_parity()` | ok | đạt |
| check_worktree_parity | `check_worktree_parity(project='other')` | refused | đạt |
| compact_session_context | `compact_session_context(summary='s')` | ok | đạt |
| compact_session_context | `compact_session_context(session_uid='ghost', summary='s')` | refused | đạt |
| compile_project | `compile_project()` | ok | đạt |
| compile_project | `compile_project(engine='word')` | refused | đạt |
| create_and_compile_tikz_figure | `create_and_compile_tikz_figure(figure_name='box', tikz_code='\\draw (0,0) rectangl')` | ok | đạt |
| create_and_compile_tikz_figure | `create_and_compile_tikz_figure(figure_name='../x', tikz_code='x')` | refused | đạt |
| create_review_scoped_edit | `create_review_scoped_edit(review_file='r1.md', item_id='R1-C1', file_path='main.tex', start_line='1', end_line` | ok | đạt |
| create_review_scoped_edit | `create_review_scoped_edit(review_file='r1.md', item_id='R1-C1', file_path='ghost.tex', start_line='1', end_lin` | refused | đạt |
| daemon_sync_once | `daemon_sync_once(push_github='False')` | ok | đạt |
| daemon_sync_once | `daemon_sync_once(project='ghost')` | refused | đạt |
| enrich_bib_metadata | `enrich_bib_metadata()` | ok | đạt |
| enrich_bib_metadata | `enrich_bib_metadata(bib_file='../x.bib')` | refused | đạt |
| export_rebuttal_letter | `export_rebuttal_letter()` | ok | đạt |
| export_rebuttal_letter | `export_rebuttal_letter(review_files="['ghost.md']")` | refused | đạt |
| export_zip | `export_zip()` | ok | đạt |
| export_zip | `export_zip(project='ghost')` | refused | đạt |
| get_paper_skill | `get_paper_skill(skill_name='mcp-skill')` | ok | đạt |
| get_paper_skill | `get_paper_skill(skill_name='ghost')` | refused | đạt |
| get_scoped_edit_task | `get_scoped_edit_task(edit_id='edit_e805e50fdd')` | ok | đạt |
| get_scoped_edit_task | `get_scoped_edit_task(edit_id='ghost')` | refused | đạt |
| get_session_context | `get_session_context()` | ok | đạt |
| get_session_context | `get_session_context(session_uid='ghost')` | refused | đạt |
| get_session_handoff | `get_session_handoff()` | ok | đạt |
| get_session_handoff | `get_session_handoff(session_uid='ghost')` | refused | đạt |
| git_commit_and_push | `git_commit_and_push(message='mcp', push_remote='False')` | ok | đạt |
| git_commit_and_push | `git_commit_and_push(message='')` | refused | đạt |
| git_status_and_diff | `git_status_and_diff()` | ok | đạt |
| git_status_and_diff | `git_status_and_diff(project='ghost')` | refused | đạt |
| git_worktrees_status | `git_worktrees_status()` | ok | đạt |
| git_worktrees_status | `git_worktrees_status(project='ghost')` | refused | đạt |
| grep_project | `grep_project(query='Attention')` | ok | đạt |
| grep_project | `grep_project(query='(', regex='True')` | refused | đạt |
| ingest_and_parse_review | `ingest_and_parse_review(review_file='r1.md')` | ok | đạt |
| ingest_and_parse_review | `ingest_and_parse_review(review_file='ghost.md')` | refused | đạt |
| init_repo_layout | `init_repo_layout(title='T', kind='paper')` | ok | đạt |
| init_repo_layout | `init_repo_layout(kind='novel')` | refused | đạt |
| latex_outline | `latex_outline()` | ok | đạt |
| latex_outline | `latex_outline(project='ghost')` | refused | đạt |
| latex_problems | `latex_problems()` | ok | đạt |
| latex_problems | `latex_problems(project='ghost')` | refused | đạt |
| latex_word_count | `latex_word_count()` | ok | đạt |
| latex_word_count | `latex_word_count(project='ghost')` | refused | đạt |
| leafgit_issue_create | `leafgit_issue_create(source='R2', type='minor-wording', target='main.tex#L1-L1')` | ok | đạt |
| leafgit_issue_create | `leafgit_issue_create(source='R2', type='bogus', target='main.tex#L1-L1')` | refused | đạt |
| leafgit_issue_get | `leafgit_issue_get(issue_id='REV-001')` | ok | đạt |
| leafgit_issue_get | `leafgit_issue_get(issue_id='REV-999')` | refused | đạt |
| leafgit_issue_list | `leafgit_issue_list()` | ok | đạt |
| leafgit_issue_list | `leafgit_issue_list(status='nonsense')` | refused | đạt |
| leafgit_issue_submit_fix | `leafgit_issue_submit_fix(issue_id='REV-001', commit='46e76f453ba1f16f42bf', response='Done.')` | ok | đạt |
| leafgit_issue_submit_fix | `leafgit_issue_submit_fix(issue_id='REV-001', commit='46e76f453ba1f16f42bf', response='Done.')` | ok | đạt |
| leafgit_issue_submit_fix | `leafgit_issue_submit_fix(issue_id='REV-999', commit='x', response='y')` | refused | đạt |
| list_paper_skills | `list_paper_skills()` | ok | đạt |
| list_paper_skills | `list_paper_skills(project='ghost')` | refused | đạt |
| list_project_files | `list_project_files()` | ok | đạt |
| list_project_files | `list_project_files(project='ghost')` | refused | đạt |
| list_projects | `list_projects()` | ok | đạt |
| list_references | `list_references()` | ok | đạt |
| list_references | `list_references(bib_file='../x.bib')` | refused | đạt |
| log_agent_session | `log_agent_session(agent_name='claude', session_title='t', user_intent='u', agent_response_summary='a')` | ok | đạt |
| log_agent_session | `log_agent_session(agent_name='claude', session_title='t', user_intent='u', agent_response_summary='a', remote_` | refused | đạt |
| normalize_references | `normalize_references(sync_scholar='False')` | ok | đạt |
| normalize_references | `normalize_references(bib_file='../x.bib', sync_scholar='False')` | refused | đạt |
| notebooklm_delete_source | `notebooklm_delete_source(source_key='ghost')` | refused | đạt |
| notebooklm_query | `notebooklm_query(question='what is attention')` | ok | đạt |
| notebooklm_query | `notebooklm_query(question='')` | refused | đạt |
| notebooklm_status | `notebooklm_status()` | ok | đạt |
| notebooklm_status | `notebooklm_status(project='ghost')` | refused | đạt |
| notebooklm_sync_sources | `notebooklm_sync_sources()` | refused | đạt |
| notebooklm_sync_sources | `notebooklm_sync_sources(project='ghost')` | refused | đạt |
| orca_dispatch | `orca_dispatch(prompt='hi')` | refused | đạt |
| orca_dispatch_fleet | `orca_dispatch_fleet(objective='o', subtasks='[]')` | refused | đạt |
| orca_pool_status | `orca_pool_status()` | ok | đạt |
| orca_pool_status | `orca_pool_status(project='ghost')` | refused | đạt |
| orca_send_followup | `orca_send_followup(dispatch_id='ctx_x', message='m')` | refused | đạt |
| orca_sync_and_merge | `orca_sync_and_merge(dispatch_id='ctx_x')` | refused | đạt |
| orchestra_get_materials | `orchestra_get_materials()` | ok | đạt |
| orchestra_get_materials | `orchestra_get_materials(kind='nonsense')` | refused | đạt |
| orchestra_get_stage_prompt | `orchestra_get_stage_prompt(stage='outline')` | ok | đạt |
| orchestra_get_stage_prompt | `orchestra_get_stage_prompt(stage='nonsense')` | refused | đạt |
| orchestra_record_review | `orchestra_record_review(verdict='improvement', feedback='ok')` | ok | đạt |
| orchestra_record_review | `orchestra_record_review(verdict='maybe', feedback='x')` | refused | đạt |
| orchestra_register_figure | `orchestra_register_figure(path='images/box.pdf', caption='Box')` | ok | đạt |
| orchestra_register_figure | `orchestra_register_figure(path='../x.png', caption='x')` | refused | đạt |
| orchestra_save_outline | `orchestra_save_outline(outline_json="{'sections': [{'titl")` | ok | đạt |
| orchestra_save_outline | `orchestra_save_outline(outline_json='not json')` | refused | đạt |
| orchestra_status | `orchestra_status()` | ok | đạt |
| orchestra_status | `orchestra_status(project='ghost')` | refused | đạt |
| poll_pending_prompts | `poll_pending_prompts()` | ok | đạt |
| poll_pending_prompts | `poll_pending_prompts(project='ghost')` | refused | đạt |
| push_remote_turn | `push_remote_turn(session_uid='9944c06a2c134e86be83', assistant_message='hi')` | ok | đạt |
| push_remote_turn | `push_remote_turn(session_uid='9944c06a2c134e86be83', project='ghost')` | refused | đạt |
| read_cited_paper | `read_cited_paper(cite_key='vaswani2017')` | refused | đạt |
| read_cited_paper | `read_cited_paper(cite_key='ghost')` | refused | đạt |
| read_latex_file | `read_latex_file(rel_path='main.tex')` | ok | đạt |
| read_latex_file | `read_latex_file(rel_path='../../etc/passwd')` | refused | đạt |
| save_paper_skill | `save_paper_skill(skill_name='mcp-skill', content='# S')` | ok | đạt |
| save_paper_skill | `save_paper_skill(skill_name='../x', content='x')` | refused | đạt |
| server | `no traceback in the server log` | ok | đạt |
| switch_project | `switch_project(name='matrix')` | ok | đạt |
| switch_project | `switch_project(name='ghost')` | refused | đạt |
| sync_3way | `sync_3way(dry_run='True', push_github='False')` | ok | đạt |
| sync_3way | `sync_3way(project='ghost')` | refused | đạt |
| sync_pull_overleaf | `sync_pull_overleaf()` | ok | đạt |
| sync_pull_overleaf | `sync_pull_overleaf(project='ghost')` | refused | đạt |
| sync_push_overleaf | `sync_push_overleaf()` | ok | đạt |
| sync_push_overleaf | `sync_push_overleaf(project='ghost')` | refused | đạt |
| update_review_item | `update_review_item(review_file='r1.md', item_id='R1-C1', status='in_progress')` | ok | đạt |
| update_review_item | `update_review_item(review_file='r1.md', item_id='ghost')` | refused | đạt |
| update_session_pins | `update_session_pins(pinned_files="['main.tex']")` | ok | đạt |
| update_session_pins | `update_session_pins(session_uid='ghost', pinned_files="['main.tex']")` | refused | đạt |
| verify_citations | `verify_citations()` | ok | đạt |
| verify_citations | `verify_citations(bib_file='ghost.bib')` | refused | đạt |
| write_latex_file | `write_latex_file(rel_path='sections/m.tex', content='x\n')` | ok | đạt |
| write_latex_file | `write_latex_file(rel_path='.git/config', content='x')` | refused | đạt |
| write_latex_file | `write_latex_file(rel_path='.agents/issues/REV-0', content='x')` | refused | đạt |

## Web IDE (Playwright)

| Mục | Case | Nhánh | Kết quả |
| --- | --- | --- | --- |
| AI edit | `without a selection the current line is locked` | ok | đạt |
| AI edit | `the toolbar button opens the popup; ✕ closes it` | ok | đạt |
| AI edit | `Ctrl+I opens it; Escape closes it` | ok | đạt |
| AI edit | `selecting with the mouse offers the button` | ok | đạt |
| AI edit | `each preset fills the instruction` | ok | đạt |
| AI edit | `Reject keeps the file` | ok | đạt |
| AI edit | `an empty instruction is refused` | refused | đạt |
| AI edit | `a question gets an answer and no diff` | ok | đạt |
| AI edit | `an agent failure is shown` | refused | đạt |
| AI edit | `Enter sends; Approve writes the change` | ok | đạt |
| AI edit | `unsaved typing is saved first and survives Approve` | ok | đạt |
| AI edit | `if the file cannot be saved, nothing is sent` | refused | đạt |
| AI suggest | `off by default: typing sends nothing` | refused | đạt |
| AI suggest | `on: the bar says what is sent and to which model` | ok | đạt |
| AI suggest | `a pause shows grey text, Tab accepts it` | ok | đạt |
| AI suggest | `Esc dismisses it` | ok | đạt |
| AI suggest | `it never covers the completion list` | refused | đạt |
| AI suggest | `remembered after a reload` | ok | đạt |
| AI suggest | `no model available is said once` | ok (stubbed service) | đạt |
| AI suggest | `typing on drops the request in flight` | ok | đạt |
| AI suggest | `turned off again` | ok | đạt |
| Accounts | `without the host's Firefox the Overleaf sign-in is off` | refused | đạt |
| Accounts | `without the host's Firefox the NotebookLM sign-in is off` | refused | đạt |
| Accounts | `sign in to GitHub by device code` | ok | đạt |
| Accounts | `overleaf sign-in that cannot start reports why` | ok (stubbed service) | đạt |
| Accounts | `notebooklm sign-in that cannot start reports why` | ok (stubbed service) | đạt |
| Accounts | `an empty cookie is refused` | refused | đạt |
| Accounts | `a bad cookie is refused` | refused | đạt |
| Accounts | `a good cookie is saved` | ok | đạt |
| Accounts | `test connections` | ok | đạt |
| Accounts | `disconnect GitHub` | ok | đạt |
| Agents | `save the node name and role` | ok | đạt |
| Agents | `copy both MCP configs` | ok | đạt |
| Appearance | `switch the theme twice` | ok | đạt |
| Attachments | `attach a file and remove it` | ok | đạt |
| Attachments | `attach an image and remove it` | ok | đạt |
| Attachments | `paste an image into the composer` | ok | đạt |
| Attachments | `drop a file on the chat` | ok | đạt |
| Attachments | `send them; the picture opens large and closes` | ok | đạt |
| Auto-compile | `is off by default` | ok | đạt |
| Auto-compile | `compiles after the editor changes once turned on` | ok | đạt |
| Auto-compile | `turned off, a change compiles nothing` | refused | đạt |
| Auto-sync | `start and stop the daemon` | ok | đạt |
| Chat | `new chat` | ok | đạt |
| Chat | `each suggested prompt fills the composer` | ok | đạt |
| Chat | `slash menu lists /ask; picking fills the composer` | ok | đạt |
| Chat | `the / button opens the menu; Escape closes it` | ok | đạt |
| Chat | `an empty message does nothing` | refused | đạt |
| Chat | `a question is answered and changes nothing` | ok | đạt |
| Chat | `Enter sends /ask` | ok | đạt |
| Chat | `an agent turn shows what changed and keeps unsaved typing` | ok | đạt |
| Chat | `Undo puts the file back` | ok | đạt |
| Chat | `/ask without words is refused` | refused | đạt |
| Chat | `a command of the CLI terminal is refused in the chat` | refused | đạt |
| Chat | `picking a terminal command in the menu sends nothing` | refused | đạt |
| Chat | `an agent failure appears in the chat` | refused | đạt |
| Chat | `copy a code block` | ok (stubbed service) | đạt |
| Chat | `answers show headings, lists, tables, quotes, links, math and code` | ok | đạt |
| Chat | `a file name in an answer opens that file` | ok (stubbed service) | đạt |
| Command palette | `Ctrl+K opens it` | ok | đạt |
| Command palette | `typing filters; nonsense shows no match` | ok | đạt |
| Command palette | `click outside closes it` | ok | đạt |
| Command palette | `run: Compile Active Paper (Ctrl+S)` | ok | đạt |
| Command palette | `run: Run 3-Way Git <-> Overleaf Sync` | ok | đạt |
| Command palette | `run: Switch to LaTeX IDE` | ok | đạt |
| Command palette | `run: Switch to AI Sessions (Claude / Antigravity / Codex)` | ok | đạt |
| Command palette | `run: Switch to PaperOrchestra, Skills & Reviews` | ok | đạt |
| Command palette | `run: Switch to Revision Tickets (Issues)` | ok | đạt |
| Command palette | `run: Switch to Agent Memory` | ok | đạt |
| Command palette | `run: Switch to Visual Reference Manager` | ok | đạt |
| Command palette | `run: Compact Active AI Session Context (/compact)` | ok | đạt |
| Command palette | `run: Sync Repo Sessions (Multi-Device Hydrate)` | ok | đạt |
| Command palette | `run: Toggle Dark / Light Mode` | ok | đạt |
| Command palette | `run: Open Settings` | ok | đạt |
| Command palette | `run: New Project` | ok | đạt |
| Command palette | `run: Open Project (this machine or a server)` | ok | đạt |
| Command palette | `run: Check for LeafGit Updates` | ok | đạt |
| Compile | `button compiles and renders the PDF` | ok | đạt |
| Compile | `Recompile from scratch deletes the old build files, then compiles` | ok | đạt |
| Compile | `Clear cached files deletes the build files and says which` | ok | đạt |
| Compile | `Ctrl+S saves and compiles` | ok | đạt |
| Compile | `a LaTeX error shows diagnostics` | refused | đạt |
| Completion | `commands, environments and keys are offered` | ok | đạt |
| Completion | `typing \cite{ opens the key list in the editor` | ok (stubbed service) | đạt |
| Completion | `typing a backslash opens the list` | ok | đạt |
| Completion | `Tab accepts, Tab leaves the braces` | ok | đạt |
| Completion | `Tab and Shift-Tab move between placeholders` | ok | đạt |
| Completion | `an environment name brings its \end and one brace` | ok | đạt |
| Completion | `a typed \begin{x} gets its \end{x} with Enter` | ok | đạt |
| Completion | `\fig offers the whole figure, Tab goes to the caption` | ok | đạt |
| Completion | `\end{ offers the open environment` | ok | đạt |
| Completion | `Enter after a complete command is a new line` | ok | đạt |
| Completion | `a line break \\ offers nothing` | refused | đạt |
| Completion | `labels inside \ref{ and keys inside \cite` | ok | đạt |
| Completion | `files inside \input{ and packages inside \usepackage{` | ok | đạt |
| Completion | `commands of the paper are offered with their braces` | ok | đạt |
| Completion | `Tab and Shift-Tab indent when nothing is open` | ok | đạt |
| Files | `click a file opens it` | ok | đạt |
| Files | `new file, then Cancel` | ok | đạt |
| Files | `new file, then Escape` | ok | đạt |
| Files | `create a file at the root` | ok | đạt |
| Files | `an empty name is refused` | refused | đạt |
| Files | `a name outside the paper is refused` | refused | đạt |
| Files | `create a folder` | ok | đạt |
| Files | `upload from the toolbar` | ok | đạt |
| Files | `refresh the tree` | ok | đạt |
| Files | `folder menu: new file and new folder` | ok | đạt |
| Files | `folder menu: upload into it` | ok | đạt |
| Files | `file menu: download` | ok | đạt |
| Files | `rename` | ok | đạt |
| Files | `drag a file into a folder` | ok | đạt |
| Files | `drop a file from the computer` | ok | đạt |
| Files | `delete needs a second click` | ok | đạt |
| Find | `button opens and ✕ closes the bar` | ok | đạt |
| Find | `Ctrl+F opens it` | ok | đạt |
| Find | `empty pattern is refused` | refused | đạt |
| Find | `find in this file` | ok | đạt |
| Find | `grep the project and jump to a match` | ok | đạt |
| Find | `a broken regular expression is refused` | refused | đạt |
| Find | `replace in file and in project` | ok | đạt |
| Find | `Escape closes the bar` | ok | đạt |
| Git | `refresh status and graph` | ok | đạt |
| Git | `an empty commit message is refused` | refused | đạt |
| Git | `commit only the chosen files` | ok | đạt |
| Git | `commit and push` | ok | đạt |
| Git | `push what is committed but not pushed` | ok | đạt |
| Info | `copy the system information` | ok | đạt |
| Inspector | `open the drawer and refresh` | ok | đạt |
| Inspector | `a touched file opens in the editor` | ok (stubbed service) | đạt |
| Inspector | `✕ closes the drawer` | ok | đạt |
| Issues | `a ticket from the selection pre-fills the form` | ok | đạt |
| Issues | `Cancel closes the form` | ok | đạt |
| Issues | `a ticket without selection is refused` | refused | đạt |
| Issues | `create a ticket` | ok | đạt |
| Issues | `refresh and filter by status and source` | ok | đạt |
| Issues | `select it and save guidance` | ok | đạt |
| Issues | `ask for changes needs words` | refused | đạt |
| Issues | `request changes sends it back` | ok | đạt |
| Issues | `approve` | ok | đạt |
| Layout | `drag the divider` | ok | đạt |
| Layout | `the split is remembered after a reload` | ok | đạt |
| Layout | `drag the file tree splitter` | ok | đạt |
| Layout | `the tree toggle hides and shows the file tree` | ok | đạt |
| Layout | `keys hide the rail and the file tree` | ok | đạt |
| Layout | `the rail toggle in the header hides the rail` | ok | đạt |
| Layout | `view modes: LaTeX only, PDF only, both` | ok | đạt |
| Layout | `the view mode is remembered after a reload` | ok | đạt |
| Layout | `a group menu opens, closes on Escape and on a click outside` | ok | đạt |
| Layout | `the more menu holds accounts, palette and theme` | ok | đạt |
| Layout | `storage blocked: the layout still works` | ok | đạt |
| Links | `link without choosing is refused` | refused | đạt |
| Links | `link and lock the chosen project` | ok | đạt |
| Links | `unlock asks first; refusing keeps the lock` | refused | đạt |
| Links | `unlock after confirming` | ok | đạt |
| Live diff | `open, refresh, close` | ok | đạt |
| Live diff | `show the lines of a hunk in the editor` | ok | đạt |
| Live diff | `revert one hunk` | ok | đạt |
| MCP tab | `the first tool is selected on arrival and runs` | ok | đạt |
| MCP tab | `every tool can be selected` | ok | đạt |
| MCP tab | `run a tool` | ok | đạt |
| MCP tab | `invalid JSON is refused` | refused | đạt |
| Materials | `upload without a file is refused` | refused | đạt |
| Materials | `upload an experiment log` | ok | đạt |
| Materials | `save without a selection is refused` | refused | đạt |
| Materials | `open, edit, save, delete` | ok | đạt |
| Memory | `shows files, timeline and counts` | ok | đạt |
| Memory | `refresh picks up a new entry` | ok | đạt |
| Memory | `open a memory file in the editor` | ok | đạt |
| Memory | `open a project skill` | ok | đạt |
| Navigation | `tab Sync` | ok | đạt |
| Navigation | `tab Mcp` | ok | đạt |
| Navigation | `tab Bib` | ok | đạt |
| Navigation | `tab Agents` | ok | đạt |
| Navigation | `tab Orchestra` | ok | đạt |
| Navigation | `tab NotebookLM` | ok | đạt |
| Navigation | `tab Memory` | ok | đạt |
| Navigation | `tab Issues` | ok | đạt |
| Navigation | `tab Ide` | ok | đạt |
| Navigation | `theme button switches to light` | ok | đạt |
| Navigation | `theme button switches to dark` | ok | đạt |
| Navigation | `project picker opens, filters and says when nothing matches` | ok | đạt |
| Navigation | `click outside closes the picker` | ok | đạt |
| Navigation | `switch to another project and back` | ok | đạt |
| Navigation | `Escape closes palette, sync menu and picker` | ok | đạt |
| Navigation | `picker: + Add server opens the Remote settings` | ok | đạt |
| Navigation | `picker: Scan network opens Remote and scans` | ok | đạt |
| New project | `close with ✕` | ok | đạt |
| New project | `close with a click outside` | ok | đạt |
| New project | `close with Escape` | ok | đạt |
| New project | `an Overleaf ID disables the template choice` | ok | đạt |
| New project | `a folder with files is refused` | refused | đạt |
| New project | `create from a template` | ok | đạt |
| NotebookLM | `bind without an ID is refused` | refused | đạt |
| NotebookLM | `bind without a sign-in is refused` | refused | đạt |
| NotebookLM | `show the add-source box; add and 2-way sync report why` | refused | đạt |
| NotebookLM | `refresh` | ok | đạt |
| NotebookLM | `suggested question 1 answers from local files` | ok | đạt |
| NotebookLM | `suggested question 2 answers from local files` | ok | đạt |
| NotebookLM | `suggested question 3 answers from local files` | ok | đạt |
| NotebookLM | `ask with the button and with Enter` | ok | đạt |
| NotebookLM | `the question appears at once and three dots wait for the answer` | ok | đạt |
| NotebookLM | `a question asked again shows its answer where it was typed` | ok (stubbed service) | đạt |
| NotebookLM | `a failed question shows why and can be tried again` | ok (stubbed service) | đạt |
| NotebookLM | `studio preset: briefing` | ok | đạt |
| NotebookLM | `studio preset: table` | ok | đạt |
| NotebookLM | `studio preset: faq` | ok | đạt |
| NotebookLM | `studio preset: outline` | ok | đạt |
| NotebookLM | `an empty note is refused` | refused | đạt |
| NotebookLM | `save a note and delete it` | ok | đạt |
| NotebookLM | `sources and answers: remove, save, copy` | ok (stubbed service) | đạt |
| Orca | `turn the pool on and off` | ok | đạt |
| Orca | `bridge panel: save an address, copy the sidecar command` | ok | đạt |
| Orca | `sync, merge and stop a worker` | ok (stubbed service) | đạt |
| Orchestra | `refresh` | ok | đạt |
| Orchestra | `an outline that is not JSON is refused` | refused | đạt |
| Orchestra | `save the outline and reset` | ok | đạt |
| Outline | `the button lists the sections` | ok | đạt |
| Outline | `filters: labels and figures are empty, All shows the section` | ok | đạt |
| Outline | `reload and click a row jumps to its line` | ok | đạt |
| Outline | `the close button hides the panel` | ok | đạt |
| PDF | `zoom out and in` | ok | đạt |
| PDF | `typing a page number goes to that page` | ok | đạt |
| PDF | `the zoom list: a percentage, fit page and fit width` | ok | đạt |
| PDF | `the zoom reaches 25% and 400%, no more` | ok | đạt |
| PDF | `Ctrl + wheel zooms with the mouse` | ok | đạt |
| PDF | `Ctrl +, - and 0 zoom while over the PDF` | ok | đạt |
| PDF | `the page number box and the previous and next buttons` | ok | đạt |
| PDF | `scrolling updates the page number` | ok | đạt |
| PDF | `a fitted page follows the size of the pane` | ok | đạt |
| PDF | `double click jumps to the source` | ok | đạt |
| PDF | `selected text on the page offers an AI edit` | ok | đạt |
| Problems | `a clean compile lists no errors` | ok | đạt |
| Problems | `an error is listed and a click jumps to its line` | refused | đạt |
| Problems | `the filters and the reload button` | ok | đạt |
| Problems | `no compile log yet says so` | ok (stubbed service) | đạt |
| Problems | `typing a mistake marks it in the editor and lists it` | ok | đạt |
| Problems | `a live problem: click jumps to its line` | ok | đạt |
| Problems | `✨ AI asks for a correction of that line` | ok | đạt |
| Problems | `Fix puts the mistake right` | ok | đạt |
| Problems | `the panel is resized by dragging, double click and arrows` | ok | đạt |
| Problems | `LaTeX only keeps the panel under the editor` | ok | đạt |
| Problems | `✨ AI on an error of the compile log` | refused | đạt |
| References | `choose another .bib file` | ok | đạt |
| References | `filter and refresh` | ok | đạt |
| References | `BibSyncOne without a selection is refused` | refused | đạt |
| References | `BibDelete without a selection is refused` | refused | đạt |
| References | `BibReadPaper without a selection is refused` | refused | đạt |
| References | `select a card and copy its key` | ok | đạt |
| References | `links inside a card do not select it` | ok | đạt |
| References | `save an edited entry` | ok | đạt |
| References | `an empty editor is refused` | refused | đạt |
| References | `format locally` | ok | đạt |
| References | `Scholar normalise without network is refused` | refused | đạt |
| References | `enrich without network` | refused | đạt |
| References | `verify citations` | ok | đạt |
| References | `Scholar search needs a query` | refused | đạt |
| References | `Scholar search without network` | refused | đạt |
| References | `read the paper without network` | ok | đạt |
| References | `sync one entry without network` | refused | đạt |
| References | `delete the selected entry` | ok | đạt |
| Remote | `a scan with nothing says so` | ok | đạt |
| Remote | `use a found machine fills the form` | ok (stubbed service) | đạt |
| Remote | `an address with spaces is refused` | refused | đạt |
| Remote | `add a server` | ok | đạt |
| Remote | `connect to a server that refuses SSH` | refused | đạt |
| Remote | `disconnect a connected server` | ok (stubbed service) | đạt |
| Remote | `New Project and Open Project can pick a server` | ok (stubbed service) | đạt |
| Remote | `a server's pages open the requested dialog` | ok | đạt |
| Remote | `the Where list starts with this computer` | ok | đạt |
| Remote | `remove asks first; refusing keeps it` | refused | đạt |
| Remote | `remove after confirming` | ok | đạt |
| Remote web | `claude: open the connect window, launch, close` | ok | đạt |
| Remote web | `agy: open the connect window, launch, close` | ok | đạt |
| Remote web | `codex: open the connect window, launch, close` | ok | đạt |
| Remote web | `saving an empty address is refused; Cancel closes` | refused | đạt |
| Remote web | `save an address` | ok | đạt |
| Remote web | `open it again from the header and the sidebar` | ok | đạt |
| Remote web | `install the hooks` | ok | đạt |
| Reviews | `parse without a file is refused` | refused | đạt |
| Reviews | `upload a review` | ok | đạt |
| Reviews | `open its matrix and parse again` | ok | đạt |
| Reviews | `export the rebuttal letter` | ok | đạt |
| Reviews | `Auto-Fix sends a revision request to the chat` | ok | đạt |
| Sessions | `provider tab Agy` | ok | đạt |
| Sessions | `provider tab Codex` | ok | đạt |
| Sessions | `provider tab Claude` | ok | đạt |
| Sessions | `on a phone the chat has room next to nothing: panes stack` | ok | đạt |
| Sessions | `filter by provider` | ok | đạt |
| Sessions | `only those with a commit` | ok | đạt |
| Sessions | `select a session, copy its handoff` | ok | đạt |
| Sessions | `view the commit diff` | ok | đạt |
| Sessions | `the palette compacts the selected session` | ok | đạt |
| Sessions | `sync sessions from the repository` | ok | đạt |
| Sessions | `hide and show the list` | ok | đạt |
| Sessions | `copy the MCP address for claude` | ok | đạt |
| Sessions | `copy the MCP address for agy` | ok | đạt |
| Sessions | `copy the MCP address for codex` | ok | đạt |
| Settings | `Accounts button and a click outside` | ok | đạt |
| Settings | `section accounts` | ok | đạt |
| Settings | `section paper` | ok | đạt |
| Settings | `section projects` | ok | đạt |
| Settings | `section remote` | ok | đạt |
| Settings | `section sync` | ok | đạt |
| Settings | `section agents` | ok | đạt |
| Settings | `section appearance` | ok | đạt |
| Settings | `section updates` | ok | đạt |
| Settings | `section info` | ok | đạt |
| Settings projects | `add without name and folder is refused` | refused | đạt |
| Settings projects | `add a folder that is not there is refused` | refused | đạt |
| Settings projects | `add a repository` | ok | đạt |
| Settings projects | `Open Project browses folders when no window can open` | ok | đạt |
| Settings projects | `walk into a folder and open a repository` | ok | đạt |
| Settings projects | `+ New Project from settings` | ok | đạt |
| Skills | `open the form and Cancel` | ok | đạt |
| Skills | `a skill without a name is refused` | refused | đạt |
| Skills | `create, save and delete a repository skill` | ok | đạt |
| Skills | `a core skill opens locked` | refused | đạt |
| Stale warning | `a newer worktree is announced; ✕ dismisses it` | ok | đạt |
| Stale warning | `view the difference` | ok | đạt |
| Stale warning | `the header pill leads to Git & Sync` | ok | đạt |
| Stale warning | `merge the newer version` | ok | đạt |
| Sync | `dry run reports without changing` | ok | đạt |
| Sync | `run the 3-way sync from the tab` | ok | đạt |
| Sync | `check parity` | ok | đạt |
| Sync | `Auto-sync settings link` | ok | đạt |
| Sync menu | `Sync3Way` | ok | đạt |
| Sync menu | `PullOverleaf` | ok | đạt |
| Sync menu | `PushOverleaf` | ok | đạt |
| Sync menu | `download the zip` | ok | đạt |
| Sync menu | `PullOverleaf with an expired sign-in says so` | refused | đạt |
| Sync menu | `PushOverleaf with an expired sign-in says so` | refused | đạt |
| SyncTeX | `the button shows the line in the PDF` | ok | đạt |
| SyncTeX | `Ctrl+Alt+J does the same` | ok | đạt |
| SyncTeX | `an unavailable synctex is explained` | refused | đạt |
| Terminal | `switch between processes and terminal` | ok | đạt |
| Terminal | `start shell` | ok | đạt |
| Terminal | `start claude` | ok | đạt |
| Terminal | `start agy` | ok | đạt |
| Terminal | `start codex` | ok | đạt |
| Terminal | `typing reaches the shell` | ok | đạt |
| Terminal | `/remote types the command` | ok | đạt |
| Terminal | `the fallback input (used without xterm) sends` | ok (stubbed service) | đạt |
| Terminal | `detach keeps the session; reattach` | ok | đạt |
| Terminal | `kill ends it` | ok | đạt |
| TikZ | `the editor finds the block and previews it` | ok | đạt |
| TikZ | `typing renders again after a pause` | ok | đạt |
| TikZ | `a palette snippet is added to the code` | ok | đạt |
| TikZ | `a broken block shows the LaTeX error` | refused | đạt |
| TikZ | `a new block starts from a template` | ok | đạt |
| TikZ | `Replace puts the edited block back into the document` | ok | đạt |
| TikZ | `an empty block is not inserted` | refused | đạt |
| TikZ | `the ✕ button closes the editor` | ok | đạt |
| Updates | `outside an RPM install the check is off` | refused | đạt |
| Updates | `checking without network reports it` | ok (stubbed service) | đạt |
| Updates | `copy the command (shown when an update exists)` | ok (stubbed service) | đạt |
| VS Code | `the card names the package and links to it` | ok | đạt |
| VS Code | `the open link is a vscode:// URL carrying this server` | ok | đạt |
| Words | `the button counts the prose` | ok | đạt |
| Worktrees | `refresh and preview a branch` | ok | đạt |
| Worktrees | `merge a branch` | ok | đạt |
| server | `no traceback in the server log` | ok | đạt |
