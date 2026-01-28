#!/usr/bin/env python3
"""
OAuth authentication for Google Drive API
Uses your personal OAuth client credentials
"""

import webbrowser
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import time
import json
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

# Your OAuth credentials
CLIENT_ID = "1044626948328-gspt11v8b0f5j50kco30lg1qagn0jgrm.apps.googleusercontent.com"
CLIENT_SECRET = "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"
REDIRECT_URI = "http://localhost:8080"

# OAuth configuration
SCOPE = "https://www.googleapis.com/auth/drive.readonly"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"

class CallbackHandler(BaseHTTPRequestHandler):
    auth_code = None

    def do_GET(self):
        # Extract authorization code from URL
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)

        if 'code' in params:
            CallbackHandler.auth_code = params['code'][0]

            # Send success response
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            html = """
                <html><body style='font-family: Arial; text-align: center; padding: 50px;'>
                <h1 style='color: #4CAF50;'>Authentication Successful!</h1>
                <p>You can close this window and return to the terminal.</p>
                </body></html>
            """.encode('utf-8')
            self.wfile.write(html)

    def log_message(self, format, *args):
        pass  # Suppress log messages

def get_auth_code():
    """Start local server and get authorization code"""
    # Start local server for callback
    server = HTTPServer(('localhost', 8080), CallbackHandler)

    # Build authorization URL
    params = {
        'client_id': CLIENT_ID,
        'redirect_uri': REDIRECT_URI,
        'scope': SCOPE,
        'response_type': 'code',
        'access_type': 'offline',  # Get refresh token
        'prompt': 'consent'        # Force consent screen to get refresh token
    }

    auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"

    print("\n" + "=" * 70)
    print("🔐 Google Drive OAuth Authentication")
    print("=" * 70)
    print("\nOpening browser for authentication...")
    print(f"\nAccount: roue.yecpot@aiscale.digital")
    print(f"Project: ai-gdrive-lead-extractor")
    print(f"\nIf browser doesn't open automatically, visit:")
    print(f"{auth_url}\n")

    # Open browser
    try:
        webbrowser.open(auth_url)
    except:
        print("⚠️  Could not open browser automatically")
        print(f"   Please visit manually: {auth_url}")

    # Run server in background thread
    server_thread = threading.Thread(target=server.serve_forever)
    server_thread.daemon = True
    server_thread.start()

    # Wait for callback (timeout after 5 minutes)
    print("Waiting for authentication... (Ctrl+C to cancel)")
    for i in range(300):
        if CallbackHandler.auth_code:
            server.shutdown()
            return CallbackHandler.auth_code
        time.sleep(1)

    server.shutdown()
    return None

def exchange_code_for_token(code):
    """Exchange authorization code for access token"""
    import requests

    data = {
        'code': code,
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'redirect_uri': REDIRECT_URI,
        'grant_type': 'authorization_code'
    }

    response = requests.post(TOKEN_URL, data=data)
    return response.json()

def save_token(token_response):
    """Save token to token.json in the correct format"""
    from datetime import datetime, timedelta

    # Calculate expiry time
    expires_in = token_response.get('expires_in', 3600)
    expiry_time = datetime.now() + timedelta(seconds=expires_in)

    token_data = {
        'access_token': token_response['access_token'],
        'refresh_token': token_response.get('refresh_token'),
        'token_uri': TOKEN_URL,
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'scopes': [SCOPE],
        'expiry': expiry_time.isoformat()
    }

    with open('token.json', 'w') as f:
        json.dump(token_data, f, indent=2)

    return token_data

def test_credentials(token_data):
    """Test if credentials work with Google Drive API"""
    try:
        # Create credentials from token data
        creds = Credentials.from_authorized_user_info(token_data)

        # Test Drive API
        service = build('drive', 'v3', credentials=creds)
        results = service.files().list(
            pageSize=10,
            fields="files(name, id, mimeType)"
        ).execute()

        files = results.get('files', [])

        print("\n" + "=" * 70)
        print("✅ SUCCESS! Authentication Worked!")
        print("=" * 70)
        print(f"\nAuthenticated as: roue.yecpot@aiscale.digital")
        print(f"Found {len(files)} files in Google Drive")
        print("\nSample files:")
        for file in files[:5]:
            print(f"  - {file['name']} ({file.get('mimeType', 'unknown')})")

        print("\n" + "=" * 70)
        print("🚀 You can now run:")
        print("  python gdrive_indexer.py      (to index your Drive)")
        print("  python gdrive_processor.py   (to process files)")
        print("=" * 70 + "\n")

        return True

    except Exception as e:
        print(f"\n❌ Error testing credentials: {e}")
        return False

if __name__ == "__main__":
    import sys

    # Check if token.json already exists
    import os
    if os.path.exists('token.json'):
        print("\nℹ️  token.json already exists")
        choice = input("   Re-authenticate? (y/N): ").strip().lower()

        if choice == 'y':
            os.remove('token.json')
        else:
            print("\nTesting existing credentials...")
            try:
                # Load and test existing token
                creds = Credentials.from_authorized_user_file('token.json')
                # Test Drive API
                service = build('drive', 'v3', credentials=creds)
                results = service.files().list(
                    pageSize=10,
                    fields="files(name, id, mimeType)"
                ).execute()

                files = results.get('files', [])

                print("\n" + "=" * 70)
                print("✅ SUCCESS! Existing credentials still work!")
                print("=" * 70)
                print(f"\nFound {len(files)} files in Google Drive")
                print("\n" + "=" * 70)
                print("🚀 You can now run:")
                print("  python gdrive_indexer.py      (to index your Drive)")
                print("  python gdrive_processor.py   (to process files)")
                print("=" * 70 + "\n")
            except Exception as e:
                print(f"\n❌ Error: {e}")
                print("\nPlease re-authenticate:")
                print("   rm token.json")
                print("   python setup_oauth.py")
            sys.exit(0)

    print("\n" + "=" * 70)
    print("Google Drive OAuth Setup")
    print("=" * 70)
    print("\nThis will authenticate with your work account:")
    print("  roue.yecpot@aiscale.digital")
    print("\nMake sure your personal Drive folders are shared with this account!")
    print("=" * 70)

    input("\nPress Enter to continue...")

    # Step 1: Get authorization code
    auth_code = get_auth_code()

    if not auth_code:
        print("\n❌ Authentication timed out or was cancelled")
        sys.exit(1)

    print("\n✅ Received authorization code")

    # Step 2: Exchange for token
    print("\nExchanging authorization code for access token...")
    token_response = exchange_code_for_token(auth_code)

    if 'error' in token_response:
        print(f"\n❌ Error: {token_response.get('error_description', token_response['error'])}")
        sys.exit(1)

    print("✅ Got access token")

    # Step 3: Save token
    token_data = save_token(token_response)
    print("✅ Saved credentials to token.json")

    # Step 4: Test
    if test_credentials(token_data):
        print("\n🎉 Setup complete! You're ready to extract leads from Google Drive!")
    else:
        print("\n⚠️  Authentication completed but test failed.")
        print("   Try running this script again.")
