"""Unified GitHub & Overleaf credentials manager with 0600 local storage and zero-friction sync."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import quote

from leafgit.fsutil import atomic_write_text
from leafgit.overleaf_wrapper import OverleafClient
from leafgit.registry import get_default_config_dir


def _reject_control_chars(value: str, field: str) -> None:
    if any(ch in value for ch in ("\r", "\n", "\x00")):
        raise ValueError(f"Invalid control character in {field}.")


def _mask_secret(secret: str | None) -> str | None:
    if secret is None or not secret.strip():
        return None
    s = secret.strip()
    if len(s) <= 8:
        return "****"
    return f"{s[:4]}****{s[-4:]}"


class AuthManager:
    """Manages persistent GitHub (PAT / gh) and Overleaf (cookie) credentials."""

    def __init__(
        self,
        config_dir: Path | None = None,
        home_dir: Path | None = None,
        git_credentials_path: Path | None = None,
    ) -> None:
        self.config_dir = (config_dir or get_default_config_dir()).expanduser().resolve()
        self.home_dir = (home_dir or Path.home()).expanduser().resolve()
        self._git_creds_override = (
            git_credentials_path.expanduser().resolve()
            if git_credentials_path is not None
            else None
        )
        self.creds_path = self.config_dir / "credentials.json"

    def _load(self) -> dict[str, Any]:
        if not self.creds_path.is_file():
            return {}
        try:
            data = json.loads(self.creds_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            return {}

    def _save(self, data: dict[str, Any]) -> None:
        atomic_write_text(self.creds_path, json.dumps(data, indent=2) + "\n", mode=0o600)

    def _git_credentials_path(self) -> Path:
        """The container points this at a volume so the PAT survives re-creation."""
        if self._git_creds_override is not None:
            return self._git_creds_override
        override = os.environ.get("LEAFGIT_GIT_CREDENTIALS", "").strip()
        return Path(override) if override else self.home_dir / ".git-credentials"

    def _set_git_config(self, key: str, value: str) -> None:
        env = {**os.environ, "HOME": str(self.home_dir)}
        try:
            subprocess.run(
                ["git", "config", "--global", "--", key, value],
                capture_output=True,
                timeout=10,
                env=env,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return

    def _detect_gh_cli_user(self) -> str | None:
        try:
            proc = subprocess.run(
                ["gh", "api", "user", "--jq", ".login"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
        return None

    def save_github_auth(self, token: str, username: str = "", email: str = "") -> dict[str, Any]:
        """Store GitHub PAT (0600) and configure git credential-store for passwordless push/pull."""
        clean_tok = token.strip()
        if not clean_tok:
            raise ValueError("GitHub token cannot be empty.")
        clean_user = username.strip() or "git"
        clean_email = email.strip()
        _reject_control_chars(clean_tok, "GitHub token")
        _reject_control_chars(clean_user, "GitHub username")
        _reject_control_chars(clean_email, "GitHub email")

        data = self._load()
        data["github"] = {
            "token": clean_tok,
            "username": clean_user,
            "email": clean_email,
        }
        self._save(data)

        git_creds = self._git_credentials_path()
        existing_lines = (
            git_creds.read_text(encoding="utf-8", errors="replace").splitlines()
            if git_creds.is_file()
            else []
        )
        filtered = [ln for ln in existing_lines if "@github.com" not in ln and ln.strip()]
        cred_line = f"https://{quote(clean_user, safe='')}:{quote(clean_tok, safe='')}@github.com"
        filtered.append(cred_line)
        atomic_write_text(git_creds, "\n".join(filtered) + "\n", mode=0o600)

        helper = "store"
        if git_creds != self.home_dir / ".git-credentials":
            helper = f"store --file={git_creds}"
        self._set_git_config("credential.helper", helper)
        if username.strip():
            self._set_git_config("user.name", username.strip())
        if clean_email:
            self._set_git_config("user.email", clean_email)

        return {
            "connected": True,
            "username": clean_user,
            "email": clean_email,
            "token_masked": _mask_secret(clean_tok),
            "source": "pat",
        }

    def clear_github_auth(self) -> dict[str, Any]:
        """Remove stored GitHub PAT from LeafGit credentials and ~/.git-credentials."""
        data = self._load()
        data.pop("github", None)
        self._save(data)
        git_creds = self._git_credentials_path()
        if git_creds.is_file():
            kept = [
                ln
                for ln in git_creds.read_text(encoding="utf-8", errors="replace").splitlines()
                if "@github.com" not in ln and ln.strip()
            ]
            atomic_write_text(git_creds, ("\n".join(kept) + "\n") if kept else "", mode=0o600)
        return {"connected": False}

    def save_overleaf_auth(
        self, cookie: str, client: OverleafClient | None = None
    ) -> dict[str, Any]:
        """Save Overleaf session cookie via OverleafClient and record masked status."""
        clean_cookie = cookie.strip()
        if not clean_cookie:
            raise ValueError("Overleaf cookie cannot be empty.")
        _reject_control_chars(clean_cookie, "Overleaf cookie")
        ol_client = client or OverleafClient()
        ol_client.login_cookie(clean_cookie)
        masked = _mask_secret(clean_cookie)
        data = self._load()
        data["overleaf"] = {"cookie_masked": masked, "connected": True}
        self._save(data)
        return {"connected": True, "cookie_masked": masked}

    def clear_overleaf_auth(self) -> dict[str, Any]:
        """Remove stored Overleaf connection status from LeafGit credentials."""
        data = self._load()
        data.pop("overleaf", None)
        self._save(data)
        return {"connected": False}

    def verify_github(self) -> dict[str, Any]:
        """Verify GitHub authentication via stored PAT or `gh` CLI."""
        data = self._load()
        raw_gh = data.get("github")
        gh_cfg: dict[str, Any] = raw_gh if isinstance(raw_gh, dict) else {}
        token = str(gh_cfg.get("token") or "").strip()
        if token:
            req = urllib.request.Request(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "LeafGit",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    info = json.loads(resp.read().decode("utf-8"))
                    login = str(
                        (info.get("login") if isinstance(info, dict) else None)
                        or gh_cfg.get("username")
                        or ""
                    )
                    return {"ok": True, "source": "pat", "username": login}
            except Exception as exc:
                return {"ok": False, "source": "pat", "error": str(exc)}
        gh_user = self._detect_gh_cli_user()
        if gh_user:
            return {"ok": True, "source": "gh_cli", "username": gh_user}
        return {"ok": False, "source": "none", "error": "No GitHub token or gh CLI session found."}

    def verify_overleaf(self, client: OverleafClient | None = None) -> dict[str, Any]:
        """Verify Overleaf session by listing accessible projects."""
        ol_client = client or OverleafClient()
        try:
            projects = ol_client.list_projects()
            return {"ok": True, "project_count": len(projects)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def verify_connections(self) -> dict[str, Any]:
        """Verify both GitHub and Overleaf connections in a single call."""
        return {
            "github": self.verify_github(),
            "overleaf": self.verify_overleaf(),
        }

    def get_status(self) -> dict[str, Any]:
        """Return safe masked connection status for both GitHub and Overleaf."""
        data = self._load()
        raw_gh = data.get("github")
        raw_ol = data.get("overleaf")
        gh_cfg: dict[str, Any] = raw_gh if isinstance(raw_gh, dict) else {}
        ol_cfg: dict[str, Any] = raw_ol if isinstance(raw_ol, dict) else {}
        token = str(gh_cfg.get("token") or "").strip()
        gh_connected = bool(token)
        gh_source = "pat" if token else "none"
        gh_user = str(gh_cfg.get("username") or "")
        if not gh_connected:
            cli_user = self._detect_gh_cli_user()
            if cli_user:
                gh_connected = True
                gh_source = "gh_cli"
                gh_user = cli_user
        return {
            "github": {
                "connected": gh_connected,
                "username": gh_user,
                "email": str(gh_cfg.get("email") or ""),
                "token_masked": _mask_secret(token),
                "source": gh_source,
            },
            "overleaf": {
                "connected": bool(ol_cfg.get("connected")),
                "cookie_masked": ol_cfg.get("cookie_masked"),
                "source": "cookie" if ol_cfg.get("connected") else "none",
            },
        }
