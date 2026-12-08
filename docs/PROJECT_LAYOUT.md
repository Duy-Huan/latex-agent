# Cấu trúc Chuẩn của Paper & Thesis Repository trong LeafGit

Tài liệu này quy định cây thư mục chuẩn cho mọi repository bài báo (`paper`) và luận văn (`thesis`) dùng với **LeafGit (`lgit`)**, giải thích rõ sự khác nhau giữa `.paper_materials/` và `others/`, tệp nào được đồng bộ lên GitHub hay Overleaf, toàn bộ quy tắc kiểm tra của `lgit repo check`, và các bước thiết lập sẵn sàng copy-paste.

LeafGit cung cấp hai lệnh chuẩn hóa và kiểm tra cấu trúc (kèm công cụ MCP tương ứng cho AI agent):

- `lgit repo init [PATH] [-p NAME] [--title T] [--type paper|thesis]` (MCP: `init_repo_layout(project, title, kind)`): chỉ tạo thêm tệp/thư mục còn thiếu theo chuẩn, **không bao giờ di chuyển, đổi tên hay ghi đè** tệp đã có. Truyền `--type` ngoài `paper`/`thesis` sẽ báo lỗi ngay cả khi repo đã có tệp `.tex`.
- `lgit repo check [PATH] [-p NAME] [--all] [--strict]` (MCP: `check_repo_layout(project)`): đối chiếu repo với cấu trúc chuẩn; trả về mã thoát `1` khi có `error` (và cả khi có `warning` nếu bật `--strict`). Dùng `lgit repo check --all` để kiểm tra mọi dự án đã đăng ký.

> **Quyền riêng tư (public / private):** Để repository GitHub ở chế độ công khai hay riêng tư là lựa chọn của bạn; nếu bài đang trong giai đoạn phản biện mù đôi (double-blind) hoặc có lưu nhận xét phản biện bảo mật trong `.paper_materials/reviews/`, bạn nên cân nhắc đặt chế độ private.

---

## 1. Cây thư mục chuẩn

Các nhãn trạng thái trong hai cây thư mục dưới đây:

- **`[BẮT BUỘC]`**: Thiếu sẽ làm hỏng đăng ký, biên dịch hoặc kiểm tra (`lgit register` / `lgit compile` / `lgit repo check` báo `error`).
- **`[LEAFGIT TỰ TẠO]`**: Do `lgit repo init` hoặc các lệnh LeafGit (`sync`, `materials`, `skills`, `review`, `nlm`, `remote`, `repo init-lfs`, TikZ MCP, Web UI) tự tạo/bổ sung.
- **`[QUY ƯỚC KHUYẾN NGHỊ]`**: Bố cục nên theo để gọn gàng và hợp chuẩn `lgit repo check`.

### 1.1. Bài báo khoa học (`--type paper`, mặc định)

```text
my-paper/
├── .git/                           # [BẮT BUỘC] Kho Git chuẩn hoặc tệp .git của worktree thật (không phải symlink)
├── .gitignore                      # [LEAFGIT TỰ TẠO] Chặn .leafgit/, /*.pdf ở gốc, tệp build LaTeX + ngoại lệ !others/ và !.paper_materials/
├── .gitattributes                  # [LEAFGIT TỰ TẠO] Quy tắc Git LFS cho .paper_materials/ và others/ (khi chạy `lgit repo init-lfs`)
├── .leafgit/                       # [LEAFGIT TỰ TẠO] Trạng thái đồng bộ cục bộ (KHÔNG commit, KHÔNG đẩy Overleaf)
│   └── sync_state.json             #   Hash SHA-256 gia tăng của lần đồng bộ Overleaf gần nhất
├── .claude/                        # [LEAFGIT TỰ TẠO] Khi chạy `lgit remote init-hooks` (chỉ GitHub, KHÔNG đẩy Overleaf)
│   ├── commands/leafgit-remote.md  #   Lệnh slash /leafgit-remote
│   └── settings.local.json         #   Hook Claude Code (UserPromptSubmit, Stop, PreCompact)
├── .paper_materials/               # [LEAFGIT TỰ TẠO] Nguyên liệu nghiên cứu & dữ liệu workflow AI (chỉ GitHub, KHÔNG đẩy Overleaf)
│   ├── 01_idea_summary.md          #   Ý tưởng & đóng góp chính (`lgit materials import -k idea`)
│   ├── 02_experimental_logs/       #   Kết quả CSV, JSON, log thực nghiệm cho PaperOrchestra (`-k experiment`)
│   ├── 03_latex_template/          #   Template gốc của hội nghị/tạp chí (`-k template`)
│   ├── 04_conference_guideline.md  #   Giới hạn trang, double-blind, quy định nộp bài (`-k guideline`)
│   ├── reviews/                    #   Nhận xét phản biện (`lgit review import`), *_matrix.json, rebuttal_response.{md,tex}
│   ├── orchestra_state.json        #   Trạng thái 5 bước PaperOrchestra & checkpoint rollback
│   ├── bib_knowledge.json          #   Cache metadata Semantic Scholar / Crossref (`lgit bib enrich`)
│   ├── notebooklm_*.{json,md}      #   Cấu hình, cache hỏi-đáp, nguồn & Studio Notes NotebookLM
│   ├── agent_sessions/             #   Lịch sử phiên AI, active_remotes.json, hooks, orca_pool.json (tự chặn Git)
│   └── chat_attachments/           #   Ảnh/tệp đính kèm trong khung chat Web UI
├── others/                         # [LEAFGIT TỰ TẠO] Dữ liệu/script/tài liệu khác của dự án (chỉ GitHub, KHÔNG đẩy Overleaf)
│   ├── data/                       #   `lgit repo init` tạo sẵn; dữ liệu thô, bảng tính, xuất kết quả
│   ├── scripts/                    #   [QUY ƯỚC KHUYẾN NGHỊ] Mã nguồn vẽ hình, xử lý số liệu, notebook (.py, .ipynb, .sh, .m)
│   └── <muc-dich>/                 #   [QUY ƯỚC KHUYẾN NGHỊ] Tổ chức tự do theo mục đích (slides/, notes/, drafts/, ...)
├── skills/                         # [LEAFGIT TỰ TẠO] 9 core skill mặc định (`lgit repo init` / `lgit skills init`) + custom skill
├── main.tex                        # [BẮT BUỘC] Tệp LaTeX chính (\documentclass{article}); chỉ giữ preamble & nạp sections/
├── refs.bib                        # [LEAFGIT TỰ TẠO] Cơ sở dữ liệu BibTeX đặt ở thư mục gốc (mặc định của `lgit bib` & `lgit nlm`)
├── sections/                       # [LEAFGIT TỰ TẠO] Mỗi mục một tệp .tex, nạp bằng \input{sections/<tên>}
│   ├── abstract.tex                #   \begin{abstract}...\end{abstract}
│   ├── introduction.tex            #   \section{Introduction}
│   ├── related_work.tex            #   \section{Related Work}
│   ├── methodology.tex             #   \section{Methodology}
│   ├── experiments.tex             #   \section{Experiments}
│   └── conclusion.tex              #   \section{Conclusion}
├── images/                         # [LEAFGIT TỰ TẠO] TẤT CẢ hình vẽ (.png, .jpg, .pdf, .eps, .svg) & TikZ độc lập (<tên>.tex -> <tên>.pdf)
├── tables/                         # [QUY ƯỚC KHUYẾN NGHỊ] Bảng LaTeX tách riêng (\input{tables/...})
├── appendices/                     # [QUY ƯỚC KHUYẾN NGHỊ] Phụ lục LaTeX tách riêng
├── styles/                         # [QUY ƯỚC KHUYẾN NGHỊ] Tệp .cls, .sty, .bst tùy biến (hoặc đặt ở gốc theo yêu cầu template)
├── AGENT.md / AGENTS.md / CLAUDE.md# [QUY ƯỚC KHUYẾN NGHỊ] Hướng dẫn cho AI agent (chỉ GitHub, KHÔNG đẩy Overleaf)
├── README.md                       # [QUY ƯỚC KHUYẾN NGHỊ] Mô tả repo cho GitHub
└── LICENSE                         # [QUY ƯỚC KHUYẾN NGHỊ] Giấy phép cho GitHub
```

Cách `main.tex` của bài báo nạp các mục (do `lgit repo init` tạo ra):

```latex
\documentclass{article}
\usepackage[utf8]{inputenc}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{hyperref}

\title{Ten Bai Bao}
\author{}

\begin{document}
\maketitle

\input{sections/abstract}
\input{sections/introduction}
\input{sections/related_work}
\input{sections/methodology}
\input{sections/experiments}
\input{sections/conclusion}

\bibliographystyle{plain}
\bibliography{refs}
\end{document}
```

### 1.2. Luận văn / Chuyên khảo (`--type thesis`)

Các thư mục hệ thống của LeafGit (`.git/`, `.gitignore`, `.gitattributes`, `.leafgit/`, `.claude/`, `.paper_materials/`, `others/`, `skills/`, `images/`, `refs.bib`) giống hệt bài báo; phần nội dung thay `sections/` bằng `frontmatter/` và `chapters/`:

```text
my-thesis/
├── .git/                           # [BẮT BUỘC] Kho Git chuẩn hoặc worktree thật
├── .gitignore                      # [LEAFGIT TỰ TẠO] Chuẩn GITIGNORE_LINES
├── .leafgit/                       # [LEAFGIT TỰ TẠO] Trạng thái đồng bộ cục bộ
├── .paper_materials/               # [LEAFGIT TỰ TẠO] Nguyên liệu nghiên cứu, phản biện, phiên AI (chỉ GitHub)
├── others/                         # [LEAFGIT TỰ TẠO] Dữ liệu, script, slide bảo vệ, tài liệu khác (chỉ GitHub)
│   └── data/
├── skills/                         # [LEAFGIT TỰ TẠO] Gồm thesis_monograph.md, tikz_diagram.md, ... (chỉ GitHub)
├── main.tex                        # [BẮT BUỘC] \documentclass[12pt,a4paper]{report}; nạp frontmatter/ và chapters/
├── refs.bib                        # [LEAFGIT TỰ TẠO] Cơ sở dữ liệu BibTeX ở thư mục gốc
├── frontmatter/                    # [LEAFGIT TỰ TẠO] Phần mở đầu luận văn
│   └── abstract.tex                #   \begin{abstract}...\end{abstract} (nạp bằng \input)
├── chapters/                       # [LEAFGIT TỰ TẠO] Mỗi chương một tệp .tex (nạp bằng \include)
│   ├── introduction.tex            #   \chapter{Introduction}
│   ├── related_work.tex            #   \chapter{Related Work}
│   ├── methodology.tex             #   \chapter{Methodology}
│   ├── results.tex                 #   \chapter{Results}
│   └── conclusion.tex              #   \chapter{Conclusion}
├── images/                         # [LEAFGIT TỰ TẠO] TẤT CẢ hình vẽ & sơ đồ TikZ (KHÔNG dùng figures/)
├── tables/                         # [QUY ƯỚC KHUYẾN NGHỊ] Bảng LaTeX tách riêng
├── appendices/                     # [QUY ƯỚC KHUYẾN NGHỊ] Phụ lục luận văn
└── README.md                       # [QUY ƯỚC KHUYẾN NGHỊ] Mô tả repo cho GitHub
```

Cách `main.tex` của luận văn nạp phần mở đầu và các chương (do `lgit repo init --type thesis` tạo ra):

```latex
\documentclass[12pt,a4paper]{report}
\usepackage[utf8]{inputenc}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{hyperref}

\title{Ten Luan Van}
\author{}

\begin{document}
\maketitle
\input{frontmatter/abstract}
\tableofcontents

\include{chapters/introduction}
\include{chapters/related_work}
\include{chapters/methodology}
\include{chapters/results}
\include{chapters/conclusion}

\bibliographystyle{plain}
\bibliography{refs}
\end{document}
```

### 1.3. Phân biệt `.paper_materials/` và `others/<muc-dich>/`

Cả hai thư mục đều **chỉ lưu trên GitHub, không bao giờ đẩy lên Overleaf** và được giữ nguyên khi `PaperOrchestra` thực hiện rollback Git. Điểm khác nhau là **ai đọc chúng**:

| Thư mục | Dành cho ai? | Nên đặt gì vào đây? |
|---|---|---|
| **`.paper_materials/`** | **PaperOrchestra & các AI agent** đọc tự động qua `orchestra_get_materials()`, `lgit materials`, `lgit review` | Đúng các đầu vào có cấu trúc cố định: `01_idea_summary.md`, `02_experimental_logs/`, `03_latex_template/`, `04_conference_guideline.md`, `reviews/` (và trạng thái tự sinh như `agent_sessions/`, `orchestra_state.json`, `bib_knowledge.json`, `notebooklm_*`) |
| **`others/<muc-dich>/`** | **Tất cả mọi thứ khác của dự án** (tự do tổ chức thư mục con theo mục đích) | Dữ liệu thô (`others/data/`), script phân tích/vẽ đồ thị (`others/scripts/`), Jupyter notebook, tệp Word/PowerPoint/Excel, bộ slide báo cáo, kho lưu trữ `.zip`/`.tar.gz`, ghi chú cá nhân — bất cứ thứ gì cần lưu kèm bài trên GitHub nhưng không phải nguồn LaTeX của Overleaf |

> **Lưu ý:** Không bao giờ dùng `\input`, `\include`, `\bibliography`, `\addbibresource` hoặc `\includegraphics` trỏ vào tệp trong `others/` vì Overleaf không nhận `others/` (`lgit repo check` sẽ báo `error`). Nếu một hình vẽ được sinh ra từ script trong `others/scripts/`, hãy xuất tệp ảnh kết quả vào `images/`.

### 1.4. Cách thêm mục (section) hoặc chương (chapter) mới

- **Bài báo (`paper`):** tạo tệp `sections/ablation.tex` (tên không dấu, không khoảng trắng) bắt đầu bằng `\section{Ablation Study}`, thêm dòng `\input{sections/ablation}` vào `main.tex`, rồi chạy `lgit repo check`.
- **Luận văn (`thesis`):** tạo tệp `chapters/discussion.tex` bắt đầu bằng `\chapter{Discussion}`, thêm dòng `\include{chapters/discussion}` vào `main.tex`, rồi chạy `lgit repo check`.
- Không viết `\section{...}` hay `\chapter{...}` trực tiếp trong `main.tex` (xem quy tắc cảnh báo ở mục 3).

---

## 2. Bảng đồng bộ GitHub / Overleaf

Bảng dưới đây đối chiếu trực tiếp với `_is_private()`, `is_ignored_path()`, `is_local_only()`, `referenced_pdfs()`, `withheld_files()` trong `leafgit/overleaf_wrapper.py` và `compute_file_hashes()`, `mirror_pull()`, `mirror_push()`, `sync_bidirectional()` trong `leafgit/sync_engine.py`.

| Loại tệp / thư mục (ví dụ) | Lên GitHub? | Lên Overleaf? | `sync` / `mirror` có thể xóa? |
|---|---|---|---|
| **Mã nguồn LaTeX & BibTeX** (`main.tex`, `refs.bib`, `sections/*.tex`, `frontmatter/*.tex`, `chapters/*.tex`, `tables/*.tex`, `appendices/*.tex`, `styles/*.sty`, `*.cls`, `*.bst`, `images/*.tex`) | **Có** | **Có** (gửi dạng text doc) | **Có** — đồng bộ xóa 2 chiều giữa bản cục bộ và Overleaf |
| **Ảnh không phải PDF** (`images/*.png`, `*.jpg`, `*.eps`, `*.svg`) | **Có** | **Có** (tải lên dạng binary) | **Có** — tương tự mã nguồn LaTeX |
| **Hình PDF được nhúng bằng `\includegraphics`** (`images/fig_arch.pdf`) | **Có** (`.gitignore` chỉ chặn `/*.pdf` ở gốc) | **Có** (ngoại lệ `referenced_pdfs()`, kể cả khi nằm trong `.gitignore`) | **Không tự xóa** — cả `pull` mirror lẫn `push`/`sync` đều bỏ qua đuôi `.pdf` khi xóa; nếu bỏ hình, cần xóa thủ công trên Overleaf |
| **Hình PDF chưa được `\includegraphics`** (`images/unused.pdf`) | **Có** | **Không** (`is_ignored_path=True` và không nằm trong `referenced_pdfs()`) | **Không** |
| **PDF biên dịch ở gốc** (`main.pdf`) | **Không** (chặn bởi `/*.pdf`) | **Không** (`is_ignored_path=True`) | **Không** |
| **Sản phẩm build LaTeX** (`*.aux`, `*.bbl`, `*.blg`, `*.fdb_latexmk`, `*.fls`, `*.log`, `*.out`, `*.synctex.gz`, `*.toc`, `*.lof`, `*.lot`, `*.nav`, `*.snm`) | **Không** (chặn bởi `.gitignore`, trừ các tệp bên trong `others/` và `.paper_materials/`) | **Không** (`is_ignored_path=True`) | **Không** |
| **Mọi tệp khác bị Git bỏ qua (`.gitignore`)** (vd. `*.bcf`, `*.run.xml`, tệp nháp đã ghi vào `.gitignore`) | **Không** | **Không** (chặn bởi `withheld_files()`, **trừ** hình PDF được `\includegraphics`) | **Không** — được giữ nguyên khi `pull` và không bị xóa trên Overleaf khi `push`/`sync` |
| **`others/`** (`DATA_DIR`, vd. `others/data/`, `others/scripts/`) | **Có** (trừ tệp bị Git bỏ qua) | **Không** (`_is_private=True`, `is_local_only=True`) | **Không** |
| **`.paper_materials/`, `skills/`, `.claude/`** | **Có** (trừ tệp bị Git bỏ qua như `orca_pool.json`) | **Không** (`IGNORED_DIRS`, `_is_private=True`) | **Không** |
| **`AGENT.md`, `AGENTS.md`, `CLAUDE.md`** ở thư mục gốc (`AGENT_NOTES`) | **Có** | **Không** (`_is_private=True`, `is_local_only=True`) | **Không** |
| **`README.md`, `LICENSE`** | **Có** | **Có** (nếu không bị `.gitignore`) | **Cục bộ: Không** (`is_local_only=True`). **Overleaf: Có**, nếu xóa cục bộ |
| **Trạng thái cục bộ & môi trường** (`.git/`, `.leafgit/`, `.venv/`, `__pycache__/`, `node_modules/`) | **Không** | **Không** (`IGNORED_DIRS`) | **Không** |
| **Tệp văn bản (`TEXT_SUFFIXES`) vượt 2 MB** (`> 2,097,152` ký tự) | **Có** (nếu không nằm trong `.gitignore`) | **Không** (bỏ qua, báo `too_large` & `lgit repo check` báo `error`) | **Cục bộ: Không** (`mirror_pull` giữ lại tệp quá lớn) |

**Tóm tắt 3 quy tắc cốt lõi:**

1. **Tệp bị Git bỏ qua (`.gitignore`) không bao giờ lên Overleaf**, ngoại lệ duy nhất là **hình PDF được nhúng bằng `\includegraphics`** trong mã nguồn LaTeX (`referenced_pdfs()`).
2. **`others/`, `.paper_materials/`, `skills/`, `.claude/`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md` không bao giờ lên Overleaf** — và tất cả chúng (trừ những tệp bị `.gitignore`) đều lên **GitHub**.
3. **`lgit pull` mặc định tạo auto-backup Git** trước khi mirror từ Overleaf (trừ khi truyền `--no-backup`), nên thay đổi cục bộ đã lưu trong Git không bị mất vĩnh viễn.

---

## 3. Quy tắc cấu trúc & toàn bộ luật của `lgit repo check`

### 3.1. Vị trí thư mục và tên dự án (`lgit register`)

Khi dùng gói RPM/container (`packaging/leafgit_host.py`), `lgit register` kiểm tra cứng các điều kiện sau trước khi mount thư mục vào container:

- **Vị trí gốc:** phải nằm *bên trong* `$HOME` hoặc `/mnt` (không đăng ký trực tiếp chính `$HOME` hay `/mnt`).
- **Đường dẫn sạch:** toàn bộ đường dẫn tuyệt đối chỉ được gồm chữ cái, chữ số và `.`, `_`, `/`, `+`, `@`, `=`, `-` — **không khoảng trắng, không ký tự đặc biệt**.
- **Không nằm trong thư mục ẩn:** không đoạn nào trong đường dẫn tương đối tính từ `$HOME` hoặc `/mnt` được bắt đầu bằng dấu `.`.
- **Hệ thống tệp (khi máy bật SELinux):** phải nằm trên `btrfs`, `ext2`, `ext3`, `ext4`, hoặc `xfs` (không hỗ trợ NTFS/exFAT/rclone/NFS không nhãn SELinux).
- **Kho Git hợp lệ:** phải có thư mục `.git/` hoặc là Git worktree thật (tệp `.git` dạng `gitdir:` trỏ tới `<repo_goc>/.git/worktrees/<ten>`, đồng thời `<repo_goc>` cũng phải đạt các quy tắc vị trí và filesystem trên). `.git` **không được là symlink**.
- **Tên dự án (`--name`):** khớp `^[A-Za-z0-9_][A-Za-z0-9._-]{0,63}$` (tối đa 64 ký tự).
- **Overleaf ID (`--overleaf-id`):** `local_only` hoặc chuỗi chữ cái ASCII và chữ số (`^[A-Za-z0-9]{1,64}$`).

### 3.2. Tệp chính, engine biên dịch, hình vẽ, BibTeX, tệp lớn & bảo mật

- **Tệp chính & engine (`leafgit/compiler.py`):** mặc định `main.tex` và `pdflatex` (hỗ trợ `pdflatex`, `xelatex`, `lualatex`, `latexmk`). Khi dùng `pdflatex`/`xelatex`/`lualatex` và repo có `\bibliography{` hoặc `\addbibresource{`, LeafGit tự chạy `latexmk -norc` để biên dịch đủ vòng BibTeX/Biber mà không thực thi `.latexmkrc`. Web UI và MCP cấm ghi `.latexmkrc`/`latexmkrc` vì `latexmk` chạy chúng như mã Perl.
- **Tài liệu tham khảo:** đặt trong `refs.bib` ngay tại thư mục gốc. Mọi lệnh `lgit bib *`, Web UI, MCP mặc định dùng `refs.bib`; `lgit nlm sync` quét `*.bib` ở thư mục gốc và ghi URL kéo từ NotebookLM vào `refs.bib`.
- **Hình vẽ:** mọi hình (`.png`, `.jpg`, `.jpeg`, `.pdf`, `.eps`, `.svg`) và mã nguồn TikZ độc lập (`images/<ten>.tex` -> `images/<ten>.pdf`) đều đặt trong **`images/`** (không dùng `figures/`).
- **Giới hạn 2 MB của Overleaf:** mọi tệp văn bản thuộc `TEXT_SUFFIXES` (`.tex`, `.bib`, `.bst`, `.cls`, `.sty`, `.txt`, `.md`, `.csv`, `.json`, `.yaml`, `.yml`, `.tikz`) nằm ngoài `others/` và `IGNORED_DIRS` nếu vượt `2,097,152` ký tự (~2 MB) sẽ bị Overleaf từ chối và không bao giờ được đẩy lên. Hãy chuyển dữ liệu/log lớn sang `others/` hoặc `.paper_materials/02_experimental_logs/`.
- **Tệp lớn trên GitHub (50 MB / 100 MB & Git LFS):** GitHub cảnh báo tệp > 50 MB và từ chối push tệp > 100 MB nếu không dùng Git LFS. Chạy **`lgit repo init-lfs`** để cấu hình `.gitattributes` cho các tệp nhị phân/dữ liệu trong `.paper_materials/` (`pdf`, `png`, `webp`, `csv`) và `others/` (`bin`, `csv`, `gz`, `h5`, `mat`, `npy`, `npz`, `parquet`, `pdf`, `pkl`, `png`, `tar`, `zip`).
- **Không lưu bí mật/cookie trong repo:** không lưu `.env`, `.env.*`, `.git-credentials`, `git-credentials`, `credentials.json`, `cookies.*`, `session.json`, `storage_state.json`, khóa riêng (`id_rsa`, `id_ed25519`, `*.pem`, `*.key`, `*.p12`) vào repo. Phiên đăng nhập GitHub (`gh`), Overleaf và NotebookLM được lưu ngoài repo trong `~/.config/leafgit/` (`0600`) và `~/.config/overleaf-cli/`. (Tệp cấu hình Orca `.paper_materials/agent_sessions/orca_pool.json` tự được đặt quyền `0600` và chặn bởi `.paper_materials/agent_sessions/.gitignore`.)

### 3.3. Toàn bộ quy tắc của `lgit repo check` (`leafgit/repo_layout.py`)

Trước khi chạy các quy tắc dưới đây, nếu thư mục không có `.git` ở gốc (hoặc container chưa thấy repo), lệnh báo `error` (`<path> is not the top folder of a Git repository that LeafGit can see. Run git init, then lgit register.`) và thoát với mã `1`.

| # | Quy tắc kiểm tra | Mức độ | Vì sao quan trọng | Cách khắc phục |
|---|---|---|---|---|
| 1 | Thiếu tệp chính (`main.tex` hoặc `main_tex` đã cấu hình) | `error` | Không thể biên dịch bằng `lgit compile` hay Web IDE | Chạy `lgit repo init` (repo mới) hoặc tạo `main.tex` / cấu hình đúng `--main-tex` |
| 2 | Tệp chính không chứa `\documentclass` | `error` | LaTeX không thể biên dịch tệp chính không có lớp tài liệu | Bổ sung `\documentclass{...}` vào đầu `main.tex`, hoặc trỏ `--main-tex` tới đúng tệp gốc |
| 3 | Phát hiện tệp bí mật (`.env`, `.env.*`, `.git-credentials`, `git-credentials`, `credentials.json`, `session.json`, `storage_state.json`, `cookies.{txt,json,sqlite}`, `id_rsa`, `id_ed25519`, `*.pem`, `*.key`, `*.p12`) trong các tệp tracked/untracked không bị ignore — kiểm tra **cả bên trong `others/` và `IGNORED_DIRS`** | `error` | Nguy cơ rò rỉ khóa/cookie lên GitHub hoặc Overleaf | Xóa khỏi repo (`rm` / `git rm --cached`), thu hồi và tạo lại phiên/khóa nếu đã từng push |
| 4 | Tệp văn bản (`TEXT_SUFFIXES`, ngoài `others/` và `IGNORED_DIRS`) dài hơn `2,097,152` ký tự (~2 MB) | `error` | Overleaf từ chối tài liệu > 2 MB (có thể để lại tệp rỗng), nên LeafGit không đẩy tệp này | Tách tệp `.tex`/`.csv`/`.json` lớn, hoặc chuyển dữ liệu/log sang `others/` hay `.paper_materials/` |
| 5 | Tệp không dùng Git LFS (`filter=lfs`) có kích thước **> 100 MB** | `error` | GitHub từ chối push tệp vượt 100 MB | Chạy `lgit repo init-lfs` (hoặc thêm quy tắc LFS vào `.gitattributes`), rồi commit lại |
| 6 | Tệp không dùng Git LFS có kích thước **> 50 MB và ≤ 100 MB** | `warning` | GitHub cảnh báo tệp vượt 50 MB và làm phình lịch sử Git | Chạy `lgit repo init-lfs` để quản lý tệp lớn bằng Git LFS |
| 7 | `\input`, `\include`, `\bibliography`, `\addbibresource` hoặc `\includegraphics` trỏ vào tệp bên trong `others/` | `error` | `others/` không bao giờ được đẩy lên Overleaf nên bản biên dịch trên Overleaf sẽ hỏng | Chuyển hình sang `images/` hoặc chuyển tệp `.tex`/`.bib` sang đúng thư mục nguồn LaTeX |
| 8 | `\input{...}` hoặc `\include{...}` trong tệp `.tex` trỏ tới tệp không tồn tại (bỏ qua comment `%` và macro chứa `\`/`#`) | `error` | Biên dịch LaTeX chắc chắn thất bại | Tạo tệp bị thiếu hoặc sửa lại đường dẫn trong `\input`/`\include` |
| 9 | `\bibliography{...}` hoặc `\addbibresource{...}` trỏ tới tệp `.bib` không tồn tại | `error` | Mọi trích dẫn đều không phân giải được | Tạo `refs.bib` (hoặc chạy `lgit repo init`) hay sửa tên trong lệnh bibliography |
| 10 | Thiếu `refs.bib` ở thư mục gốc | `warning` | Các lệnh `lgit bib *`, Web UI và `lgit nlm sync` mặc định tìm `refs.bib` ở gốc | Chạy `lgit repo init` hoặc đổi tên/gộp tệp `.bib` về `refs.bib` |
| 11 | `.gitignore` thiếu bất kỳ mục nào trong `.leafgit/`, `*.aux`, `*.log` | `warning` | Dễ commit nhầm trạng thái đồng bộ cục bộ và tệp tạm biên dịch | Chạy `lgit repo init` để bổ sung đầy đủ `GITIGNORE_LINES` |
| 12 | Tệp dữ liệu nằm trong `others/` hoặc `.paper_materials/` đang bị `.gitignore` chặn (bỏ qua thư mục con ẩn bắt đầu bằng `.` và `__pycache__/`) | `warning` | Tệp bị Git bỏ qua sẽ không bao giờ lên GitHub (vd. log `.log`/`.out` khi `.gitignore` thiếu quy tắc ngoại lệ `!others/...`) | Chạy `lgit repo init` để bổ sung dòng ngoại lệ `!others/**/*.<ext>` / `!.paper_materials/**/*.<ext>`, hoặc chỉnh `.gitignore` |
| 13 | Tệp dữ liệu/script nằm rời ở thư mục gốc (`.csv`, `.tsv`, `.dat`, `.json`, `.xlsx`, `.xls`, `.docx`, `.pptx`, `.zip`, `.tar`, `.gz`, `.py`, `.ipynb`, `.m`, `.r`, `.sh`, `.mat`, `.npy`, `.npz`, `.pkl`, `.h5`, `.parquet`) | `warning` | Dữ liệu/script đặt ở gốc sẽ bị đẩy lên Overleaf và làm rối mã nguồn LaTeX | Di chuyển vào `others/` (vd. `others/data/`, `others/scripts/`) |
| 14 | Thư mục cấp 1 ngoài danh sách chuẩn (`sections`, `chapters`, `frontmatter`, `appendices`, `tables`, `images`, `others`) và không chứa tệp nguồn LaTeX nào (`.tex`, `.bib`, `.cls`, `.sty`, `.bst`) | `warning` | Thư mục dữ liệu/ảnh đặt sai chỗ sẽ bị đồng bộ lên Overleaf hoặc lệch chuẩn | Di chuyển vào `others/` (nếu là dữ liệu/script) hoặc `images/` (nếu là hình vẽ) |
| 15 | Sản phẩm biên dịch đã bị commit vào Git (`*.aux`, `*.bbl`, `*.log`, `*.out`, `*.toc`, `*.lof`, `*.lot`, `*.blg`, `*.fls`, `*.fdb_latexmk`, `*.synctex.gz`, `*.nav`, `*.snm`) | `warning` | Làm rác lịch sử Git và gây xung đột merge liên tục giữa các máy | Chạy `git rm --cached <tệp>` và đảm bảo có trong `.gitignore` |
| 16 | Có `.latexmkrc` hoặc `latexmkrc` trong repo | `warning` | `latexmk` thực thi tệp này như mã Perl; Web UI & MCP khóa không cho sửa | Xóa nếu không thật sự cần; lưu ý engine mặc định chạy `latexmk -norc` |
| 17 | Tên tệp/thư mục (ngoài `others/` và `IGNORED_DIRS`) chứa khoảng trắng, dấu tiếng Việt hoặc ký tự ngoài `[A-Za-z0-9._/+-]` | `warning` | Dễ lỗi `\includegraphics`, `synctex`, shell script và đồng bộ đa nền tảng | Đổi tên bằng `git mv` sang chữ không dấu, số, `.`, `_`, `-` |
| 18 | Tệp `.tex` khác ngoài `main_tex` nằm thẳng ở thư mục gốc | `warning` | Làm rối thư mục gốc, khó quản lý nhiều mục/chương và dễ nhầm tệp chính | Di chuyển bằng `git mv` vào `sections/` (bài báo), `chapters/` (luận văn) hoặc `images/` (nếu là hình TikZ), rồi cập nhật `main.tex` |
| 19 | Tệp hình (`.png`, `.jpg`, `.jpeg`, `.pdf`, `.eps`, `.svg`) nằm thẳng ở thư mục gốc (trừ `<main_stem>.pdf`) | `warning` | Hình rời ở gốc dễ lẫn với tệp build và bị `/*.pdf` trong `.gitignore` chặn | Di chuyển vào `images/` và cập nhật `\includegraphics{images/...}` |
| 20 | `main.tex` chứa trực tiếp `\section`, `\section*`, `\chapter` hoặc `\chapter*` (đã bỏ comment `%`) | `warning` | Mất cấu trúc module, gây xung đột khi nhiều người/agent cùng sửa các phần khác nhau | Tách từng mục sang `sections/<ten>.tex` (hoặc từng chương sang `chapters/<ten>.tex`) và nạp bằng `\input`/`\include` |
| 21 | `\includegraphics` / `\includegraphics*` trỏ tới hình không tìm thấy trong repo (tìm theo `\graphicspath`, thư mục gốc và thư mục tệp `.tex`) | `warning` | Có thể lỗi biên dịch nếu không phải hình có sẵn của gói TeX (như `example-image`) | Đặt hình vào `images/` hoặc sửa đúng đường dẫn; với hình TikZ, biên dịch `images/<ten>.tex` ra `.pdf` |

---

## 4. Hướng dẫn thiết lập (Copy-Paste)

### Tệp `.gitignore` chuẩn (`GITIGNORE_LINES`)

Đây là nội dung chính xác mà `lgit repo init` tự tạo hoặc bổ sung vào `.gitignore` — chặn tệp tạm biên dịch ở mã nguồn LaTeX nhưng **bỏ chặn (`!`)** bên trong `others/` và `.paper_materials/` để log huấn luyện/output thực nghiệm vẫn được commit lên GitHub:

```gitignore
.leafgit/
/*.pdf
*.aux
*.bbl
*.log
*.out
*.toc
*.lof
*.lot
*.blg
*.fls
*.fdb_latexmk
*.synctex.gz
*.nav
*.snm
!others/**/*.aux
!others/**/*.bbl
!others/**/*.log
!others/**/*.out
!others/**/*.toc
!others/**/*.lof
!others/**/*.lot
!others/**/*.blg
!others/**/*.fls
!others/**/*.fdb_latexmk
!others/**/*.synctex.gz
!others/**/*.nav
!others/**/*.snm
!.paper_materials/**/*.aux
!.paper_materials/**/*.bbl
!.paper_materials/**/*.log
!.paper_materials/**/*.out
!.paper_materials/**/*.toc
!.paper_materials/**/*.lof
!.paper_materials/**/*.lot
!.paper_materials/**/*.blg
!.paper_materials/**/*.fls
!.paper_materials/**/*.fdb_latexmk
!.paper_materials/**/*.synctex.gz
!.paper_materials/**/*.nav
!.paper_materials/**/*.snm
```

> **Lưu ý:** Dòng `/*.pdf` chỉ bỏ qua PDF ở **thư mục gốc** (như `main.pdf`) để hình `images/*.pdf` vẫn được commit vào Git. Nếu bạn dùng `biblatex`/`biber` hoặc `beamer` sinh thêm `*.bcf`, `*.run.xml`, `*.xdv`, `*.vrb`, chỉ cần thêm vào `.gitignore` — vì tệp bị Git bỏ qua cũng không được đẩy lên Overleaf.

### (a) Tạo repo mới (bản cài RPM)

Thứ tự chuẩn cho bài báo mới:

```bash
mkdir -p ~/papers/my-paper && cd ~/papers/my-paper
git init -b main
lgit register . --name my-paper --overleaf-id <OVERLEAF_ID>
lgit repo init --title "My Paper Title"
lgit repo check
```

Với **luận văn mới**, chỉ cần thêm `--type thesis` ở bước `repo init`:

```bash
mkdir -p ~/papers/my-thesis && cd ~/papers/my-thesis
git init -b main
lgit register . --name my-thesis --overleaf-id <OVERLEAF_ID>
lgit repo init --type thesis --title "My Thesis Title"
lgit repo check --strict
```

Sau khi `lgit repo check` báo `matches the standard layout`, tạo commit đầu tiên và (tùy chọn) đẩy lên GitHub / bật Git LFS:

```bash
git add .
git commit -m "chore: initialize standard paper layout"
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main

# Tùy chọn: bật Git LFS cho tệp lớn trong .paper_materials/ và others/
lgit repo init-lfs
# Tùy chọn: nhập nguyên liệu ban đầu và cài hook /leafgit-remote
lgit materials import /duong-dan/idea.md --kind idea
lgit remote init-hooks --url http://127.0.0.1:8080
```

*(Ghi chú: nếu chưa có dự án Overleaf ngay lúc đầu, có thể bỏ `--overleaf-id` khi `lgit register` — dự án sẽ mang ID `local_only`. Nếu cài LeafGit trực tiếp bằng Python thay vì bản RPM, thay bước `lgit register` bằng `lgit project add my-paper . --overleaf-id <OVERLEAF_ID> --main-tex main.tex --engine pdflatex`.)*

### (b) Chuẩn hóa repo cũ đang lộn xộn

```bash
cd ~/papers/existing-paper
# 1. Đảm bảo là Git repo (bỏ qua nếu đã có .git/) và đăng ký với LeafGit
git init -b main   # chỉ chạy nếu chưa phải repo Git
lgit register . --name existing-paper --overleaf-id <OVERLEAF_ID>

# 2. Xem toàn bộ lỗi & cảnh báo hiện có
lgit repo check

# 3. Bổ sung phần thiếu (.gitignore, refs.bib, images/, others/data/, .paper_materials/, skills/)
#    KHÔNG ghi đè main.tex hay tệp đã tồn tại
lgit repo init
```

Tiếp theo, xử lý từng nhóm vấn đề `lgit repo check` báo:

```bash
# Gỡ sản phẩm build đã lỡ commit vào Git (không xóa tệp gốc trên đĩa)
git rm --cached --ignore-unmatch *.aux *.bbl *.blg *.fdb_latexmk *.fls *.log *.out *.synctex.gz *.toc *.lof *.lot *.nav *.snm main.pdf

# Di chuyển tệp .tex mục/chương, hình và dữ liệu/script vào đúng thư mục
mkdir -p sections images others/scripts
git mv intro.tex sections/introduction.tex
git mv fig1.pdf images/fig1.pdf
git mv plot.py others/scripts/plot.py

# Nếu có tệp > 50 MB / 100 MB, bật Git LFS
lgit repo init-lfs

# Kiểm tra lại cho đến khi sạch lỗi/cảnh báo
lgit repo check --strict

# Xem trước đồng bộ Overleaf rồi mới đồng bộ thật
lgit sync --dry-run
lgit sync
```

### (c) Clone repo sang máy thứ hai

**Trên máy cài bản RPM (container):** clone trên host rồi chạy `lgit register` để gắn volume cho container:

```bash
mkdir -p ~/papers
git clone https://github.com/<user>/<repo>.git ~/papers/my-paper
cd ~/papers/my-paper
lgit register . --name my-paper --overleaf-id <OVERLEAF_ID>
lgit config --device laptop --role secondary   # tùy chọn: đặt tên máy & vai trò máy phụ
lgit repo check
```

**Trên môi trường cài trực tiếp Python/CLI (không qua container wrapper):** dùng một lệnh duy nhất để clone, đăng ký vào registry và nạp lại lịch sử phiên AI từ `.paper_materials/agent_sessions/records/`:

```bash
lgit bootstrap https://github.com/<user>/<repo>.git --dir ~/papers/my-paper --name my-paper --overleaf-id <OVERLEAF_ID>
lgit repo check -p my-paper
```

### Kiểm tra nhiều dự án cùng lúc

```bash
lgit ps                         # xem trạng thái tất cả dự án (ok|missing|no git, branch, changes, Overleaf)
lgit ps --json                  # đầu ra JSON cho script / AI agent (sau đó truyền -p <name>)
lgit repo check --all           # kiểm tra tất cả repo đã đăng ký (lỗi -> exit code 1)
lgit repo check --all --strict  # coi cả warning là lỗi (phù hợp chạy trước khi nộp bài/CI)
```

---

## 5. Checklist nhanh trước khi đồng bộ / nộp bài

- [ ] Đường dẫn repo nằm trong `$HOME` hoặc `/mnt`, không dấu cách, không thư mục ẩn, trên `btrfs`/`ext2`/`ext3`/`ext4`/`xfs` (nếu bật SELinux).
- [ ] Đã đăng ký bằng `lgit register` và `lgit repo check --strict` báo `matches the standard layout` (hoặc `lgit repo check --all` cho nhiều bài).
- [ ] `main.tex` chỉ giữ preamble và `\input{sections/...}` (bài báo) hoặc `\input{frontmatter/abstract}` + `\include{chapters/...}` (luận văn); mọi tài liệu tham khảo nằm trong `refs.bib`.
- [ ] Tất cả hình vẽ (kể cả TikZ `.tex` và `.pdf` đã biên dịch) nằm trong `images/` và được tham chiếu bằng `\includegraphics` trong `.tex`; không có tệp `.tex` nào import từ `others/`.
- [ ] Nguyên liệu PaperOrchestra/phản biện nằm trong `.paper_materials/`; dữ liệu, script, notebook khác nằm trong `others/<muc-dich>/` và không bị `.gitignore` bỏ sót khỏi GitHub.
- [ ] Các tệp lớn (>50 MB / 100 MB) đã được quản lý bằng Git LFS (`lgit repo init-lfs`).
- [ ] Không có tệp bí mật, token, cookie (`.env`, `cookies.*`, `*.pem`, `*.key`, ...) trong repo.
- [ ] Không có tệp văn bản nguồn nào vượt quá 2 MB (`2,097,152` ký tự).
- [ ] Đã kiểm tra trích dẫn và biên dịch sạch: `lgit bib verify` và `lgit compile`.
