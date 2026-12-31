#!/usr/bin/env python3
"""
cf_setup.py — 新建 Cloudflare Pages 项目，并把自动部署所需的 Secrets 写入 GitHub 仓库，
然后触发 GitHub Actions（.github/workflows/deploy-pages.yml）部署，可选等待并校验结果。

为什么用 GitHub Actions + wrangler 而不是 Pages 原生 Git 集成：
  原生 Git 集成需要在 Cloudflare 控制台通过浏览器 OAuth 授权 GitHub App，无法用 API Token 自动化；
  Actions + wrangler-action 只需凭证即可完全自动化：push 即部署。

用法（凭证只走环境变量，不要写进文件）:
  export CLOUDFLARE_API_TOKEN=...      # Cloudflare API 令牌
  export CLOUDFLARE_ACCOUNT_ID=...     # 账户 ID
  export GITHUB_TOKEN=...              # 具有 repo + workflow 权限的 GitHub 令牌
  python cf_setup.py --project <Pages项目名> --repo <owner/name>

选项:
  --branch main          生产分支（默认 main）
  --workflow deploy-pages.yml   GitHub Actions 工作流文件名
  --dispatch             只触发一次 workflow_dispatch（不重建项目和 Secrets）
  --wait                 触发后等待部署结束并输出结果（最多 10 分钟）
  --skip-secrets         不重写 GitHub Secrets（仅建项目 / 触发）
  --inspect              只查询 Pages 项目与最近一次 Actions 运行状态
  --token / --account-id / --gh-token   也可用参数传入（不推荐，会留在命令历史里）

退出码: 0 成功; 1 部署失败或 API 失败; 2 参数/环境错误
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

CF_API = "https://api.cloudflare.com/client/v4"
GH_API = "https://api.github.com"


def log(msg):
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("utf-8", "replace").decode("ascii", "replace"), flush=True)


def http(method, url, token, body=None, headers=None, timeout=60, retries=3):
    h = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "web-launch-pipeline"}
    if headers:
        h.update(headers)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
        h["Content-Type"] = "application/json"
    last = None
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw.decode("utf-8")) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"message": raw[:300]}
            if e.code >= 500 and attempt < retries:
                last = (e.code, parsed)
                time.sleep(1.5 * attempt)
                continue
            return e.code, parsed
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            last = (0, str(e))
            if attempt < retries:
                time.sleep(1.5 * attempt)
                continue
            raise RuntimeError(f"{method} {url} 网络失败: {e}")
    return last


def cf(method, path, token, body=None):
    status, data = http(method, CF_API + path, token, body=body)
    if not (200 <= status < 300) or (isinstance(data, dict) and data.get("success") is False):
        errs = ""
        if isinstance(data, dict):
            errs = "; ".join(f"{e.get('code')}:{e.get('message')}" for e in (data.get("errors") or [])) or str(data)[:300]
        hint = ""
        if status in (401, 403):
            hint = "  → 令牌无效或权限不足：需要账户级权限 Cloudflare Pages:Edit（含读取）"
        raise RuntimeError(f"Cloudflare API {method} {path} 失败 {status}: {errs}{hint}")
    return data


def gh(method, path, token, body=None):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    status, data = http(method, GH_API + path, token, body=body, headers=headers)
    if not (200 <= status < 300):
        msg = data.get("message") if isinstance(data, dict) else str(data)[:300]
        hint = ""
        if status == 401:
            hint = "  → GitHub token 无效"
        elif status == 403:
            hint = "  → GitHub token 缺少 repo / actions 权限"
        elif status == 404:
            hint = "  → 仓库或工作流不存在（确认工作流文件已推送，且 token 有权限）"
        raise RuntimeError(f"GitHub API {method} {path} 失败 {status}: {msg}{hint}")
    return status, data


def ensure_project(acct, token, project, branch):
    status, data = http("GET", f"{CF_API}/accounts/{acct}/pages/projects/{project}", token)
    if status == 200 and data and data.get("success"):
        r = data["result"]
        log(f"Pages 项目已存在: {r.get('name')}  (production_branch={r.get('production_branch')})")
        log(f"  默认地址: https://{r.get('subdomain')}")
        return r
    if status not in (404,):
        cf("GET", f"/accounts/{acct}/pages/projects/{project}", token)  # 抛出带原因的异常
    body = {"name": project, "production_branch": branch}
    log(f"新建 Pages 项目: {project} ...")
    created = cf("POST", f"/accounts/{acct}/pages/projects", token, body)["result"]
    log(f"  已创建: https://{created.get('subdomain')}")
    return created


def write_secrets(repo, gh_token, secrets):
    """用仓库公钥加密后写入 GitHub Actions Secrets（libsodium sealed box）。"""
    try:
        from nacl import encoding, public  # type: ignore
    except ImportError:
        log("缺少 PyNaCl，尝试自动安装 ...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pynacl"], check=False)
        try:
            from nacl import encoding, public  # type: ignore
        except ImportError:
            raise RuntimeError("需要 PyNaCl 来加密 GitHub Secrets：请先执行 pip install pynacl")

    _, key = gh("GET", f"/repos/{repo}/actions/secrets/public-key", gh_token)
    pk = public.PublicKey(key["key"].encode("utf-8"), encoding.Base64Encoder())
    box = public.SealedBox(pk)
    for name, value in secrets.items():
        enc = box.encrypt(value.encode("utf-8"))
        gh("PUT", f"/repos/{repo}/actions/secrets/{name}", gh_token, {
            "encrypted_value": enc.decode("ascii"),
            "key_id": key["key_id"],
        })
        log(f"  已写入 GitHub Secret: {name}")


def latest_run(repo, gh_token, workflow, branch, head_sha=None):
    _, data = gh("GET", f"/repos/{repo}/actions/workflows/{workflow}/runs?branch={branch}&per_page=20", gh_token)
    runs = data.get("workflow_runs") or []
    if head_sha:
        runs = [r for r in runs if r.get("head_sha") == head_sha]
    return runs[0] if runs else None


def head_sha(repo, gh_token, branch):
    _, ref = gh("GET", f"/repos/{repo}/git/ref/heads/{branch}", gh_token)
    return ref["object"]["sha"]


def wait_run(repo, gh_token, workflow, branch, timeout_s=600):
    """等待「当前分支头提交」对应的那次运行结束，避免把上一次成功的旧运行误判为本次结果。"""
    start = time.time()
    sha = head_sha(repo, gh_token, branch)
    log(f"  等待提交 {sha[:7]} 的部署运行 ...")
    while time.time() - start < timeout_s:
        run = latest_run(repo, gh_token, workflow, branch, head_sha=sha)
        if run:
            if run["status"] == "completed":
                return run
            log(f"  运行中: {run['status']} ({int(time.time() - start)}s) ...")
        else:
            log(f"  尚未出现运行记录 ({int(time.time() - start)}s) ...")
        time.sleep(6)
    log("等待超时，最近一次运行状态未知")
    return {"id": None, "status": "timeout"}


def show_run(run, repo, gh_token):
    if not run or not run.get("id"):
        log("部署运行状态未知（未找到对应运行）")
        return False
    conclusion = run.get("conclusion")
    log(f"部署运行 #{run.get('run_number', '?')} 结论: {conclusion}")
    log(f"  运行详情: {run.get('html_url', '')}")
    if conclusion in ("success",):
        return True
    # 失败时列出作业与失败步骤
    try:
        _, jobs = gh("GET", f"/repos/{repo}/actions/runs/{run['id']}/jobs", gh_token)
        for job in jobs.get("jobs", []):
            log(f"  作业 {job['name']}: {job.get('conclusion')}")
            for step in job.get("steps", []):
                if step.get("conclusion") in ("failure", "timed_out", "cancelled"):
                    log(f"    失败步骤: {step['name']} ({step.get('conclusion')})")
    except Exception as e:  # noqa: BLE001
        log(f"  (读取作业详情失败: {e})")
    return False


def main():
    ap = argparse.ArgumentParser(description="Create Cloudflare Pages project and wire GitHub Actions auto deploy")
    ap.add_argument("--project", default="", help="Cloudflare Pages 项目名（小写字母/数字/连字符）")
    ap.add_argument("--repo", default="", help="GitHub owner/name")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--workflow", default="deploy-pages.yml")
    ap.add_argument("--account-id", default=os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""))
    ap.add_argument("--token", default=os.environ.get("CLOUDFLARE_API_TOKEN", ""))
    ap.add_argument("--gh-token", default=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "")
    ap.add_argument("--skip-secrets", action="store_true")
    ap.add_argument("--dispatch", action="store_true")
    ap.add_argument("--inspect", action="store_true")
    ap.add_argument("--wait", action="store_true")
    args = ap.parse_args()

    if not args.project:
        log("缺少 --project")
        sys.exit(2)
    if not args.account_id or not args.token:
        log("缺少 Cloudflare 凭证：设置环境变量 CLOUDFLARE_ACCOUNT_ID 与 CLOUDFLARE_API_TOKEN，或传 --account-id / --token")
        sys.exit(2)
    if not args.repo and not args.inspect:
        log("缺少 --repo owner/name")
        sys.exit(2)

    # 项目已存在时 Cloudflare 的回包可能没有 repo 字段，这里先补一次只读查询
    if args.inspect:
        data = cf("GET", f"/accounts/{args.account_id}/pages/projects/{args.project}", args.token)["result"]
        log(f"Pages 项目: {data.get('name')}  branch={data.get('production_branch')}")
        log(f"  地址: https://{data.get('subdomain')}")
        doms = data.get("domains") or []
        if doms:
            log("  已绑定域名: " + ", ".join(doms))
        if args.repo and args.gh_token:
            sha = head_sha(args.repo, args.gh_token, args.branch)
            log(f"  分支 {args.branch} 当前头提交: {sha[:7]}")
            run = latest_run(args.repo, args.gh_token, args.workflow, args.branch, head_sha=sha)
            if run:
                log(f"  该提交对应运行状态: {run['status']}")
                show_run(run, args.repo, args.gh_token)
            else:
                log("  该提交尚无 Actions 运行记录（工作流文件未推送？或 Actions 被禁用？）")
        return

    project = ensure_project(args.account_id, args.token, args.project, args.branch)

    if not args.skip_secrets:
        log(f"写入 GitHub Secrets 到 {args.repo} ...")
        write_secrets(args.repo, args.gh_token, {
            "CLOUDFLARE_API_TOKEN": args.token,
            "CLOUDFLARE_ACCOUNT_ID": args.account_id,
        })

    if args.dispatch:
        log(f"触发 GitHub Actions: {args.workflow} @ {args.branch} ...")
        gh("POST", f"/repos/{args.repo}/actions/workflows/{args.workflow}/dispatches", args.gh_token, {"ref": args.branch})
        time.sleep(4)

    if args.wait:
        run = wait_run(args.repo, args.gh_token, args.workflow, args.branch)
        ok = show_run(run, args.repo, args.gh_token) if run.get("status") == "completed" else False
        if not ok:
            sys.exit(1)
        log(f"部署成功: https://{project.get('subdomain')}")

    log("完成。")
    log(f"Cloudflare 默认地址: https://{project.get('subdomain')}")
    log("自定义域由用户在 Cloudflare 控制台 → 该项目 → Custom domains 自行绑定。")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        log("失败: " + str(e))
        sys.exit(1)
