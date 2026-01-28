#!/bin/bash
#
# Hybrid Lead Extraction - Automated Runner
# ===========================================
# This script runs the hybrid extraction approach:
#
# Phase 1: Fast regex processing (continuous)
#   - Processes 50 files at a time with regex
#   - Runs continuously until all files are processed
#   - Estimated: 2-4 hours for 1,800 files
#
# Phase 2: Smart LLM enhancement (selective)
#   - Re-processes high-value files with GLM-4.7
#   - Only files with >= 5 leads (CSV, spreadsheets, business docs)
#   - Adds enhanced data: names, phones, job titles, confidence scores
#
# Usage:
#   bash run_hybrid_processing.sh        # Run full hybrid approach
#   bash run_hybrid_processing.sh --phase1  # Run Phase 1 only
#   bash run_hybrid_processing.sh --phase2  # Run Phase 2 only
#

set -e  # Exit on error

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

echo "╔════════════════════════════════════════════════════════════════════╗"
echo "║     Hybrid Lead Extraction - Automated Processing System          ║"
echo "╚════════════════════════════════════════════════════════════════════╝"
echo ""
echo "Started at: $(date '+%Y-%m-%d %H:%M:%S')"
echo ""

# Parse arguments
PHASE1_ONLY=false
PHASE2_ONLY=false

if [[ "$1" == "--phase1" ]]; then
    PHASE1_ONLY=true
    echo "📋 Running Phase 1 ONLY: Fast regex processing"
    echo ""
elif [[ "$1" == "--phase2" ]]; then
    PHASE2_ONLY=true
    echo "📋 Running Phase 2 ONLY: LLM enhancement"
    echo ""
else
    echo "📋 Running FULL HYBRID: Phase 1 + Phase 2"
    echo ""
fi

# Load environment variables
if [ -f ".env" ]; then
    export $(grep -v '^#' .env | xargs)
    echo "✅ Environment loaded from .env"
else
    echo "⚠️  WARNING: .env file not found"
fi

# ========================================================================
# PHASE 1: Fast Regex Processing
# ========================================================================
if [ "$PHASE2_ONLY" = false ]; then
    echo ""
    echo "══════════════════════════════════════════════════════════════════"
    echo "  PHASE 1: Fast Regex Processing"
    echo "══════════════════════════════════════════════════════════════════"
    echo ""

    # Check pending files count
    PENDING_COUNT=$(python3 -c "
import snowflake.connector
import os
conn = snowflake.connector.connect(
    account=os.getenv('SNOWFLAKE_ACCOUNT'),
    user=os.getenv('SNOWFLAKE_USER'),
    password=os.getenv('SNOWFLAKE_PASSWORD'),
    role='ACCOUNTADMIN',
    warehouse='COMPUTE_WH',
    database='CRM_DB',
    schema='PUBLIC'
)
cursor = conn.cursor()
cursor.execute(\"SELECT COUNT(*) FROM GDRIVE_FILES WHERE STATUS = 'pending'\")
count = cursor.fetchone()[0]
conn.close()
print(count)
" 2>/dev/null || echo "0")

    echo "📊 Pending files: $PENDING_COUNT"
    echo ""

    if [ "$PENDING_COUNT" -eq "0" ]; then
        echo "✅ No pending files to process!"
    else
        # Calculate number of batches needed
        BATCH_SIZE=50
        BATCHES=$(( (PENDING_COUNT + BATCH_SIZE - 1) / BATCH_SIZE ))

        echo "📦 Batch size: $BATCH_SIZE files"
        echo "📦 Batches needed: $BATCHES"
        echo "⏱️  Estimated time: $(( (BATCHES * 45) / 60 )) minutes"
        echo ""
        echo "🚀 Starting batch processing..."
        echo ""

        # Process files in batches
        BATCH_NUM=0
        while [ $BATCH_NUM -lt $BATCHES ]; do
            BATCH_NUM=$((BATCH_NUM + 1))

            echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            echo "  Batch $BATCH_NUM / $BATCHES"
            echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            echo ""

            # Run processor
            python3 gdrive_processor.py --no-llm --batch-size $BATCH_SIZE --delay 0.2

            # Small delay between batches
            if [ $BATCH_NUM -lt $BATCHES ]; then
                echo ""
                echo "⏸️  Waiting 5 seconds before next batch..."
                sleep 5
                echo ""
            fi
        done

        echo ""
        echo "✅ Phase 1 complete!"
    fi
fi

# ========================================================================
# PHASE 2: Smart LLM Enhancement
# ========================================================================
if [ "$PHASE1_ONLY" = false ]; then
    echo ""
    echo "══════════════════════════════════════════════════════════════════"
    echo "  PHASE 2: Smart LLM Enhancement"
    echo "══════════════════════════════════════════════════════════════════"
    echo ""

    # Check files that need enhancement
    ENHANCE_COUNT=$(python3 -c "
import snowflake.connector
import os
conn = snowflake.connector.connect(
    account=os.getenv('SNOWFLAKE_ACCOUNT'),
    user=os.getenv('SNOWFLAKE_USER'),
    password=os.getenv('SNOWFLAKE_PASSWORD'),
    role='ACCOUNTADMIN',
    warehouse='COMPUTE_WH',
    database='CRM_DB',
    schema='PUBLIC'
)
cursor = conn.cursor()
cursor.execute(\"\"\"
    SELECT COUNT(*)
    FROM GDRIVE_FILES
    WHERE STATUS = 'processed'
      AND LEADS_FOUND >= 5
      AND (
          MIME_TYPE LIKE '%csv%'
          OR MIME_TYPE LIKE '%spreadsheet%'
          OR LOWER(NAME) LIKE '%lead%'
          OR LOWER(NAME) LIKE '%contact%'
          OR LOWER(NAME) LIKE '%email%'
          OR LOWER(NAME) LIKE '%real%estate%'
      )
\"\"\")
count = cursor.fetchone()[0]
conn.close()
print(count)
" 2>/dev/null || echo "0")

    echo "📊 Files to enhance: $ENHANCE_COUNT"
    echo ""

    if [ "$ENHANCE_COUNT" -eq "0" ]; then
        echo "✅ No files to enhance!"
    else
        # Calculate batches for enhancement
        ENHANCE_BATCH_SIZE=5
        ENHANCE_BATCHES=$(( (ENHANCE_COUNT + ENHANCE_BATCH_SIZE - 1) / ENHANCE_BATCH_SIZE ))

        echo "📦 Enhancement batch size: $ENHANCE_BATCH_SIZE files"
        echo "📦 Enhancement batches needed: $ENHANCE_BATCHES"
        echo "⏱️  Estimated time: $(( ENHANCE_BATCHES * 2 )) minutes"
        echo ""
        echo "🚀 Starting LLM enhancement..."
        echo ""

        # Enhance files in batches
        BATCH_NUM=0
        while [ $BATCH_NUM -lt $ENHANCE_BATCHES ]; do
            BATCH_NUM=$((BATCH_NUM + 1))

            echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            echo "  Enhancement Batch $BATCH_NUM / $ENHANCE_BATCHES"
            echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
            echo ""

            # Run enhancer
            python3 enhance_leads_with_llm.py --batch-size $ENHANCE_BATCH_SIZE

            # Delay between LLM batches (to avoid rate limits)
            if [ $BATCH_NUM -lt $ENHANCE_BATCHES ]; then
                echo ""
                echo "⏸️  Waiting 10 seconds before next batch..."
                sleep 10
                echo ""
            fi
        done

        echo ""
        echo "✅ Phase 2 complete!"
    fi
fi

# ========================================================================
# FINAL SUMMARY
# ========================================================================
echo ""
echo "══════════════════════════════════════════════════════════════════"
echo "  FINAL SUMMARY"
echo "══════════════════════════════════════════════════════════════════"
echo ""

# Show final statistics
python3 monitor.py

echo ""
echo "✅ Hybrid processing complete!"
echo "   Finished at: $(date '+%Y-%m-%d %H:%M:%S')"
echo ""
echo "Next steps:"
echo "  • View leads: SELECT * FROM LEADS WHERE SOURCE = 'ai_gdrive' LIMIT 100"
echo "  • Analyze data: python analyze_leads.py"
echo "  • Export CSV: SELECT * FROM LEADS WHERE SOURCE = 'ai_gdrive' > leads.csv"
echo ""
