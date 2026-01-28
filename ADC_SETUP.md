# Quick Fix: Use Your User Credentials Instead

## Problem

Your organization blocks service account key creation for security.

## ✅ Solution: Use Application Default Credentials (ADC)

Instead of service account keys, use your own authenticated Google account.

## 🚀 Setup (One Time)

```bash
# Make sure you're in the project directory
cd ~/code_artifacts/aiscale-drive
source venv/bin/activate

# Run the ADC setup script
bash setup_adc_auth.sh
```

This will:
1. Check your gcloud authentication
2. Set up Application Default Credentials
3. Allow scripts to use your user account

## 📝 Then Update Your Workflow

### Old Way (doesn't work for you):
```bash
python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json
```

### New Way (use this):
```bash
python gdrive_indexer.py
```

The scripts will automatically detect and use your user credentials!

## 🔄 Updated Commands

```bash
# 1. Setup ADC (one time)
bash setup_adc_auth.sh

# 2. Index Google Drive (no --gdrive-credentials needed!)
python gdrive_indexer.py

# 3. Process files
python gdrive_processor.py --batch-size 10

# 4. Monitor progress
python monitor.py
```

## ⚠️ Important Notes

1. **Access:** The scripts will have access to whatever Google Drive files your user account can access
2. **Permissions:** No need to share folders with service account - using your own account
3. **Security:** Uses OAuth tokens instead of static keys (more secure!)
4. **Refresh:** Credentials automatically refresh when needed

## 🎯 Complete Workflow

```bash
# 1. Activate virtual environment
source venv/bin/activate

# 2. Setup ADC (one time)
bash setup_adc_auth.sh

# 3. Create .env file (Snowflake credentials only)
cp .env.example .env
nano .env
# Edit with your Snowflake credentials (remove GDRIVE_CREDENTIALS_PATH line)

# 4. Run database setup in Snowflake
cat setup_database.sql

# 5. Index Google Drive
python gdrive_indexer.py

# 6. Test processing
python gdrive_processor.py --batch-size 5

# 7. Monitor
python monitor.py

# 8. Setup automation (cron will use ADC too)
bash setup_cron.sh
```

## 🗑️ Clean Up (Optional)

If you don't need the failed service account anymore:

```bash
gcloud iam service-accounts delete gdrive-lead-extractor@ai-gdrive-lead-extractor.iam.gserviceaccount.com --project=ai-gdrive-lead-extractor
```

---

## Why This Works

Application Default Credentials (ADC) is Google's recommended authentication method:
- ✅ No static keys to manage
- ✅ Automatic token refresh
- ✅ Works with your existing gcloud authentication
- ✅ More secure than service account keys
- ✅ Organization policy compliant

Your organization actually has good security practices! They're enforcing the use of ADC over static keys.
