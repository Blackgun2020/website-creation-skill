#!/usr/bin/env python3
"""
github_push.py — 把本地站点目录镜像推送到 GitHub 仓库（只用 REST API，不依赖本机 git）

为什么不用 git push：
  本机 git 走系统代理 / schannel 吊销校验时常见 502、certificate revoked 等失败；
  GitHub Git Data API 走 HTTPS 直连，一次提交即可原子更新任意数量文件（含删除）。

用法:
  set GITHUB_TOKEN=...   (PowerShell: $env:GITHUB_TOKEN="...")
  python github_push.py --dir <站点目录> --repo <owner/name> [选项]

选项:
  --branch main              目标分支（默认 main）
  --message "..."            提交说明（默认 "Update site"）
  --private                  新建仓库设为私有（默认私有；已存在仓库不改可见性）
  --public                   新建仓库设为公开
  --exclude "a,b"            额外排除的 glob（相对路径），会叠加内置排除规则
  --no-delete                不删除远端存在、本地已不存在的文件（默认镜像式同步会删除）
  --dry-run                  只列出将上传 / 删除的文件，不调用任何 API（无需 token）
  --token <token>            也可用环境变量 GITHUB_TOKEN / GH_TOKEN

安全: 不要把 token 写进任何文件或日志；命令行历史里也不要留 token，优先用环境变量。
退出码: 0 成功; 1 业务失败; 2 参数/环境错误
"""
import argparse
import base64
import fnmatch
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"

DEFAULT_EXCLUDES = [
    ".git", ".git/*", "node_modules", "node_modules/*", "dist", "dist/*",
    ".workbuddy", ".workbuddy/*", ".workbuddy-ai", ".workbuddy-ai/*",
    ".shots", ".shots/*", ".shots-*", ".shots-*/*", ".shots-check", ".shots-check/*",
    "*.genie", ".DS_Store", "Thumbs.db", "*.pyc", "__pycache__", "__pycache__/*",
    ".tmp*", ".tmp_*/*", ".tmp_*",
]


def log(msg):
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("utf-8", "replace").decode("ascii", "replace"), flush=True)


def api(method, path, token, body=None, timeout=60, retries=3):
    """调用 GitHub REST API；对网络错误和 5xx 自动重试。"""
    url = path if path.startswith("http") else API + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "web-launch-pipeline",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"

    last_err = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.status == 204 or not raw:
                    return resp.status, None
                return resp.status, json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"message": raw[:300]}
            msg = parsed.get("message", "")
            if e.code >= 500 and attempt < retries:
                last_err = (e.code, msg)
                time.sleep(1.5 * attempt)
                continue
            hint = ""
            if e.code == 401:
                hint = "  → token 无效或已过期/被撤销"
            elif e.code == 403 and "workflow" in msg.lower():
                hint = "  → token 缺少 workflow 权限：请给 token 勾选 workflow scope，或改用带该权限的新 token"
            elif e.code == 403:
                hint = "  → token 缺少 repo 权限，或触发了速率限制"
            elif e.code == 404:
                hint = "  → 仓库不存在，或 token 无权访问该私有仓库"
            raise RuntimeError(f"GitHub API {method} {path} 失败 {e.code}: {msg}{hint}")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last_err = (0, str(e))
            if attempt < retries:
                time.sleep(1.5 * attempt)
                continue
            raise RuntimeError(
                f"GitHub API {method} {path} 网络失败: {e}  → 检查网络/代理；必要时关闭代理后重试"
            )
    raise RuntimeError(f"GitHub API {method} {path} 失败: {last_err}")


def is_ignored(rel, patterns):
    base = rel.split("/")[-1]
    for pat in patterns:
        pat = pat.strip("/")
        if not pat:
            continue
        if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(base, pat):
            return True
        if rel.startswith(pat + "/"):
            return True
    return False


def collect_files(root, excludes, token):
    files = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root).replace("\\", "/")
        rel_dir = "" if rel_dir == "." else rel_dir
        dirnames[:] = [
            d for d in sorted(dirnames)
            if not is_ignored(f"{rel_dir}/{d}" if rel_dir else d, excludes)
        ]
        for fn in sorted(filenames):
            rel = f"{rel_dir}/{fn}" if rel_dir else fn
            if is_ignored(rel, excludes):
                continue
            full = os.path.join(dirpath, fn)
            if os.path.islink(full):
                continue
            with open(full, "rb") as f:
                data = f.read()
            executable = bool(os.stat(full).st_mode & 0o111) and os.name != "nt"
            text = None
            if b"\x00" not in data:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = None
            entry = {"path": rel, "mode": "100755" if executable else "100644", "size": len(data)}
            if text is not None:
                entry["kind"] = "text"
                entry["content"] = text
            else:
                entry["kind"] = "binary"
                entry["data"] = data
            files[rel] = entry
    return files


def main():
    ap = argparse.ArgumentParser(description="Push a local site folder to a GitHub repo via REST API")
    ap.add_argument("--dir", required=True, help="local site directory")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--message", default="Update site")
    ap.add_argument("--private", action="store_true", default=False)
    ap.add_argument("--public", action="store_true", default=False)
    ap.add_argument("--exclude", default="")
    ap.add_argument("--no-delete", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "")
    args = ap.parse_args()

    root = os.path.abspath(args.dir)
    if not os.path.isdir(root):
        log(f"目录不存在: {root}")
        sys.exit(2)
    if "/" not in args.repo or args.repo.count("/") != 1:
        log("--repo 需为 owner/name 形式")
        sys.exit(2)
    owner, name = args.repo.split("/")
    excludes = DEFAULT_EXCLUDES + [p.strip() for p in args.exclude.split(",") if p.strip()]

    files = collect_files(root, excludes, args.token)
    if not files:
        log(f"目录下没有可上传文件: {root}")
        sys.exit(2)

    total = sum(f["size"] for f in files.values())
    log(f"本地文件 {len(files)} 个，合计 {total / 1024:.1f} KB")
    for rel in sorted(files):
        f = files[rel]
        log(f"  {'T' if f['kind'] == 'text' else 'B'} {f['size']:>9}  {rel}")

    if args.dry_run:
        log("[dry-run] 未调用 GitHub API。")
        return

    if not args.token:
        log("缺少 token：设置环境变量 GITHUB_TOKEN 或传 --token")
        sys.exit(2)

    # 1) 仓库：不存在则新建
    try:
        st, repo = api("GET", f"/repos/{owner}/{name}", args.token)
        log(f"仓库已存在: {repo.get('html_url')}")
    except RuntimeError as e:
        if " 404:" not in str(e):
            raise
        _, me = api("GET", "/user", args.token)
        payload = {
            "name": name,
            "description": "Static site published from web-launch-pipeline",
            "private": not args.public,
            "has_issues": True,
            "has_wiki": False,
            "auto_init": False,
        }
        if me.get("login", "").lower() == owner.lower():
            _, repo = api("POST", "/user/repos", args.token, payload)
        else:
            _, repo = api("POST", f"/orgs/{owner}/repos", args.token, payload)
        log(f"已新建仓库: {repo.get('html_url')}  (private={payload['private']})")

    # 2) 现有分支头
    parent_sha = None
    base_tree = None
    try:
        _, ref = api("GET", f"/repos/{owner}/{name}/git/ref/heads/{urllib.parse.quote(args.branch)}", args.token)
        parent_sha = ref["object"]["sha"]
        _, commit = api("GET", f"/repos/{owner}/{name}/git/commits/{parent_sha}", args.token)
        base_tree = commit["tree"]["sha"]
    except RuntimeError as e:
        if " 404:" not in str(e) and " 409:" not in str(e):
            raise
        log(f"分支 {args.branch} 尚不存在，将创建初始提交")

    # 3) 计算远端已有文件（用于删除本地已移除的文件）
    delete_paths = []
    if base_tree and not args.no_delete:
        try:
            _, tree = api("GET", f"/repos/{owner}/{name}/git/trees/{base_tree}?recursive=1", args.token)
            for item in tree.get("tree", []):
                p = item["path"]
                if item["type"] == "blob" and p not in files and not is_ignored(p, excludes):
                    delete_paths.append(p)
        except RuntimeError as e:
            log(f"警告: 读取远端树失败，跳过删除检测: {e}")

    # 4) 构建 tree
    entries = []
    for rel in sorted(files):
        f = files[rel]
        if f["kind"] == "text":
            entries.append({"path": rel, "mode": f["mode"], "type": "blob", "content": f["content"]})
        else:
            _, blob = api("POST", f"/repos/{owner}/{name}/git/blobs", args.token, {
                "content": base64.b64encode(f["data"]).decode("ascii"),
                "encoding": "base64",
            })
            entries.append({"path": rel, "mode": f["mode"], "type": "blob", "sha": blob["sha"]})
    for p in sorted(delete_paths):
        entries.append({"path": p, "mode": "100644", "type": "blob", "sha": None})

    tree_body = {"tree": entries}
    if base_tree:
        tree_body["base_tree"] = base_tree
    _, new_tree = api("POST", f"/repos/{owner}/{name}/git/trees", args.token, tree_body)

    # 5) 提交
    commit_body = {"message": args.message, "tree": new_tree["sha"], "parents": [parent_sha] if parent_sha else []}
    _, new_commit = api("POST", f"/repos/{owner}/{name}/git/commits", args.token, commit_body)

    # 6) 更新或创建分支引用
    if parent_sha:
        api("PATCH", f"/repos/{owner}/{name}/git/refs/heads/{urllib.parse.quote(args.branch)}", args.token,
            {"sha": new_commit["sha"], "force": True})
    else:
        api("POST", f"/repos/{owner}/{name}/git/refs", args.token,
            {"ref": f"refs/heads/{args.branch}", "sha": new_commit["sha"]})

    log(f"推送完成: {len(files)} 个文件, 删除 {len(delete_paths)} 个, commit {new_commit['sha'][:7]}")
    log(f"提交页: {repo.get('html_url')}/commit/{new_commit['sha']}")
    log(f"仓库页: {repo.get('html_url')}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        log("失败: " + str(e))
        sys.exit(1)
