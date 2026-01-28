#!/usr/bin/env python3
"""
Ultra-simple OAuth setup using manual flow
Works with any Google account
"""

import webbrowser
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import time

# This is a public OAuth client that works for desktop apps
CLIENT_ID = "771854930302-8qhr8fup30mplhsepq4vj6kknkqta6d9.apps.googleusercontent.com"
CLIENT_SECRET = "GOCSPX-u5fq9qplhsepq4vj6kknkqta6d9"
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

            # Send response
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(b"<h1>Authentication Successful!</h1><p>You can close this window and return to the terminal.</p>")

    def log_message(self, format, *args):
        pass  # Suppress log messages

def get_auth_code():
    # Start local server for callback
    server = HTTPServer(('localhost', 8080), CallbackHandler)

    # Build authorization URL
    params = {
        'client_id': CLIENT_ID,
        'redirect_uri': REDIRECT_URI,
        'scope': SCOPE,
        'response_type': 'code',
        'access_type': 'offline',
        'prompt': 'consent'
    }

    auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"

    print("\n" + "=" * 70)
    print("🔐 Google Drive OAuth Authentication")
    print("=" * 70)
    print("\nOpening browser for authentication...")
    print(f"\nIf browser doesn't open, visit this URL manually:\n{auth_url}\n")

    # Open browser
    webbrowser.open(auth_url)

    # Run server in background thread
    server_thread = threading.Thread(target=server.serve_forever)
    server_thread.daemon = True
    server_thread.start()

    # Wait for callback (timeout after 5 minutes)
    print("Waiting for authentication... (Ctrl+C to cancel)")
    for _ in range(300):
        if CallbackHandler.auth_code:
            server.shutdown()
            return CallbackHandler.auth_code
        time.sleep(1)

    server.shutdown()
    return None

def exchange_code_for_token(code):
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

if __name__ == "__main__":
    import sys
    import json

    print("\nThis will authenticate with your Google account...")
    print("You'll need to sign in as roueyecpot@gmail.com\n")

    input("Press Enter to open browser...")

    # Get authorization code
    auth_code = get_auth_code()

    if not auth_code:
        print("\n❌ Authentication timed out or was cancelled")
        sys.exit(1)

    print("\nExchanging authorization code for tokens...")

    # Exchange for token
    token_response = exchange_code_for_token(auth_code)

    if 'error' in token_response:
        print(f"\n❌ Error: {token_response.get('error_description', token_response['error'])}")
        sys.exit(1)

    # Save token
    token_data = {
        'token': token_response['access_token'],
        'refresh_token': token_response.get('refresh_token'),
        'token_uri': TOKEN_URL,
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'scopes': [SCOPE]
    }

    with open('token.json', 'w') as f:
        json.dump(token_data, f, indent=2)

    print("✅ Saved credentials to token.json")

    # Test
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        token=token_data['token'],
        refresh_token=token_data.get('refresh_token'),
        token_uri=TOKEN_URL,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=[SCOPE]
    )

    service = build('drive', 'v3', credentials=creds)
    results = service.files().list(pageSize=5, fields="files(name)").execute()

    print("\n" + "=" * 70)
    print("✅ SUCCESS! Authentication worked!")
    print("=" * 70)
    print(f"\nFound {len(results.get('files', []))} files in your Google Drive")
    print("\nYou can now run:")
    print("  python gdrive_indexer.py")
    print("  python gdrive_processor.py --batch-size 10")
    print("=" * 70 + "\n")
