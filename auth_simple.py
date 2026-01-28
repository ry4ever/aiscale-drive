#!/usr/bin/env python3
"""
Simplest OAuth helper - just opens a browser and gets a token
"""

import webbrowser
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
import os

SCOPES = ['https://www.googleapis.com/auth/drive.readonly']

print("\n" + "=" * 70)
print("🔐 Google Drive OAuth Authentication")
print("=" * 70)
print("\nThis will open your browser for authentication...\n")

# Create flow with a simpler OAuth client that supports the oob flow
# Load credentials from environment variables
client_id = os.environ.get('GOOGLE_CLIENT_ID')
client_secret = os.environ.get('GOOGLE_CLIENT_SECRET')

if not client_id or not client_secret:
    print("❌ Error: Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET environment variables")
    print("You can create OAuth credentials at: https://console.cloud.google.com/apis/credentials")
    exit(1)

client_config = {
    "installed": {
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token"
    }
}

flow = Flow.from_client_config(client_config, scopes=SCOPES)
flow.redirect_uri = "urn:ietf:wg:oauth:2.0:oob"

auth_url, _ = flow.authorization_url(prompt='consent')

print("1. Copy this URL and paste it in your browser:\n")
print(auth_url)
print("\n2. After allowing access, you'll see an authorization code")
print("3. Copy that code and paste it below:\n")

code = input("Enter authorization code: ").strip()

if not code:
    print("\n❌ No code provided. Exiting.")
    exit(1)

print("\nExchanging code for credentials...")

try:
    flow.fetch_token(code=code)
    creds = flow.credentials

    # Save credentials
    with open('token.json', 'w') as f:
        f.write(creds.to_json())

    print("✅ Credentials saved to token.json")

    # Test credentials
    from googleapiclient.discovery import build
    service = build('drive', 'v3', credentials=creds)
    results = service.files().list(pageSize=5).execute()

    print("\n" + "=" * 70)
    print("✅ SUCCESS! Authentication worked!")
    print("=" * 70)
    print("\nYou can now run:")
    print("  python gdrive_indexer.py")
    print("  python gdrive_processor.py --batch-size 10")
    print("\n")

except Exception as e:
    print(f"\n❌ Error: {e}")
    print("\nMake sure you copied the entire authorization code.")
