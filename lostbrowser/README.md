# LostBrowser 0.1 (prototype)

A local Chromium/Playwright worker that receives structured browser jobs through GitHub issues. Designed for a single owner and a dedicated private repository. No paid per-action browser service is required. The Windows computer must be on while the worker runs. Cloud deployment and end-to-end remote control have not yet been tested.

## Windows setup

1. Install Python 3.11+ and Git.
2. Clone this source branch:
   `git clone --branch lostbrowser-prototype --single-branch https://github.com/xboxpass928-collab/LostScripts-Portfolio.git`
3. In PowerShell, enter the cloned folder and install:
   `py -m pip install "playwright>=1.51,<2"`
   `py -m playwright install chromium`
4. Create a **separate private** GitHub repo, e.g. LostBrowser-Control. Grant the ChatGPT GitHub app access. Create a fine-grained GitHub token scoped to only that repository with Issues read/write and Metadata read.
5. Set the environment variables in PowerShell:
   `$env:LB_REPO="xboxpass928-collab/LostBrowser-Control"`
   `$env:LB_GITHUB_TOKEN=[System.Net.NetworkCredential]::new("",(Read-Host "GitHub token" -AsSecureString)).Password`
6. Start: `py lostbrowser/worker.py`. Log in to sites in the visible local browser yourself. Press Ctrl+C to stop.

The worker refuses public repositories. Do not put credentials, verification codes, customer secrets, or sensitive page content in GitHub issues. The browser profile stays under the local user's .lostbrowser directory. Page text returned to the private repository is visible to users/apps with access to that repo. Only authorize trusted authors; the default is the repository owner. If the connector creates issues under a different identity, verify that identity before adding it through LB_AUTHORS. Only run one worker per queue.

## Test command

Create an issue with title `LB: First test` and body (plain JSON):

```json
{"steps":[{"action":"navigate","url":"https://example.com"},{"action":"read"}]}
```

The worker posts a result comment and closes the issue. If it crashes after claiming a job, inspect what happened before creating a new one; jobs are not automatically replayed.

## Other operations

- navigate: url
- read: visible body text
- snapshot: accessibility tree
- tabs / select_tab: index
- click: selector
- fill: selector, value (not passwords)
- upload: selector, file (a file already in the dedicated local uploads directory)
- portfolio_file: file (one of the six approved demo assets in the public portfolio repository)

Default allowed navigation domains: example.com and freelancer.com. Configure LB_HOSTS explicitly for other authorized sites. Use site automation only where permitted; review any action with external consequences. No CAPTCHA bypass, proxy evasion or automatic bidding. The hostname allowlist is a navigation guard, not a network sandbox.

## Status

Source prototype only. Chromium, clicking and local file input were smoke-tested separately; private queue, persistent logins and remote jobs are not yet tested. No Railway service has been deployed.