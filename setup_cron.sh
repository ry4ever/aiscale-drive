#!/bin/bash
# ============================================
# Setup cron job for incremental GDrive processing
# ============================================

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PYTHON_PATH=$(which python3)

# Check if virtual environment exists
if [ -f "$SCRIPT_DIR/venv/bin/python" ]; then
    PYTHON_PATH="$SCRIPT_DIR/venv/bin/python"
    echo "🔍 Found virtual environment"
fi

echo "⚙️  Setting up cron job for AI GDrive Lead Extraction"
echo "=========================================================="
echo ""

# Configuration
BATCH_SIZE=${BATCH_SIZE:-10}
LOG_DIR="/var/log/gdrive-extractor"

# Check if using ADC or service account
USE_ADC=false
if [ ! -f "gdrive-credentials.json" ]; then
    echo "ℹ️  gdrive-credentials.json not found, using Application Default Credentials (ADC)"
    USE_ADC=true
fi

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "❌ Error: .env file not found!"
    echo "   Create .env file with your configuration"
    exit 1
fi

# Create log directory
echo "📁 Creating log directory..."
sudo mkdir -p $LOG_DIR
sudo chown $USER:$USER $LOG_DIR
echo "✅ Log directory: $LOG_DIR"
echo ""

# Create cron job
if [ "$USE_ADC" = true ]; then
    # Using ADC (no credentials file needed)
    CRON_JOB="0 * * * * cd $SCRIPT_DIR && $PYTHON_PATH gdrive_processor.py --batch-size $BATCH_SIZE >> $LOG_DIR/processor.log 2>&1"
else
    # Using service account credentials
    CRON_JOB="0 * * * * cd $SCRIPT_DIR && $PYTHON_PATH gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size $BATCH_SIZE >> $LOG_DIR/processor.log 2>&1"
fi

# Check if cron job already exists
if crontab -l 2>/dev/null | grep -q "gdrive_processor"; then
    echo "⚠️  Existing cron job found. Removing old entry..."
    crontab -l 2>/dev/null | grep -v "gdrive_processor" | crontab -
fi

# Add new cron job
echo "$CRON_JOB" | crontab -

echo "✅ Cron job installed!"
echo ""
echo "=========================================================="
echo "Configuration"
echo "=========================================================="
if [ "$USE_ADC" = true ]; then
    echo "Auth method:  Application Default Credentials (ADC)"
else
    echo "Auth method:  Service Account (gdrive-credentials.json)"
fi
echo "Schedule:     Every hour at minute 0"
echo "Batch size:   $BATCH_SIZE files"
echo "Logs:         $LOG_DIR/processor.log"
echo "Python:       $PYTHON_PATH"
echo "Working dir:  $SCRIPT_DIR"
echo ""
echo "=========================================================="
echo "Commands"
echo "=========================================================="
echo "View cron:    crontab -l"
echo "Edit cron:    crontab -e"
echo "View logs:    tail -f $LOG_DIR/processor.log"
if [ "$USE_ADC" = true ]; then
    echo "Test run:     cd $SCRIPT_DIR && $PYTHON_PATH gdrive_processor.py --batch-size 5"
else
    echo "Test run:     cd $SCRIPT_DIR && $PYTHON_PATH gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 5"
fi
echo "Monitor:      $PYTHON_PATH monitor.py"
echo ""
