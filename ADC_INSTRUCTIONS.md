# Solution: Use Your User Credentials Instead of Service Account Keys

## ❌ What Happened

Your organization has a security policy that **blocks service account key creation**. This is actually a good security practice!

Error message:
```
ERROR: Key creation is not allowed on this service account.
type: constraints/iam.disableServiceAccountKeyCreation
```

## ✅ The Solution

I've updated all the scripts to support **Application Default Credentials (ADC)**, which uses your own authenticated Google account instead of service account keys.

## 🚀 New Setup Instructions

### Step 1: Setup ADC (One Time)

```bash
cd ~/code_artifacts/aiscale-drive
source venv/bin/activate
bash setup_adc_auth.sh
```

This will open a browser window for you to authenticate.

### Step 2: Configure .env (Snowflake Only)

```bash
cp .env.example .env
nano .env
```

Add your Snowflake credentials:
```bash
SNOWFLAKE_ACCOUNT=SFDCVBM-GB01813
SNOWFLAKE_USER=ROUEYECPOT
SNOWFLAKE_PASSWORD=your_password
SNOWFLAKE_ROLE=ACCOUNTADMIN
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=CRM_DB
SNOWFLAKE_SCHEMA=PUBLIC
```

**Note:** You can remove the `GDRIVE_CREDENTIALS_PATH` line - it's not needed with ADC!

### Step 3: Run Database Setup in Snowflake

```bash
cat setup_database.sql
```

Copy and run in Snowflake.

### Step 4: Index Your Google Drive

```bash
python gdrive_indexer.py
```

**No `--gdrive-credentials` flag needed!** The script automatically uses your authenticated credentials.

### Step 5: Test Processing

```bash
python gdrive_processor.py --batch-size 5
```

### Step 6: Monitor Progress

```bash
python monitor.py
```

### Step 7: Setup Automation (Optional)

```bash
bash setup_cron.sh
```

The cron job will automatically use ADC.

## 📊 What Changed

### Before (Required Service Account Keys)
```bash
python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json
python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 10
```

### After (Uses Your Account - Much Simpler!)
```bash
python gdrive_indexer.py
python gdrive_processor.py --batch-size 10
```

## 💡 Benefits of Using ADC

1. **No key files to manage** - No security risk of committing keys to Git
2. **More secure** - Uses OAuth tokens that auto-refresh
3. **Organization compliant** - Follows your org's security policies
4. **Simpler** - Uses your existing authenticated Google account
5. **No sharing required** - Scripts access whatever you can access

## 🔐 Security

With ADC:
- ✅ Credentials stored in `~/.config/gcloud/` (managed by gcloud)
- ✅ No static keys to leak
- ✅ Automatic token refresh
- ✅ Same permissions as your user account

## 📝 Quick Command Reference

```bash
# Activate virtual environment
source venv/bin/activate

# Setup ADC (first time only)
bash setup_adc_auth.sh

# Index Google Drive
python gdrive_indexer.py

# Process files
python gdrive_processor.py --batch-size 10

# Monitor progress
python monitor.py

# Setup automation
bash setup_cron.sh

# View logs
tail -f /var/log/gdrive-extractor/processor.log
```

## 🎯 Complete Workflow Summary

```
1. source venv/bin/activate     (Activate virtual environment)
2. bash setup_adc_auth.sh       (Setup authentication - ONE TIME)
3. cp .env.example .env         (Create config file)
4. nano .env                    (Add Snowflake credentials)
5. Run SQL in Snowflake         (cat setup_database.sql)
6. python gdrive_indexer.py     (Index all Drive files)
7. python gdrive_processor.py   (Process files)
8. python monitor.py            (View progress)
9. bash setup_cron.sh           (Setup automation - optional)
```

## 🆘 Troubleshooting

### "Failed to initialize Google Drive with ADC"

```bash
# Run the ADC setup again
bash setup_adc_auth.sh
```

### "No active gcloud authentication"

```bash
# Authenticate with gcloud
gcloud auth login
```

### Want to check what account is authenticated?

```bash
gcloud auth list
```

---

That's it! The scripts now automatically detect whether you're using ADC or service account keys, so they work in both scenarios.
