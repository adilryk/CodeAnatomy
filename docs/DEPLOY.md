# Deploying CodeAnatomy on Oracle Cloud (Always Free)

This guide puts CodeAnatomy on a free Oracle Cloud server with a free domain and automatic HTTPS. Afterwards it runs 24/7 without your laptop.

```
Internet ──HTTPS──▶ Caddy (:443) ──▶ web (Next.js) ──internal──▶ api ──▶ db, redis
                                                               worker ─┘
```
Only Caddy is reachable from the internet. The API, database and Redis stay on Docker's private network.

**Time:** about 45 minutes, most of it waiting for builds.
**You need:** a card for Oracle's sign-up verification (Always Free resources aren't charged), an SSH client (built into Windows 10/11 PowerShell), and a GitHub account.

> Oracle changes its free-tier terms from time to time. In mid-2026 the Always Free Arm allowance was reported to be 2 OCPUs / 12 GB RAM. Check the current limits on Oracle's Free Tier page and stay within them.

---

## 1. Create the Oracle Cloud account
1. Sign up at **cloud.oracle.com/free**.
2. Choose your **home region** carefully. It can't be changed later, and free Arm servers are often out of capacity in popular regions. A region near Pakistan (e.g. *UAE East (Dubai)*, *India West (Mumbai)*, *Saudi Arabia West (Jeddah)*) keeps the site fast for you.

## 2. Create the server
**Compute → Instances → Create instance**
1. **Name:** `codeanatomy`
2. **Image:** *Change image* → **Canonical Ubuntu 24.04** (pick the build for Arm/aarch64).
3. **Shape:** *Change shape* → **Ampere** → `VM.Standard.A1.Flex` → **2 OCPUs, 12 GB memory** (or whatever the current Always Free limit is).
4. **Networking:** keep the default VCN and make sure **Assign a public IPv4 address** is on.
5. **SSH keys:** *Generate a key pair for me* → **download the private key** (e.g. `codeanatomy.key`). Without it you can't log in.
6. **Boot volume:** 100 GB is plenty (the free allowance covers 200 GB total).
7. **Create**, then copy the **Public IP address** from the instance page.

**"Out of capacity"?** Try another *availability domain* in the same form, try 1 OCPU / 6 GB, or retry later. Capacity frees up often.

## 3. Open ports 80 and 443 in Oracle's network
**Networking → Virtual cloud networks → (your VCN) → Security Lists → Default Security List → Add Ingress Rules**

| Source CIDR | IP protocol | Destination port |
|---|---|---|
| `0.0.0.0/0` | TCP | `80` |
| `0.0.0.0/0` | TCP | `443` |

(Port 22 for SSH is already open by default.) The setup script opens the same ports in the server's own firewall.

## 4. Get a free domain (DuckDNS)
HTTPS needs a domain name.
1. Go to **duckdns.org** and sign in (e.g. with GitHub).
2. Add a subdomain, e.g. `mycodeanatomy` → you get `mycodeanatomy.duckdns.org`.
3. Put your server's **public IP** in the *current ip* box → **update ip**.

(Any domain you own works too: create an `A` record pointing at the server's IP.)

## 5. Log in to the server (from Windows PowerShell)
```powershell
# one-time: restrict the key file's permissions, or SSH refuses to use it
icacls "C:\path\to\codeanatomy.key" /inheritance:r /grant:r "$($env:USERNAME):(R)"

ssh -i "C:\path\to\codeanatomy.key" ubuntu@YOUR_SERVER_IP
```
Type `yes` the first time. You're now on the server.

## 6. Put the code on the server
**Option A — GitHub (recommended, makes updates easy).** Push the project to a GitHub repository from your laptop, then on the server:
```bash
git clone https://github.com/adilryk/Codex.git codeanatomy
cd codeanatomy
```
For a **private** repo, GitHub will ask for a username and a *personal access token* (GitHub → Settings → Developer settings → Fine-grained tokens, read access to that repo) instead of your password.

**Option B — copy directly from your laptop** (run in PowerShell on your laptop, not on the server):
```powershell
scp -i "C:\path\to\codeanatomy.key" -r "C:\Users\sohail computer\Downloads\Codex-main\Codex-main" ubuntu@YOUR_SERVER_IP:~/codeanatomy
```
Then on the server: `cd ~/codeanatomy`.

## 7. Run the setup script
On the server, inside the project folder:
```bash
bash scripts/deploy-oracle.sh
```
It installs Docker, opens the firewall, and asks for:
- **your domain** (e.g. `mycodeanatomy.duckdns.org`)
- **an email** (Let's Encrypt sends certificate notices there)
- **an OpenAI API key** (optional; press Enter for the free offline mode)

It then builds and starts everything. The first build takes 5–15 minutes on the Arm server. When it prints **Done**, open:

**https://mycodeanatomy.duckdns.org**

The first page load can take a few seconds while Caddy fetches the HTTPS certificate.

---

## Everyday commands (on the server, in the project folder)
```bash
P="docker compose -f docker-compose.yml -f docker-compose.prod.yml"
$P ps                      # status of all containers
$P logs -f api worker      # backend logs (Ctrl+C to stop following)
$P logs -f caddy           # HTTPS / certificate logs
$P restart api worker      # after editing .env
git pull && $P up -d --build   # deploy a new version
$P down                    # stop (data is kept)
```
Everything restarts automatically when the server reboots.

## Back up the database
```bash
P="docker compose -f docker-compose.yml -f docker-compose.prod.yml"
$P exec -T db pg_dump -U codeviva codeviva | gzip > backup-$(date +%F).sql.gz
```
Copy backups off the server, e.g. `scp` them to your laptop.

## Costs and safety
- **Stay within the Always Free limits** (Arm OCPUs/RAM, 200 GB block storage). In *Billing → Budgets*, create a budget of 1 USD with an email alert, so you hear about any charge immediately.
- **Oracle may reclaim Always Free instances it considers idle.** Read the current policy in Oracle's Free Tier docs. A public demo with visitors usually stays active.
- **If you add an LLM key, the public spends it.** Keep `DAILY_TOKEN_BUDGET` modest (it applies per visitor per day), set a monthly spending limit in your OpenAI/Anthropic account, and set `GLOBAL_KILL_SWITCH=true` in `.env` to stop all LLM spending instantly (then `$P restart api worker`).
- `.env` contains secrets: never commit it. The script sets it to `chmod 600`.
- Optional hardening: `sudo apt install unattended-upgrades` for automatic security updates.

## Troubleshooting
| Symptom | Fix |
|---|---|
| Browser can't connect at all | Check step 3 (Oracle ingress rules for 80/443) and that DuckDNS shows the right IP. |
| Certificate / "not secure" warning | DNS must point at the server *before* Caddy can get a certificate. Fix DNS, then `$P restart caddy` and check `$P logs caddy`. |
| `502 Bad Gateway` right after start | The web app is still starting. Wait a minute; check `$P ps`. |
| `required variable DOMAIN/ACME_EMAIL is missing` | Fill them in `.env` (or re-run the setup script). |
| Build fails on the Arm server | Copy the last 30 lines of the error and ask for help. The images haven't been built on Arm before. |
| "Repository not found" when analysing a repo | The server needs outbound internet to GitHub; check the VCN has an internet gateway (the default wizard VCN does). |
