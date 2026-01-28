# 🚀 Quick Start: Deploy to Railway

## 1. Push to GitHub (5 minutes)

```bash
# From your project directory
git add .
git commit -m "Add Railway deployment"
git push origin main
```

## 2. Deploy on Railway (3 minutes)

1. Go to **https://railway.app/new**
2. Click **"Deploy from GitHub repo"**
3. Select this repository
4. Railway will auto-detect and deploy ✅

## 3. Add Environment Variables (2 minutes)

In Railway dashboard, add these variables:

**Required:**
- `SNOWFLAKE_ACCOUNT` = your account
- `SNOWFLAKE_USER` = your username
- `SNOWFLAKE_PASSWORD` = your password
- `GLM_API_KEY` = your API key

**Optional:**
- `SCAN_INTERVAL` = 60 (seconds between scans)

## 4. Add Volume for Files (1 minute)

1. Go to **Variables** → **New Variable**
2. Select **"Volume"**
3. Mount path: `/app/data`
4. Size: 1GB

## 5. Upload Files & Start Processing!

### Upload via Railway Dashboard:
- Go to **Volumes** tab
- Drag & drop CSV/PDF files
- Worker auto-detects and processes

### Upload via CLI:
```bash
npm install -g @railway/cli
railway login
railway link
railway upload ./your-file.csv --path /app/data/
```

---

## 📊 Monitor Processing

**View Logs:**
Railway Dashboard → Your Service → **Logs** tab

**Check Database:**
```sql
SELECT COUNT(*) FROM LEADS WHERE SOURCE = 'ai_local';
```

---

## ✅ Done!

Your worker is now:
- ✅ Running 24/7 on Railway
- ✅ Scanning `/app/data` every 60 seconds
- ✅ Auto-processing new files
- ✅ Storing leads in Snowflake
- ✅ Will restart if it crashes

**Cost:** Free tier available, then ~$5-20/month

**Time:** ~10 minutes total 🎉
