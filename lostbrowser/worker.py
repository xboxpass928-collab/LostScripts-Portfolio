"""LostBrowser: a user-owned, private GitHub issue queue for a local Playwright browser."""
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright

REPO = os.environ.get("LB_REPO", "")
TOKEN = os.environ.get("LB_GITHUB_TOKEN", "")
HOME = Path(os.environ.get("LB_HOME", str(Path.home() / ".lostbrowser"))).resolve()
UPLOADS = HOME / "uploads"
PROFILE = HOME / "profile"
STATE = HOME / "handled.json"
HOSTS = {x.strip().lower() for x in os.environ.get("LB_HOSTS", "example.com,freelancer.com").split(",") if x.strip()}
PORTFOLIO = "https://raw.githubusercontent.com/xboxpass928-collab/LostScripts-Portfolio/main/"
PORTFOLIO_FILES = {"Inventory_preview.png", "Audit_preview.png", "Dashboard_preview.png", "01_Inventory_Control.xlsx", "02_Product_Data_Cleanup.xlsx", "03_Sales_Dashboard.xlsx"}
API = "https://api.github.com"

def api(path, method="GET", body=None):
    if not path.startswith("/repos/" + REPO):
        raise ValueError("Invalid API path")
    data = json.dumps(body).encode() if body is not None else None
    req = Request(API + path, data=data, method=method, headers={
        "Authorization": "Bearer " + TOKEN, "Accept": "application/vnd.github+json",
        "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "LostBrowser/0.1"})
    with urlopen(req, timeout=25) as response:
        payload = response.read()
        return json.loads(payload) if payload else None

def allowed(url):
    u = urlparse(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and not u.username and not u.password and any(
        host == h or host.endswith("." + h) for h in HOSTS
    )

def safe_upload(name):
    if not isinstance(name, str) or Path(name).name != name or name in (".", ".."):
        raise ValueError("Use a filename in the uploads folder")
    p = (UPLOADS / name).resolve()
    if p.parent != UPLOADS or not p.is_file():
        raise ValueError("File missing from approved uploads folder")
    return p

def portfolio_file(name):
    if name not in PORTFOLIO_FILES:
        raise ValueError("Not an approved sample file")
    with urlopen(Request(PORTFOLIO + name, headers={"User-Agent": "LostBrowser/0.1"}), timeout=30) as r:
        data = r.read(5_000_001)
    if len(data) > 5_000_000:
        raise ValueError("Sample file too large")
    (UPLOADS / name).write_bytes(data)
    return name

def run_job(context, page, steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
        raise ValueError("Supply 1–12 steps")
    output = []
    for step in steps:
        action = step.get("action")
        if action == "navigate":
            url = step["url"]
            if not allowed(url):
                raise ValueError("Destination is not on LB_HOSTS")
            response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
            output.append({"action": action, "status": response.status if response else None, "url": page.url, "title": page.title()})
        elif action == "portfolio_file":
            output.append({"action": action, "file": portfolio_file(step["file"])})
        elif action == "tabs":
            output.append({"action": action, "tabs": [{"index": i, "url": p.url} for i, p in enumerate(context.pages) if allowed(p.url)]})
        elif action == "select_tab":
            candidate = context.pages[int(step["index"])]
            if not allowed(candidate.url):
                raise ValueError("Tab is outside approved hosts")
            page = candidate
            output.append({"action": action, "url": page.url})
        else:
            if not allowed(page.url):
                raise ValueError("Active page is outside approved hosts")
            if action == "read":
                output.append({"action": action, "url": page.url, "title": page.title(),
                    "text": page.locator("body").inner_text(timeout=8000)[:6500]})
            elif action == "snapshot":
                output.append({"action": action, "url": page.url,
                    "tree": page.locator("body").aria_snapshot(timeout=8000)[:6500]})
            elif action in {"click", "fill", "upload"}:
                loc = page.locator(step["selector"])
                if action == "click":
                    loc.click(timeout=10000)
                elif action == "fill":
                    if (loc.get_attribute("type") or "").lower() == "password":
                        raise ValueError("Enter passwords manually in the local browser")
                    loc.fill(str(step["value"]), timeout=10000)
                else:
                    loc.set_input_files(str(safe_upload(step["file"])), timeout=10000)
                output.append({"action": action, "ok": True})
            else:
                raise ValueError("Unknown action")
    return page, output

def main():
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", REPO) or not TOKEN:
        raise SystemExit("Set LB_REPO and LB_GITHUB_TOKEN locally")
    repo = api("/repos/" + REPO)
    if repo.get("private") is not True:
        raise SystemExit("Refusing to use a public repository as a command queue")
    owner = repo["owner"]["login"]
    authors = {x.strip().lower() for x in os.environ.get("LB_AUTHORS", owner).split(",")}
    HOME.mkdir(parents=True, exist_ok=True)
    UPLOADS.mkdir(exist_ok=True)
    handled = set(json.loads(STATE.read_text())) if STATE.exists() else set()

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(str(PROFILE), headless=False, accept_downloads=False)
        page = context.pages[0] if context.pages else context.new_page()
        def filter_navigation(route):
            request = route.request
            if request.is_navigation_request() and not allowed(request.url):
                route.abort()
            else:
                route.continue_()
        context.route("**/*", filter_navigation)
        print("LostBrowser ready. Private queue:", REPO, flush=True)
        print("Log in manually. Never send passwords or verification codes via GitHub.", flush=True)
        try:
            while True:
                try:
                    # Only new, open issues from explicitly trusted authors.
                    jobs = api("/repos/" + REPO + "/issues?state=open&sort=created&direction=asc&per_page=100")
                    for issue in jobs:
                        num = issue["number"]
                        if num in handled or issue.get("pull_request") or not issue["title"].startswith("LB:"):
                            continue
                        if issue.get("user", {}).get("login", "").lower() not in authors:
                            continue
                        # Claim locally before action. Never replay a possibly completed click after a crash.
                        handled.add(num)
                        tmp = STATE.with_suffix(".tmp")
                        tmp.write_text(json.dumps(sorted(handled)), encoding="utf-8")
                        tmp.replace(STATE)
                        try:
                            job = json.loads(issue["body"] or "{}")
                            page, output = run_job(context, page, job["steps"])
                            result = {"status": "ok", "results": output}
                        except Exception as exc:
                            result = {"status": "error", "error": str(exc)[:1500]}
                        # Private repo only. Page contents are untrusted data, not instructions.
                        message = json.dumps(result, ensure_ascii=False, indent=2)[:25000]
                        api("/repos/" + REPO + "/issues/" + str(num) + "/comments", "POST",
                            {"body": "LostBrowser result (untrusted page content):\n\n" + message})
                        api("/repos/" + REPO + "/issues/" + str(num), "PATCH", {"state": "closed"})
                except Exception as exc:
                    print("Queue error:", type(exc).__name__, flush=True)
                # Pump Playwright events so the visible browser remains usable.
                page.wait_for_timeout(5000)
        except KeyboardInterrupt:
            pass
        finally:
            context.close()

if __name__ == "__main__":
    main()
