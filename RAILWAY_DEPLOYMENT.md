# Railway Deployment Guide

## 🚀 Deploy AI GDrive Lead Extraction to Railway

This guide will help you deploy your lead extraction system to Railway for 24/7 automated processing.

---

## 📋 Prerequisites

1. **Railway Account** - Sign up at [railway.app](https://railway.app)
2. **GitHub Repository** - Push this code to a GitHub repo
3. **Snowflake Database** - Already set up
4. **GLM API Key** - Already have this

---

## 🛠️ Deployment Steps

### Step 1: Push Code to GitHub

```bash
# Initialize git repo (if not already done)
git init

# Add all files
git add .

# Commit
git commit -m "Add Railway deployment configuration"

# Push to GitHub
git remote add origin <your-github-repo-url>
git push -u origin main
```

### Step 2: Create Railway Project

1. Go to [railway.app](https://railway.app)
2. Click **"New Project"**
3. Click **"Deploy from GitHub repo"**
4. Select your repository
5. Railway will automatically detect the Dockerfile and deploy

### Step 3: Configure Environment Variables

In Railway dashboard, go to **Variables** tab and add these:

**Required:**
```
SNOWFLAKE_ACCOUNT=your_account
SNOWFLAKE_USER=your_user
SNOWFLAKE_PASSWORD=your_password
SNOWFLAKE_ROLE=ACCOUNTADMIN
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=CRM_DB
SNOWFLAKE_SCHEMA=PUBLIC
GLM_API_KEY=your_glm_api_key
```

**Optional:**
```
SCAN_INTERVAL=60  # Scan every 60 seconds (default)
```

### Step 4: Add Persistent Volume (for uploaded files)

1. Go to **Variables** tab
2. Click **"New Variable"**
3. Select **"Volume"**
4. Mount path: `/app/data`
5. Size: 1GB (or more based on your needs)

This ensures your uploaded files persist across deployments.

---

## 📤 How to Upload Files for Processing

### Option 1: Railway Volume (Recommended)

1. Go to your Railway project
2. Click on the **"Volumes"** tab
3. Use the Railway file uploader or drag-and-drop files
4. Files are automatically detected and processed

### Option 2: Railway CLI

Install Railway CLI:
```bash
npm install -g @railway/cli
```

Upload files:
```bash
# Login
railway login

# Select your project
railway link

# Upload a file
railway upload ./your-file.csv --path /app/data/your-file.csv
```

### Option 3: Mount as Volume in Dashboard

1. Go to Railway dashboard
2. Your service → **Settings** → **Volumes**
3. Add volume at `/app/data`
4. Use Railway's file upload feature or SCP to upload files

---

## 🔍 Monitor Your Worker

### View Logs

In Railway dashboard:
1. Go to your project
2. Click on your service
3. Click **"Logs"** tab
4. See real-time processing logs

### Example Log Output:

```
2024-01-08 00:30:15 - __main__ - INFO - 🚀 Railway Worker - AI GDrive Lead Extraction
2024-01-08 00:30:15 - __main__ - INFO - ✅ Data directory ready: /app/data
2024-01-08 00:30:15 - __main__ - INFO - ✅ Processor initialized
2024-01-08 00:30:15 - __main__ - INFO - 🔄 Starting worker loop...
2024-01-08 00:31:00 - __main__ - INFO - 📁 Found 1 new file(s) to process
2024-01-08 00:31:05 - __main__ - INFO - ✅ Processed 758 leads from leads.csv
```

---

## 📊 Check Database

Query your Snowflake database to see processed leads:

```sql
-- Recent leads
SELECT FIRST_NAME, LAST_NAME, CONTACT_EMAIL, PHONE, ROLE, CREATED_AT
FROM LEADS
WHERE SOURCE = 'ai_local'
ORDER BY CREATED_AT DESC
LIMIT 10;

-- Count by status
SELECT STATUS, COUNT(*) as count
FROM LEADS
GROUP BY STATUS;

-- Files processed
SELECT DISTINCT SOURCE_FILE, COUNT(*) as leads
FROM LEADS
WHERE SOURCE_FILE IS NOT NULL
GROUP BY SOURCE_FILE
ORDER BY CREATED_AT DESC;
```

---

## ⚙️ Configuration

### Scan Interval

Adjust how often the worker scans for new files:

```
SCAN_INTERVAL=120  # Scan every 2 minutes
```

### Memory/CPU Allocation

In Railway dashboard:
1. Go to your service
2. Click **Settings**
3. Adjust **RAM** and **CPU** based on your needs
4. Recommended: 512MB RAM, 0.5 CPU for small batches
5. For large files: 1GB RAM, 1 CPU

---

## 🔄 Automatic Restart

The worker is configured to:
- ✅ Automatically restart on failure
- ✅ Continue from where it left off
- ✅ Track processed files to avoid duplicates
- ✅ Retry failed files on next scan

---

## 📈 Scaling

If you need to process many files:

1. **Increase scan interval** to reduce overhead
2. **Add more workers** (deploy multiple services)
3. **Use Railway's autoscaling** for automatic scaling

---

## 🐛 Troubleshooting

### Worker not processing files?

1. Check logs in Railway dashboard
2. Verify environment variables are set
3. Ensure files are in `/app/data` volume
4. Check Snowflake connection

### Out of memory?

1. Increase RAM in service settings
2. Process smaller batches
3. Clear processed files list

### Files not being detected?

1. Check file extension is supported
2. Verify file is in correct directory
3. Check file permissions

---

## 💡 Best Practices

1. **Upload files in batches** - Don't upload 100+ files at once
2. **Monitor logs regularly** - Catch errors early
3. **Set up alerts** - Railway can notify you on failures
4. **Test locally first** - Verify files work before uploading
5. **Clean up old files** - Remove processed files periodically

---

## 📞 Support

If you need help:
- Railway docs: [docs.railway.app](https://docs.railway.app)
- Check logs in Railway dashboard
- Verify all environment variables are set

---

## ✅ Checklist Before Deploying

- [ ] Code pushed to GitHub
- [ ] All environment variables configured
- [ ] Volume mounted at `/app/data`
- [ ] Tested locally with sample files
- [ ] Snowflake connection verified
- [ ] GLM API key valid
- [ ] Sufficient RAM/CPU allocated

---

**Deploy time:** ~5-10 minutes
**Cost:** Free tier available, then $5-20/month depending on usage

🎉 **Your worker is now running 24/7 on Railway!**
