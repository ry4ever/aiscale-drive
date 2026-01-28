#!/bin/bash
# ============================================
# Setup Application Default Credentials (ADC)
# Use this instead of service account keys when org policy blocks key creation
# ============================================

set -e

echo "🔐 Setting up Application Default Credentials (ADC)"
echo "=========================================================="
echo ""
echo "This will authenticate using your user account instead of"
echo "service account keys (which are blocked by your org policy)."
echo ""

# Check if gcloud is authenticated
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>/dev/null | grep -q .; then
    echo "❌ No active gcloud authentication found!"
    echo "   Please run: gcloud auth login"
    exit 1
fi

ACTIVE_ACCOUNT=$(gcloud auth list --filter=status:ACTIVE --format="value(account)")
echo "✅ Found active account: $ACTIVE_ACCOUNT"
echo ""

# Setup ADC with additional scopes for Drive API
echo "🔑 Setting up Application Default Credentials with Drive API scope..."
echo ""
echo "Note: This will open a browser for authentication."
echo "Please make sure to grant access to Google Drive."
echo ""

# First, clear any existing ADC to force fresh authentication
gcloud auth application-default revoke 2>/dev/null || true

# Authenticate with explicit scopes including Drive
gcloud auth application-default login \
    --scopes=https://www.googleapis.com/auth/drive.readonly,https://www.googleapis.com/auth/cloud-platform \
    --quiet

echo ""
echo "✅ Application Default Credentials configured with Drive API access!"
echo ""
echo "You can now run the Python scripts WITHOUT --gdrive-credentials flag:"
echo ""
echo "  python gdrive_indexer.py"
echo "  python gdrive_processor.py --batch-size 10"
echo "  python monitor.py"
echo ""
echo "The scripts will automatically use your authenticated credentials."
echo ""
