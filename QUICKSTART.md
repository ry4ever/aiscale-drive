# Quick Start Guide - AI GDrive Lead Extraction System

## ✅ Status

- ✅ Virtual environment created: `venv/`
- ✅ Dependencies installed

## 🚀 Next Steps

### Step 1: Set Up Google Cloud Project

```bash
# Activate virtual environment
source venv/bin/activate

# Run setup script
bash setup_gcp.sh
```

**IMPORTANT:** After the script completes, you'll see a service account email.
Share your Google Drive folders with this email address!

### Step 2: Configure Environment

```bash
# Create .env file from template
cp .env.example .env

# Edit with your credentials
nano .env
```

Add your Snowflake credentials:
```bash
SNOWFLAKE_ACCOUNT=SFDCVBM-GB01813
SNOWFLAKE_USER=ROUEYECPOT
SNOWFLAKE_PASSWORD=your_password_here
SNOWFLAKE_ROLE=ACCOUNTADMIN
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=CRM_DB
SNOWFLAKE_SCHEMA=PUBLIC

GDRIVE_CREDENTIALS_PATH=/home/roueyecpot/code_artifacts/aiscale-drive/gdrive-credentials.json
```

### Step 3: Set Up Snowflake Database

Run these SQL commands in your Snowflake worksheet:

```bash
cat setup_database.sql
```

Copy and run in Snowflake.

### Step 4: Index Google Drive

```bash
# Make sure virtual environment is active
source venv/bin/activate

# Run indexer (Phase 1)
python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json
```

This will scan your entire Google Drive and catalog all files.

### Step 5: Test Processing

```bash
# Test with small batch (Phase 2)
python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 5
```

### Step 6: Monitor Progress

```bash
python monitor.py
```

### Step 7: Setup Automation (Optional)

```bash
bash setup_cron.sh
```

This will process files every hour automatically.

## 📝 Important Notes

### Always Activate Virtual Environment First

```bash
source venv/bin/activate
```

Your prompt will change to show `(venv)`:
```
(venv) roueyecpot@penguin:~/code_artifacts/aiscale-drive$
```

### Deactivate When Done

```bash
deactivate
```

### Virtual Environment Already Detected

The `setup_cron.sh` script automatically detects and uses the virtual environment.

## 📊 System Workflow

```
1. setup_gcp.sh          → Create GCP project + service account
2. Share Drive folders   → Grant service account access
3. Configure .env        → Set credentials
4. Run SQL in Snowflake  → Create GDRIVE_FILES table
5. gdrive_indexer.py     → Index all files (one-time)
6. gdrive_processor.py   → Process files incrementally
7. setup_cron.sh         → Automate with cron
8. monitor.py            → Track progress
```

## 🔍 Troubleshooting

### "ModuleNotFoundError"

```bash
# Make sure virtual environment is activated
source venv/bin/activate
```

### "externally-managed-environment"

```bash
# Always use the virtual environment
source venv/bin/activate
pip install [package]
```

### Check What's Installed

```bash
source venv/bin/activate
pip list
```

## 📖 Full Documentation

See `README.md` for complete documentation.

## 🎯 Commands Reference

```bash
# Activate environment
source venv/bin/activate

# Index Google Drive
python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json

# Process files
python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 10

# Monitor progress
python monitor.py

# Setup automation
bash setup_cron.sh

# View logs
tail -f /var/log/gdrive-extractor/processor.log

# View cron jobs
crontab -l
```

---

**You're ready to go!** Start with Step 1 above. 🚀
