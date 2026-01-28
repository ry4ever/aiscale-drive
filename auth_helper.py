#!/usr/bin/env python3
"""
Simple OAuth helper for Google Drive API
Uses your existing gcloud authentication
"""

import os
import subprocess
import json

def get_gcloud_access_token():
    """Get access token from gcloud"""

    print("\n" + "=" * 70)
    print("🔐 Google Drive Authentication via gcloud")
    print("=" * 70)
    print("\nGetting access token from your gcloud authentication...")

    try:
        # Get access token from gcloud
        result = subprocess.run(
            ['gcloud', 'auth', 'print-access-token'],
            capture_output=True,
            text=True,
            check=True
        )

        access_token = result.stdout.strip()

        if not access_token:
            raise Exception("No access token returned")

        print("✅ Got access token from gcloud")
        return access_token

    except subprocess.CalledProcessError as e:
        raise Exception(f"Failed to get gcloud token: {e.stderr}")

def create_token_json():
    """Create token.json using gcloud credentials"""

    try:
        # Get the current gcloud account
        account_result = subprocess.run(
            ['gcloud', 'auth', 'list', '--filter=status:ACTIVE', '--format=value(account)'],
            capture_output=True,
            text=True,
            check=True
        )

        account = account_result.stdout.strip()
        print(f"✅ Using gcloud account: {account}")

        # Get access token
        access_token = get_gcloud_access_token()

        # Get project info for quota project
        try:
            project_result = subprocess.run(
                ['gcloud', 'config', 'get-value', 'project'],
                capture_output=True,
                text=True
            )
            project = project_result.stdout.strip()
            if project:
                print(f"✅ Using quota project: {project}")
        except:
            project = None

        # Create a minimal token.json structure
        # Note: This is a simplified version - tokens will expire
        token_data = {
            "token": access_token,
            "refresh_token": None,  # gcloud tokens need to be refreshed via gcloud
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": "764086051850-6qr4p6gpi6hn506pt8ejuq83di341hur.apps.googleusercontent.com",
            "client_secret": "d-11tQNu3sEOBaQJXLfFpQlq",
            "scopes": ["https://www.googleapis.com/auth/drive.readonly"],
            "expiry": None  # These tokens expire in ~1 hour
        }

        with open('token.json', 'w') as f:
            json.dump(token_data, f, indent=2)

        print("✅ Created token.json with gcloud access token")
        print("\n⚠️  IMPORTANT: This token will expire in about 1 hour")
        print("   When it expires, run this script again to refresh:")
        print("   python auth_helper.py")
        print()

        return True

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\nMake sure you're authenticated with gcloud:")
        print("   gcloud auth login")
        return False

def test_token():
    """Test if the token works"""
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        # Load token
        with open('token.json', 'r') as f:
            token_data = json.load(f)

        # Create credentials
        creds = Credentials(
            token=token_data['token'],
            refresh_token=token_data.get('refresh_token'),
            token_uri=token_data['token_uri'],
            client_id=token_data['client_id'],
            client_secret=token_data['client_secret'],
            scopes=token_data['scopes']
        )

        # Test Drive API
        service = build('drive', 'v3', credentials=creds)
        results = service.files().list(pageSize=5, fields="files(name, id)").execute()
        files = results.get('files', [])

        print("\n" + "=" * 70)
        print("✅ Authentication Successful!")
        print("=" * 70)
        print(f"\nFound {len(files)} files in your Google Drive")
        print("\nYou can now run:")
        print("  python gdrive_indexer.py      (to index your Drive)")
        print("  python gdrive_processor.py   (to process files)")
        print("\n⚠️  Note: Token expires in ~1 hour. Re-run this script if needed.")
        print("=" * 70 + "\n")
        return True

    except Exception as e:
        print(f"\n❌ Token test failed: {e}")
        print("\nTry regenerating the token:")
        print("   rm token.json")
        print("   python auth_helper.py")
        return False

if __name__ == "__main__":
    import sys

    # Check if authenticated with gcloud
    try:
        result = subprocess.run(
            ['gcloud', 'auth', 'list', '--filter=status:ACTIVE'],
            capture_output=True,
            text=True,
            check=True
        )

        if not result.stdout.strip():
            print("\n❌ No active gcloud authentication found!")
            print("\nPlease authenticate first:")
            print("   gcloud auth login")
            sys.exit(1)

    except subprocess.CalledProcessError:
        print("\n❌ gcloud not found or not authenticated!")
        print("\nPlease install Google Cloud SDK and authenticate:")
        print("   gcloud auth login")
        sys.exit(1)

    # Check if token.json exists
    if os.path.exists('token.json'):
        print("\nℹ️  token.json already exists")
        choice = input("   Regenerate token? (y/N): ").strip().lower()

        if choice == 'y':
            os.remove('token.json')
            if create_token_json():
                test_token()
        else:
            test_token()
    else:
        # Create new token
        if create_token_json():
            test_token()
