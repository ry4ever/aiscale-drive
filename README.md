# AI GDrive Lead Extraction System

Automatically extract lead contact information from your Google Drive documents and store them in Snowflake CRM.

## 🎯 What It Does

1. **Indexes all files** in your Google Drive (PDFs, Google Docs, spreadsheets, etc.)
2. **Processes files incrementally** via automated cron jobs
3. **Extracts lead information**: emails, company names, context
4. **Stores in Snowflake** with `SOURCE='ai_gdrive'`
5. **Handles duplicates** intelligently by updating existing leads

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Phase 1: Google Drive Indexing (One-Time)                  │
│  - Crawls entire Google Drive                                │
│  - Catalogs ALL files (metadata only)                       │
│  - Stores in GDRIVE_FILES table with STATUS='pending'       │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│  Phase 2: Incremental Processing (Cron Job)                 │
│  - Processes N files per hour                               │
│  - Downloads content                                         │
│  - Extracts leads (emails, companies)                        │
│  - Stores in LEADS table                                    │
│  - Marks file as STATUS='processed'                         │
└─────────────────────────────────────────────────────────────┘
```

## 📋 Prerequisites

- **Python 3.8+**
- **Google Cloud account** (free tier works)
- **Snowflake database** with LEADS table
- **Service account access** to Google Drive

## 🚀 Quick Start

### Step 1: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 2: Set Up Google Cloud Project

```bash
bash setup_gcp.sh
```

This will:
- Create a Google Cloud project
- Enable Drive API
- Create service account
- Download credentials JSON

**Manual step required:**
Share your Google Drive folders with the service account email displayed at the end of setup.

### Step 3: Set Up Database

Run the SQL script in Snowflake:

```bash
# Copy and run in Snowflake worksheet
cat setup_database.sql
```

### Step 4: Configure Environment

```bash
cp .env.example .env
# Edit .env with your credentials
nano .env
```

Required settings:
```bash
SNOWFLAKE_ACCOUNT=your_account
SNOWFLAKE_USER=your_user
SNOWFLAKE_PASSWORD=your_password
GDRIVE_CREDENTIALS_PATH=/path/to/gdrive-credentials.json
```

### Step 5: Index Google Drive

```bash
python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json
```

This will scan your entire Google Drive and catalog all files.

### Step 6: Test Processing

```bash
python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 5
```

### Step 7: Setup Automation

```bash
bash setup_cron.sh
```

This will install a cron job to process files every hour.

### Step 8: Monitor Progress

```bash
python monitor.py
```

## 📁 File Structure

```
aiscale-drive/
├── .env.example                 # Configuration template
├── .gitignore                   # Security exclusions
├── requirements.txt             # Python dependencies
│
├── setup_gcp.sh                 # Google Cloud setup script
├── setup_database.sql           # Snowflake schema
├── setup_cron.sh                # Cron job installer
│
├── gdrive_indexer.py            # Phase 1: Index all files
├── gdrive_processor.py          # Phase 2: Incremental processor
├── monitor.py                   # Progress monitoring
│
└── README.md                    # This file
```

## 📊 Database Schema

### GDRIVE_FILES Table

Tracks which files have been processed:

```sql
CREATE TABLE GDRIVE_FILES (
    ID VARCHAR(36) PRIMARY KEY,           -- Google Drive file ID
    NAME VARCHAR(500),                    -- File name
    MIME_TYPE VARCHAR(200),               -- File type (PDF, Doc, etc.)
    WEB_VIEW_LINK VARCHAR(1000),          -- URL to file
    MODIFIED_TIME TIMESTAMP,             -- Last modification
    SIZE_BYTES NUMBER,                    -- File size

    -- Processing status
    STATUS VARCHAR(20),                   -- 'pending', 'processing', 'processed', 'failed'
    LEADS_FOUND NUMBER DEFAULT 0,         -- How many leads extracted
    ERROR_MESSAGE VARCHAR(1000),          -- If failed

    -- Tracking
    INDEXED_AT TIMESTAMP,                 -- When added to system
    PROCESSED_AT TIMESTAMP,               -- When extraction completed
    LAST_RETRY_AT TIMESTAMP,              -- For failed files
    ...
);
```

### LEADS Table Enhancement

All GDrive leads have:
- `SOURCE = 'ai_gdrive'`
- `AI_CONTEXT` with source file information

Example:
```json
{
  "source": "ai_gdrive",
  "source_file": "contacts.pdf",
  "source_file_id": "1AbCdEf...",
  "source_file_url": "https://drive.google.com/...",
  "extracted_at": "2025-01-03T15:45:00Z",
  "extraction_context": "Contact John at john@acme..."
}
```

## 🎯 What Gets Extracted

| Field | Description | Example |
|-------|-------------|---------|
| **email** | Email address (regex match) | `john@acme.com` |
| **company_name** | Company (from context or domain) | `Acme Corp` |
| **context** | Surrounding text (200 chars) | "Contact John Smith at john..." |
| **source_file** | Original document name | `contacts.pdf` |
| **source_file_id** | Google Drive file ID | `1XyZ123...` |
| **source_file_url** | Link to document | `https://drive.google.com/...` |

## 🔁 Duplicate Handling

When duplicate emails are found:

1. **If exists from different source:**
   - Update `AI_CONTEXT` with GDrive source info
   - Keep original `SOURCE`
   - Update `UPDATED_AT` timestamp

2. **If exists from ai_gdrive:**
   - Skip (already extracted)

3. **If new:**
   - Create lead with `SOURCE='ai_gdrive'`
   - Set `STATUS='new'`
   - Set `LEAD_SCORE=50` (default)

## 📈 Monitoring Commands

### View Progress

```bash
python monitor.py
```

Output:
```
📁 File Processing Status
======================================================================
  Total files: 5,432

  pending         4,500       [███████████████████████████████] 82.8%
  processed         932       [████                            ] 17.2%

  Progress: 932 / 5,432 files processed (17.2%)
  Remaining: 4,500 files
```

### Query GDrive Leads

```sql
-- All GDrive leads
SELECT * FROM LEADS WHERE SOURCE = 'ai_gdrive';

-- Leads per document
SELECT
    PARSE_JSON(AI_CONTEXT):source_file::string as document,
    COUNT(*) as leads
FROM LEADS
WHERE SOURCE = 'ai_gdrive'
GROUP BY document
ORDER BY leads DESC;
```

### Re-process Failed Files

```sql
UPDATE GDRIVE_FILES
SET STATUS = 'pending'
WHERE STATUS = 'failed';
```

## ⚙️ Configuration

### Batch Size

Control how many files are processed per run:

```bash
# In .env
BATCH_SIZE=20

# Or override via CLI
python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 20
```

### Processing Frequency

Edit cron job:

```bash
crontab -e

# Process every 30 minutes
*/30 * * * * cd /path/to/aiscale-drive && python3 gdrive_processor.py ...

# Process every 6 hours
0 */6 * * * cd /path/to/aiscale-drive && python3 gdrive_processor.py ...
```

## 🔐 Security Best Practices

1. **Never commit credentials:**
   ```bash
   .gitignore includes:
   .env
   gdrive-credentials.json
   *.json
   ```

2. **Use environment variables:**
   - Store credentials in `.env`
   - Never hardcode in scripts

3. **Limit service account access:**
   - Only grant `drive.readonly` scope
   - Share only necessary folders
   - Rotate keys periodically

4. **File permissions:**
   ```bash
   chmod 600 gdrive-credentials.json
   chmod 600 .env
   ```

## 🐛 Troubleshooting

### Issue: "No files found"

**Cause:** Service account can't access Drive

**Solution:**
1. Verify service account email: `cat gdrive-credentials.json | grep client_email`
2. Share folders with service account
3. Check folder permissions in Google Drive

### Issue: "API quota exceeded"

**Cause:** Too many requests

**Solution:**
1. Reduce batch size: `BATCH_SIZE=5`
2. Increase cron interval
3. Add delay in processor: `--delay 2.0`

### Issue: "Files stuck in 'processing' status"

**Cause:** Process crashed mid-batch

**Solution:**
```sql
-- Reset stuck files
UPDATE GDRIVE_FILES
SET STATUS = 'pending'
WHERE STATUS = 'processing'
  AND PROCESSED_AT IS NULL
  AND INDEXED_AT < DATEADD(hour, -2, CURRENT_TIMESTAMP());
```

## 📊 Performance

### Processing Speed

| Document Type | Avg Size | Scan Time |
|---------------|----------|-----------|
| Text file | 10 KB | ~1 second |
| PDF | 1 MB | ~2-3 seconds |
| Google Doc | 5 pages | ~1 second |
| Spreadsheet | 100 rows | ~2 seconds |

### Estimated Completion

- **1,000 files @ 10/hour** = ~4 days
- **10,000 files @ 10/hour** = ~40 days

**Optimization:** Increase batch size to 50-100 for faster completion.

## 🎯 Supported File Types

| File Type | MIME Type | Scan Support |
|-----------|-----------|--------------|
| PDF | `application/pdf` | ✅ Yes |
| Google Docs | `application/vnd.google-apps.document` | ✅ Yes |
| Google Sheets | `application/vnd.google-apps.spreadsheet` | ✅ Yes |
| Text files | `text/plain` | ✅ Yes |
| Word (DOCX) | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | ✅ Yes |
| Excel (XLSX) | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` | ✅ Yes |
| CSV | `text/csv` | ✅ Yes |
| RTF | `application/rtf` | ✅ Yes |
| Images | `image/*` | ❌ No (OCR not implemented) |

## 📚 Additional Resources

- **Google Drive API**: https://developers.google.com/drive/api
- **Snowflake Python Connector**: https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-example
- **Setup Guide**: See `setup_gcp.sh` for automated setup

## 🎉 Success Metrics

Track these metrics:

1. **Indexing completeness:**
   - All files in GDRIVE_FILES with STATUS='pending' or 'processed'

2. **Extraction rate:**
   - Leads per file (average: 2-5)
   - Files processed per day

3. **Lead quality:**
   - Valid emails (95%+)
   - Company names detected (70%+)
   - Duplicate rate (<10%)

4. **System health:**
   - Failed files (<5%)
   - API quota usage (<80%)

## 🔄 Workflow Summary

```
1. setup_gcp.sh           → Create Google Cloud project + service account
2. Share Drive folders    → Grant service account access
3. setup_database.sql     → Create GDRIVE_FILES table
4. Configure .env         → Set credentials
5. gdrive_indexer.py      → Index all files (one-time)
6. gdrive_processor.py    → Process files incrementally
7. setup_cron.sh          → Automate with cron job
8. monitor.py             → Track progress
```

## 📞 Support

For issues or questions:
1. Check troubleshooting section
2. Review logs: `/var/log/gdrive-extractor/processor.log`
3. Run monitor: `python monitor.py`

---

**Version:** 1.0
**Last Updated:** January 2025
**License:** MIT
