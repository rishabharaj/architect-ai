# Deploy Architect AI Backend on Your Frankfurt Oracle ARM VPS

Runs **FastAPI + persistent PostgreSQL + local Ollama (`qwen2.5:3b` Q4) + Caddy auto-HTTPS** in Docker Compose, keeping the Next.js frontend on **Vercel** (`https://architectai.qzz.io`).

Caddy binds explicitly to `BIND_IP=10.0.0.86` (`enp0s6`) so `tailscale0:443` stays completely untouched.

## 1. One-Time DNS & Firewall Setup
1. **DNS**: Add an `A` record: `api.architectai.qzz.io` → your Frankfurt VPS **public IP**.
2. **Oracle Cloud Console**: In your VCN Security List (or NSG), allow ingress TCP **`80`** and **`443`** from `0.0.0.0/0`.
3. **Ubuntu firewall** (in Termius):
   ```bash
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save || true
   ```
   *(If you use `ufw` instead, run `sudo ufw allow 80/tcp && sudo ufw allow 443/tcp`.)*

## 2. Clone & Configure (in Termius)
```bash
git clone https://github.com/rishabharaj/architect-ai.git
cd architect-ai/deploy
cp .env.vps.example .env

# Generate strong random secrets for Postgres & JWT
sed -i "s|change-me-strong-db-password|$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')|" .env
sed -i "s|change-me-strong-jwt-secret-key|$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')|" .env

# Edit .env to add your FIREWORKS_API_KEY (used for generate_guide & fallback)
nano .env
```

*(Optional safety swapfile — recommended when running local Ollama on 11 GB RAM with 0 B swap:)*
```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 3. Start the Stack & Pull the Local Model
```bash
docker compose -f docker-compose.vps.yml --env-file .env up -d --build
# Pull Qwen 2.5 3B (Q4 ~1.9 GB download, fits easily in 8.7 GB available RAM)
docker compose -f docker-compose.vps.yml exec ollama ollama pull qwen2.5:3b
```

Verify from Termius:
```bash
curl -s https://api.architectai.qzz.io/health | python3 -m json.tool
curl -s https://api.architectai.qzz.io/api/metrics | python3 -m json.tool
```

## 4. Point Vercel Frontend to Your Frankfurt VPS
In **Vercel Project → Settings → Environment Variables**, add:
- `NEXT_PUBLIC_API_URL` = `https://api.architectai.qzz.io`

Redeploy on Vercel. Your frontend ([src/lib/api.ts](../src/lib/api.ts)) will call `https://api.architectai.qzz.io` directly from the browser (with CORS already restricted to `https://architectai.qzz.io`), bypassing Vercel's serverless Python hop and avoiding any conflict with `vercel.json` rewrites!

*(Note: if you want to remove the unused Vercel Python function entirely once verified, you can remove `vercel.json` and `api/index.py` and set `BACKEND_URL=https://api.architectai.qzz.io` instead.)*

## 5. (Later) Swap In Your Kaggle Fine-Tuned Model
Once you train a LoRA adapter on Kaggle and merge/quantize to `architect-ai-q4.gguf`:
```bash
# Copy GGUF into the ollama volume and register it with a Modelfile
docker compose -f docker-compose.vps.yml cp architect-ai-q4.gguf ollama:/tmp/
docker compose -f docker-compose.vps.yml exec ollama sh -c \
  'printf "FROM /tmp/architect-ai-q4.gguf\n" > /tmp/Modelfile && ollama create architect-ai -f /tmp/Modelfile'
# Update .env: FIREWORKS_FAST_MODEL=architect-ai
docker compose -f docker-compose.vps.yml --env-file .env up -d api
```
