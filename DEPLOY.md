# Deploying Idearium on a Hetzner VPS

## 1. VPS Requirements

- **Minimum:** CX22 (2 vCPU, 4 GB RAM) — enough for Whisper `small` + Gemini
- **Recommended:** CX32 (4 vCPU, 8 GB RAM) — comfortable for Whisper `medium`
- **OS:** Ubuntu 24.04

## 2. Server Setup

```bash
# Connect to your VPS
ssh root@YOUR_VPS_IP

# Update and install Docker
apt update && apt upgrade -y
curl -fsSL https://get.docker.com | sh

# Create a non-root user (optional but recommended)
adduser idearium
usermod -aG docker idearium
su - idearium
```

## 3. Deploy the Bot

```bash
# Clone the repo (or scp the project)
git clone git@github.com:YOUR_USER/idearium.git
cd idearium

# Create .env from the template
cp .env.example .env
nano .env   # Fill in your secrets

# For VPS deployment, use these settings in .env:
#   AI_PROVIDER=gemini
#   WHISPER_MODEL=small          (less RAM; use medium on CX32+)
#   OBSIDIAN_VAULT_PATH=/data/vault  (already set by docker-compose)

# Create the vault folder on the host
mkdir -p vault

# Build and start
docker compose up -d --build

# Check logs
docker compose logs -f
```

## 4. Useful Commands

```bash
# Restart after a code change
docker compose up -d --build

# Stop the bot
docker compose down

# View live logs
docker compose logs -f idearium

# Enter the container for debugging
docker exec -it idearium-bot bash
```

## 5. Sync the Vault to Your Mac

The vault lives in `./vault/` on the VPS. Options to sync with Obsidian on your Mac:

### Option A: Syncthing (recommended, real-time, free)
Install Syncthing on both machines and share the vault folder.

### Option B: rsync cron job
```bash
# On your Mac, pull notes every 5 minutes:
*/5 * * * * rsync -avz idearium@YOUR_VPS_IP:~/idearium/vault/ ~/path/to/obsidian-vault/
```

### Option C: Git-based sync
Add a cron job on the VPS that commits and pushes new notes to a separate repo.

## 6. Auto-restart on Reboot

Docker's `restart: unless-stopped` handles container crashes.
To ensure Docker starts on boot:

```bash
sudo systemctl enable docker
```

## 7. Updates

```bash
cd ~/idearium
git pull
docker compose up -d --build
```
