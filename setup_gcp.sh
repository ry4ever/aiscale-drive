#!/bin/bash
# ============================================
# Google Cloud Project Setup for GDrive Lead Extractor
# ============================================

set -e  # Exit on error

echo "🚀 Setting up Google Cloud Project for AI GDrive System"
echo "=========================================================="
echo ""

# Configuration
PROJECT_NAME="ai-gdrive-lead-extractor"
SERVICE_ACCOUNT_NAME="gdrive-lead-extractor"
REGION="us-central1"

# Check if gcloud is installed
if ! command -v gcloud &> /dev/null; then
    echo "❌ Google Cloud SDK (gcloud) is not installed."
    echo "Please install it first: https://cloud.google.com/sdk/docs/install"
    exit 1
fi

# 1. Create project
echo "1️⃣  Creating Google Cloud project..."
gcloud projects create $PROJECT_NAME --name="AI GDrive Lead Extractor" || echo "Project may already exist"

# Set as active project
gcloud config set project $PROJECT_NAME
echo "✅ Project: $PROJECT_NAME"
echo ""

# 2. Enable Drive API
echo "2️⃣  Enabling Google Drive API..."
gcloud services enable drive.googleapis.com --project=$PROJECT_NAME
echo "✅ Drive API enabled"
echo ""

# 3. Create service account
echo "3️⃣  Creating service account..."
gcloud iam service-accounts create $SERVICE_ACCOUNT_NAME \
    --project=$PROJECT_NAME \
    --description="Scans Google Drive for lead contacts" \
    --display-name="GDrive Lead Extractor" || echo "Service account may already exist"

# Get service account email
SA_EMAIL="$SERVICE_ACCOUNT_NAME@$PROJECT_NAME.iam.gserviceaccount.com"
echo "✅ Service account: $SA_EMAIL"
echo ""

# 4. Create and download key
echo "4️⃣  Creating service account key..."
gcloud iam service-accounts keys create gdrive-credentials.json \
    --iam-account=$SA_EMAIL \
    --project=$PROJECT_NAME

if [ -f "gdrive-credentials.json" ]; then
    echo "✅ Credentials saved to: gdrive-credentials.json"
    chmod 600 gdrive-credentials.json  # Restrict permissions
else
    echo "❌ Failed to create credentials file"
    exit 1
fi

echo ""
echo "=========================================================="
echo "✅ Setup complete!"
echo "=========================================================="
echo ""
echo "⚠️  IMPORTANT: Complete these manual steps:"
echo ""
echo "1. Share your Google Drive folders with the service account:"
echo "   Email: $SA_EMAIL"
echo ""
echo "2. Grant permissions:"
echo "   - 'Viewer' (read-only) is sufficient"
echo "   - Or 'Editor' if you need write access"
echo ""
echo "3. To share a folder:"
echo "   - Right-click folder in Google Drive → Share"
echo "   - Paste service account email"
echo "   - Click Send"
echo ""
echo "4. Keep gdrive-credentials.json SECURE:"
echo "   - Never commit to Git"
echo "   - Store in safe location"
echo "   - Delete if compromised"
echo ""
echo "5. Update .env file:"
echo "   GDRIVE_CREDENTIALS_PATH=$(pwd)/gdrive-credentials.json"
echo ""
