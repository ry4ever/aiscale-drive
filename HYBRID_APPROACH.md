# Hybrid Lead Extraction Approach

## Overview

The hybrid approach combines the speed of regex extraction with the intelligence of GLM-4.7 LLM to process your Google Drive files efficiently.

### Two-Phase Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│  PHASE 1: Fast Regex Processing (2-4 hours)                     │
│  ─────────────────────────────────────────                      │
│  • Process ALL pending files with regex                         │
│  • Extract emails, basic company info                           │
│  • Speed: ~50 files per batch, 20-30 seconds per batch          │
│  • Result: All files processed, basic lead data                 │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│  PHASE 2: Smart LLM Enhancement (selective, 1-2 hours)          │
│  ─────────────────────────────────────────────────              │
│  • Re-process ONLY high-value files with GLM-4.7                │
│  • Files with 5+ leads (CSV, spreadsheets, business docs)       │
│  • Add enhanced data: names, phones, job titles, confidence     │
│  • Update lead scores based on data quality                     │
└─────────────────────────────────────────────────────────────────┘
```

---

## Phase 1: Fast Regex Processing

**Goal:** Process all 1,800+ pending files quickly with regex extraction.

### What it does:
- Extracts email addresses from all file types
- Identifies company names from email domains
- Stores basic lead information in Snowflake
- Fast processing (2-4 hours for all files)

### Run Phase 1:

```bash
# Option 1: Automated (recommended)
bash run_hybrid_processing.sh --phase1

# Option 2: Manual batches
python3 gdrive_processor.py --no-llm --batch-size 50 --delay 0.2
```

### Expected Results:
- **All files processed:** 1,800+ files → `status='processed'`
- **Basic lead data:** Emails, companies, context
- **Processing time:** 2-4 hours
- **Average:** 50-100 leads per file

---

## Phase 2: Smart LLM Enhancement

**Goal:** Enhance high-value leads with GLM-4.7 for richer data.

### What it does:
- Selectively re-processes files with 5+ leads
- Uses GLM-4.7 to extract enhanced information:
  - Full names
  - Phone numbers
  - Job titles
  - Confidence scores (high/medium/low)
- Updates lead scores based on data quality
- Only processes business-critical files

### File Selection Criteria:
Files are selected for enhancement if they have:
- 5+ leads found, AND
- Are CSV/spreadsheet files, OR
- Have names containing: "lead", "contact", "email", "realestate"

### Run Phase 2:

```bash
# Option 1: Automated (recommended)
bash run_hybrid_processing.sh --phase2

# Option 2: Manual batches
python3 enhance_leads_with_llm.py --batch-size 5
```

### Expected Results:
- **Enhanced leads:** Names, phones, job titles
- **Better scoring:** 80-100 for high-quality leads
- **Processing time:** 1-2 hours (depends on file count)

---

## Quick Start

### Full Hybrid Approach (Recommended)

Run both phases automatically:

```bash
bash run_hybrid_processing.sh
```

This will:
1. Process all pending files with regex (Phase 1)
2. Enhance high-value files with GLM-4.7 (Phase 3)
3. Show final statistics with monitor.py

### Individual Phases

```bash
# Phase 1 only - fast bulk processing
bash run_hybrid_processing.sh --phase1

# Phase 2 only - LLM enhancement
bash run_hybrid_processing.sh --phase2
```

---

## Progress Monitoring

### Check Current Status

```bash
python3 monitor.py
```

This shows:
- Files processed vs. pending
- Total leads extracted
- Processing rate and ETA
- Top files by lead count
- Failed files (if any)

### Monitor Processing Logs

```bash
# If running in background
tail -f /tmp/claude/-home-roueyecpot-code-artifacts-aiscale-drive/tasks/*.output
```

---

## Performance Comparison

| Approach | Time | Data Quality | Files Processed |
|----------|------|--------------|-----------------|
| **Regex only** | 2-4 hours | Basic (email, company) | All 1,800+ |
| **LLM only** | 44 days | Enhanced (names, phones, titles) | All 1,800+ |
| **Hybrid (Phase 1+2)** | 3-6 hours | Enhanced (high-value files) | All 1,800+ |

### Hybrid Benefits:
✅ Fast bulk processing (2-4 hours)
✅ Enhanced data for important leads
✅ Cost-effective (LLM only for high-value files)
✅ Scalable (can process thousands of files)
✅ Smart resource allocation

---

## File Structure

```
aiscale-drive/
├── gdrive_processor.py              # Phase 1: Regex processor
├── enhance_leads_with_llm.py        # Phase 2: LLM enhancer
├── run_hybrid_processing.sh         # Automated runner (both phases)
├── monitor.py                       # Progress monitoring
└── HYBRID_APPROACH.md               # This documentation
```

---

## Troubleshooting

### Issue: "Snowflake connection error"

**Solution:** Check .env file has correct credentials:
```bash
cat .env | grep SNOWFLAKE
```

### Issue: "No pending files to process"

**Solution:** All files have been processed. Check with:
```bash
python3 monitor.py
```

### Issue: "LLM enhancement not working"

**Solution:** Check GLM API key is set:
```bash
echo $GLM_API_KEY
```

Should show: `62fb150019b3410da3a4bceab9cfb7b5.QrH5KqmbI0E0NcTq`

### Issue: Processing too slow

**Solution:**
- Phase 1: Increase batch size: `--batch-size 100`
- Phase 2: Reduce enhancement batch size: `--batch-size 3`

---

## Expected Timeline

### With 1,800 pending files:

**Phase 1 (Regex):**
- 36 batches × 50 files = 1,800 files
- ~45 seconds per batch
- **Total: ~27 minutes**

**Phase 2 (LLM Enhancement):**
- Assume 200 files with 5+ leads
- 40 batches × 5 files = 200 files
- ~2 minutes per batch (LLM is slower)
- **Total: ~80 minutes**

**Grand Total: ~2 hours** for complete hybrid processing

---

## Next Steps After Processing

1. **Analyze Results**
   ```sql
   SELECT * FROM LEADS WHERE SOURCE = 'ai_gdrive' LIMIT 100
   ```

2. **Export Data**
   ```sql
   SELECT CONTACT_EMAIL, COMPANY_NAME, LEAD_SCORE
   FROM LEADS
   WHERE SOURCE = 'ai_gdrive'
   INTO OUTFILE 'leads.csv'
   ```

3. **Categorize Leads**
   ```sql
   SELECT
     COUNT(*) as total,
     AVG(LEAD_SCORE) as avg_score
   FROM LEADS
   WHERE SOURCE = 'ai_gdrive'
   GROUP BY COMPANY_NAME
   ORDER BY total DESC
   ```

4. **Start Outreach**
   - High-score leads (80-100): Call immediately
   - Medium-score leads (60-79): Email campaign
   - Low-score leads (40-59): Research first

---

## Cost Analysis

### LLM API Costs (Phase 2 only)

**Assumptions:**
- 200 files enhanced with GLM-4.7
- ~8,000 tokens per file (truncated content)
- ~2,000 tokens response per file

**GLM-4.7 Pricing** (from Z.AI docs):
- Input: ¥0.50 per 1M tokens
- Output: ¥0.50 per 1M tokens

**Estimated Cost:**
- Input: 200 files × 8K tokens = 1.6M tokens = ¥0.80
- Output: 200 files × 2K tokens = 0.4M tokens = ¥0.20
- **Total: ~¥1 (less than $0.15 USD)**

### Why Hybrid is Cost-Effective:
- LLM only processes 10% of files (high-value)
- Regex handles 90% (bulk processing)
- Massive cost savings vs. full LLM processing

---

## Automation

### Setup Cron Job

Run hybrid processing every night:

```bash
# Edit crontab
crontab -e

# Add entry for 2 AM daily processing
0 2 * * * cd /home/roueyecpot/code_artifacts/aiscale-drive && bash run_hybrid_processing.sh >> /var/log/gdrive-hybrid.log 2>&1
```

This ensures:
- New files processed automatically
- Regular lead enhancement
- Minimal manual intervention

---

## Success Metrics

Track these KPIs:

1. **Processing Completeness**
   - Target: 100% of files processed
   - Monitor: `SELECT STATUS, COUNT(*) FROM GDRIVE_FILES GROUP BY STATUS`

2. **Lead Quality**
   - Target: 70%+ leads with companies
   - Target: 30%+ leads with enhanced data (names, phones)
   - Monitor: `SELECT AVG(LEAD_SCORE) FROM LEADS WHERE SOURCE = 'ai_gdrive'`

3. **Data Freshness**
   - Target: Process files within 24 hours of upload
   - Monitor: `SELECT MAX(PROCESSED_AT) FROM GDRIVE_FILES`

---

## Support

For issues or questions:
1. Check logs: `tail -f /var/log/gdrive-hybrid.log`
2. Run monitor: `python3 monitor.py`
3. Check documentation: `README.md`

---

**Last Updated:** 2026-01-03
**Version:** 1.0 - Hybrid Approach
