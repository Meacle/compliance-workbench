"""零 Git 依赖 GitHub 公开仓库 ZIP 热更新模块（防 Zip-Slip + 严格数据保护黑名单）。"""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent
PROTECTED_NAMES = frozenset({"data", "venv", ".git", "update_config.json", "__pycache__"})
DEFAULT_CONFIG = {
    "repo": "Meacle/compliance-workbench",
    "branch": "main",
    "auto_check": True,
}

_last_check_cache: dict | None = None


def parse_version(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))]
    return tuple(nums) if nums else (0,)


def is_newer(remote: str, local: str) -> bool:
    r, l = parse_version(remote), parse_version(local)
    n = max(len(r), len(l))
    r = r + (0,) * (n - len(r))
    l = l + (0,) * (n - len(l))
    return r > l


def get_version(base_dir: Path = BASE_DIR) -> str:
    vf = base_dir / "VERSION"
    if vf.is_file():
        return vf.read_text(encoding="utf-8").strip() or "0.0.0"
    return "0.0.0"


def get_changelog(base_dir: Path = BASE_DIR) -> str:
    cf = base_dir / "CHANGELOG.md"
    if cf.is_file():
        return cf.read_text(encoding="utf-8").strip()
    return ""


def get_config(base_dir: Path = BASE_DIR) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    p = base_dir / "update_config.json"
    if p.is_file():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update({k: v for k, v in loaded.items() if k in DEFAULT_CONFIG})
        except Exception:
            pass
    cfg["repo"] = str(cfg.get("repo") or DEFAULT_CONFIG["repo"]).strip().strip("/")
    cfg["branch"] = str(cfg.get("branch") or DEFAULT_CONFIG["branch"]).strip()
    cfg["auto_check"] = bool(cfg.get("auto_check", True))
    return cfg


def save_config(new_cfg: dict, base_dir: Path = BASE_DIR) -> dict:
    cur = get_config(base_dir)
    if "repo" in new_cfg and str(new_cfg["repo"]).strip():
        repo = str(new_cfg["repo"]).strip().strip("/")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("仓库格式无效，请使用 owner/repo 格式（例如 Meacle/compliance-workbench）")
        cur["repo"] = repo
    if "branch" in new_cfg and str(new_cfg["branch"]).strip():
        branch = str(new_cfg["branch"]).strip()
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", branch) or ".." in branch:
            raise ValueError("分支名称无效")
        cur["branch"] = branch
    if "auto_check" in new_cfg:
        cur["auto_check"] = bool(new_cfg["auto_check"])
    (base_dir / "update_config.json").write_text(
        json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return cur


def is_protected(rel_path: str, protected=PROTECTED_NAMES) -> bool:
    """判断相对路径是否命中绝对保护黑名单（含子路径）。"""
    norm = rel_path.replace("\\", "/").strip("/")
    if not norm:
        return True
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return True
    if parts[0] in protected:
        return True
    return any(p in (".git", "__pycache__") for p in parts)


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_extract_zip(zip_bytes: bytes, target_dir: Path, protected=PROTECTED_NAMES) -> dict:
    """安全解压 GitHub 仓库 ZIP：防 Zip-Slip、剥离顶层目录、严格跳过受保护路径。"""
    target_root = target_dir.resolve()
    req_before = _sha256_file(target_root / "requirements.txt")

    updated_files = []
    skipped_files = []

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = [info.filename for info in zf.infolist() if info.filename]
        # 检测 GitHub ZIP 统一的顶层目录前缀（如 repo-main/）
        top_dirs = {n.replace("\\", "/").split("/")[0] for n in names if "/" in n.replace("\\", "/")}
        strip_prefix = (next(iter(top_dirs)) + "/") if len(top_dirs) == 1 and all(
            n.replace("\\", "/").startswith(next(iter(top_dirs)) + "/") or n.replace("\\", "/") == next(iter(top_dirs))
            for n in names
        ) else ""

        for info in zf.infolist():
            raw_name = info.filename.replace("\\", "/")
            if not raw_name or raw_name.endswith("/"):
                continue

            # 原始路径防 Zip-Slip 预检
            if raw_name.startswith("/") or ".." in raw_name.split("/"):
                raise ValueError(f"检测到非法压缩包路径（Zip-Slip 拦截）：{raw_name}")

            rel = raw_name[len(strip_prefix):] if strip_prefix and raw_name.startswith(strip_prefix) else raw_name
            rel = rel.lstrip("/")
            if not rel:
                continue
            if ".." in rel.split("/"):
                raise ValueError(f"检测到非法相对路径（Zip-Slip 拦截）：{rel}")

            if is_protected(rel, protected):
                skipped_files.append(rel)
                continue

            dest = (target_root / rel).resolve()
            try:
                dest.relative_to(target_root)
            except ValueError:
                raise ValueError(f"目标路径越界（Zip-Slip 拦截）：{rel}")

            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(dest, "wb") as dst:
                dst.write(src.read())
            updated_files.append(rel)

    req_after = _sha256_file(target_root / "requirements.txt")
    return {
        "updated_files": updated_files,
        "skipped_files": skipped_files,
        "requirements_changed": req_before != req_after,
        "new_version": get_version(target_root),
    }


def check_update(base_dir: Path = BASE_DIR) -> dict:
    global _last_check_cache
    cfg = get_config(base_dir)
    local_ver = get_version(base_dir)
    repo, branch = cfg["repo"], cfg["branch"]
    checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ver_url = f"https://raw.githubusercontent.com/{repo}/{branch}/VERSION"
    log_url = f"https://raw.githubusercontent.com/{repo}/{branch}/CHANGELOG.md"

    try:
        with httpx.Client(timeout=12.0, follow_redirects=True) as client:
            r = client.get(ver_url, headers={"Cache-Control": "no-cache"})
            if r.status_code != 200:
                raise RuntimeError(f"无法读取远端 VERSION（HTTP {r.status_code}）")
            remote_ver = r.text.strip()
            remote_log = ""
            try:
                lr = client.get(log_url, headers={"Cache-Control": "no-cache"})
                if lr.status_code == 200:
                    remote_log = lr.text.strip()
            except Exception:
                pass
        res = {
            "ok": True,
            "current_version": local_ver,
            "latest_version": remote_ver,
            "has_update": is_newer(remote_ver, local_ver),
            "changelog": remote_log or get_changelog(base_dir),
            "repo": repo,
            "branch": branch,
            "checked_at": checked_at,
            "error": "",
        }
    except Exception as e:
        res = {
            "ok": False,
            "current_version": local_ver,
            "latest_version": local_ver,
            "has_update": False,
            "changelog": get_changelog(base_dir),
            "repo": repo,
            "branch": branch,
            "checked_at": checked_at,
            "error": f"检查更新失败：{e}",
        }
    _last_check_cache = res
    return res


def get_status(base_dir: Path = BASE_DIR) -> dict:
    cfg = get_config(base_dir)
    local_ver = get_version(base_dir)
    base = {
        "current_version": local_ver,
        "latest_version": local_ver,
        "has_update": False,
        "changelog": get_changelog(base_dir),
        "repo": cfg["repo"],
        "branch": cfg["branch"],
        "auto_check": cfg["auto_check"],
        "checked_at": "",
        "error": "",
    }
    if _last_check_cache and _last_check_cache.get("repo") == cfg["repo"] and _last_check_cache.get("branch") == cfg["branch"]:
        base.update(_last_check_cache)
        base["current_version"] = local_ver
        base["auto_check"] = cfg["auto_check"]
        base["has_update"] = is_newer(base.get("latest_version", local_ver), local_ver)
    return base


def apply_update(base_dir: Path = BASE_DIR, spawn_restart: bool = True) -> dict:
    cfg = get_config(base_dir)
    repo, branch = cfg["repo"], cfg["branch"]
    zip_url = f"https://github.com/{repo}/archive/refs/heads/{branch}.zip"

    with httpx.Client(timeout=120.0, follow_redirects=True) as client:
        r = client.get(zip_url)
        if r.status_code != 200:
            raise RuntimeError(f"下载更新包失败（HTTP {r.status_code}），请确认仓库 {repo} 与分支 {branch} 为公开可访问")
        zip_bytes = r.content

    extract_res = safe_extract_zip(zip_bytes, base_dir)
    restarting = False

    if spawn_restart and sys.platform == "win32":
        helper = base_dir / "restart_helper.bat"
        if helper.is_file():
            # 严格对含空格路径加双引号，并通过 cmd /c start 独立启动重启助手
            subprocess.Popen(
                ["cmd.exe", "/c", "start", "", str(helper), str(os.getpid())],
                cwd=str(base_dir),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                close_fds=True,
            )
            restarting = True

    return {
        "ok": True,
        "new_version": extract_res["new_version"],
        "updated_count": len(extract_res["updated_files"]),
        "skipped_protected": extract_res["skipped_files"],
        "requirements_changed": extract_res["requirements_changed"],
        "restarting": restarting,
    }
