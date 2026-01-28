#!/usr/bin/env python3
"""
Google Drive File Indexer
==========================
Crawls entire Google Drive and catalogs all files for incremental processing.

This is Phase 1 of the AI GDrive Lead Extraction System.
It indexes ALL files in your Google Drive (metadata only) and stores them
in the GDRIVE_FILES table with STATUS='pending'.

Usage:
    python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json

Phase 2: Process files incrementally using gdrive_processor.py
"""

import os
import sys
import argparse
from datetime import datetime
from typing import List, Dict, Optional

try:
    from googleapiclient.discovery import build
    from google.oauth2.service_account import Credentials as ServiceAccountCredentials
    from google.oauth2.credentials import Credentials as OAuthCredentials
    from google.auth import default as google_default
    from google.auth.transport.requests import Request
    from googleapiclient.errors import HttpError
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    print("❌ Google Drive libraries not installed!")
    print("   Run: pip install google-api-python-client google-auth")
    sys.exit(1)

try:
    import snowflake.connector
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False
    print("❌ Snowflake connector not installed!")
    print("   Run: pip install snowflake-connector-python")
    sys.exit(1)


class GDriveIndexer:
    """Index all files in Google Drive for incremental processing"""

    def __init__(self, gdrive_credentials_path: Optional[str] = None, snowflake_config: Dict = None):
        """
        Initialize GDrive Indexer

        Args:
            gdrive_credentials_path: Path to Google service account JSON (optional, uses ADC if not provided)
            snowflake_config: Snowflake connection configuration
        """
        self.gdrive_service = self._init_gdrive(gdrive_credentials_path)
        self.snowflake_config = snowflake_config or {}
        self.stats = {
            'files_found': 0,
            'files_indexed': 0,
            'files_skipped': 0,
            'errors': 0
        }

    def _init_gdrive(self, credentials_path: Optional[str] = None):
        """Initialize Google Drive API service"""
        try:
            credentials = None

            # Option 1: Use token.json (OAuth user credentials)
            if os.path.exists('token.json'):
                print("🔑 Using OAuth token.json")
                credentials = OAuthCredentials.from_authorized_user_file(
                    'token.json',
                    scopes=['https://www.googleapis.com/auth/drive.readonly']
                )
                # Refresh if needed
                if credentials.expired and credentials.refresh_token:
                    credentials.refresh(Request())

            # Option 2: Use service account credentials
            elif credentials_path:
                if not os.path.exists(credentials_path):
                    raise FileNotFoundError(f"Credentials file not found: {credentials_path}")

                print(f"🔑 Using service account credentials: {credentials_path}")
                credentials = ServiceAccountCredentials.from_service_account_file(
                    credentials_path,
                    scopes=['https://www.googleapis.com/auth/drive.readonly']
                )

            # Option 3: Use Application Default Credentials (ADC)
            else:
                print("🔑 Using Application Default Credentials (ADC)")
                try:
                    credentials, _ = google_default(
                        scopes=['https://www.googleapis.com/auth/drive.readonly']
                    )
                except Exception as adc_error:
                    raise Exception(
                        f"ADC authentication failed: {adc_error}\n\n"
                        "Try using OAuth instead:\n"
                        "  1. Run: python auth_helper.py\n"
                        "  2. This will create token.json with proper OAuth credentials"
                    )

            service = build('drive', 'v3', credentials=credentials)
            print("✅ Google Drive service initialized")
            return service

        except Exception as e:
            if credentials_path is None and not os.path.exists('token.json'):
                raise Exception(
                    f"Failed to initialize Google Drive: {e}\n\n"
                    "To authenticate, run: python auth_helper.py"
                )
            else:
                raise Exception(f"Failed to initialize Google Drive: {e}")

    def crawl_all_files(self) -> List[Dict]:
        """
        Recursively crawl entire Google Drive

        Returns:
            List of all file metadata
        """
        print("\n" + "=" * 60)
        print("🔍 Crawling Google Drive...")
        print("=" * 60)

        all_files = []
        page_token = None

        try:
            while True:
                # Query for all non-trashed files
                results = self.gdrive_service.files().list(
                    q="trashed=false",
                    pageSize=100,
                    fields="nextPageToken, files(id, name, mimeType, webViewLink, modifiedTime, size, parents)",
                    pageToken=page_token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True
                ).execute()

                files = results.get('files', [])
                all_files.extend(files)
                self.stats['files_found'] += len(files)

                print(f"  📄 Found {len(files):5,} files (total: {self.stats['files_found']:6,})")

                page_token = results.get('nextPageToken')
                if not page_token:
                    break

            print(f"\n✅ Crawling complete! Found {self.stats['files_found']:,} total files")
            return all_files

        except HttpError as e:
            raise Exception(f"Google Drive API error: {e}")

    def store_file_index(self, files: List[Dict]):
        """
        Store file catalog in GDRIVE_FILES table

        Args:
            files: List of file metadata from Google Drive
        """
        print("\n" + "=" * 60)
        print(f"💾 Storing {len(files):,} files in database...")
        print("=" * 60)

        try:
            conn = snowflake.connector.connect(**self.snowflake_config)
            cursor = conn.cursor()

            # Check if table exists
            cursor.execute("""
                SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'GDRIVE_FILES'
            """, (self.snowflake_config['schema'],))

            if cursor.fetchone()[0] == 0:
                print("\n❌ Error: GDRIVE_FILES table does not exist!")
                print("   Please run setup_database.sql first to create the table")
                cursor.close()
                conn.close()
                sys.exit(1)

            # Clear existing pending files (optional - uncomment if needed)
            # cursor.execute("DELETE FROM GDRIVE_FILES WHERE STATUS = 'pending'")
            # conn.commit()

            # Batch insert files
            batch_size = 100
            for i in range(0, len(files), batch_size):
                batch = files[i:i + batch_size]

                for file in batch:
                    try:
                        # Extract file extension
                        name = file.get('name', '')
                        extension = name.split('.')[-1] if '.' in name and len(name.split('.')) > 1 else None

                        # Get parent folder
                        parents = file.get('parents', [])
                        parent_id = parents[0] if parents else None

                        # Parse timestamp
                        modified_time = file.get('modifiedTime')

                        # Check if file exists
                        cursor.execute(
                            "SELECT ID FROM GDRIVE_FILES WHERE ID = %s",
                            (file.get('id'),)
                        )
                        existing = cursor.fetchone()

                        if existing:
                            # Update existing file
                            cursor.execute("""
                                UPDATE GDRIVE_FILES
                                SET NAME = %s, MODIFIED_TIME = %s
                                WHERE ID = %s
                            """, (name, modified_time, file.get('id')))
                        else:
                            # Insert new file
                            cursor.execute("""
                                INSERT INTO GDRIVE_FILES (
                                    ID, NAME, MIME_TYPE, WEB_VIEW_LINK,
                                    MODIFIED_TIME, SIZE_BYTES, STATUS,
                                    INDEXED_AT, PARENT_FOLDER_ID, FILE_EXTENSION
                                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """, (
                                file.get('id'),
                                name,
                                file.get('mimeType'),
                                file.get('webViewLink'),
                                modified_time,
                                file.get('size'),
                                'pending',
                                datetime.utcnow(),
                                parent_id,
                                extension
                            ))

                        self.stats['files_indexed'] += 1

                    except Exception as e:
                        self.stats['errors'] += 1
                        self.stats['files_skipped'] += 1
                        # Don't print every error to avoid spam
                        if self.stats['errors'] <= 10:
                            print(f"  ⚠️  Error indexing {name}: {e}")

                # Commit batch
                conn.commit()

                # Show progress
                progress = ((i + len(batch)) / len(files)) * 100
                print(f"  Progress: {i + len(batch):6,} / {len(files):6,} files ({progress:.1f}%)")

            cursor.close()
            conn.close()

            print(f"\n✅ Successfully indexed {self.stats['files_indexed']:,} files")

            if self.stats['errors'] > 0:
                print(f"⚠️  Skipped {self.stats['files_skipped']:,} files with errors")

        except Exception as e:
            raise Exception(f"Database error: {e}")

    def run_full_index(self):
        """Complete indexing workflow"""
        print("\n" + "=" * 60)
        print("🗂️  AI GDrive File Indexer")
        print("=" * 60)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        try:
            # Phase 1: Crawl all files
            files = self.crawl_all_files()

            if not files:
                print("\n⚠️  No files found in Google Drive")
                return

            # Phase 2: Store in database
            self.store_file_index(files)

            # Summary
            print("\n" + "=" * 60)
            print("📊 Indexing Summary")
            print("=" * 60)
            print(f"  Files found:    {self.stats['files_found']:,}")
            print(f"  Files indexed:  {self.stats['files_indexed']:,}")
            print(f"  Files skipped:  {self.stats['files_skipped']:,}")
            print(f"  Errors:         {self.stats['errors']:,}")
            print(f"  Completed at:   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print("\n✅ Indexing complete! Ready to process files.")
            print("\nNext steps:")
            print("  1. Test processing: python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 5")
            print("  2. Setup automation: bash setup_cron.sh")
            print("  3. Monitor progress: python monitor.py")

        except Exception as e:
            print(f"\n❌ Error: {e}")
            sys.exit(1)


def load_snowflake_config() -> Dict:
    """Load Snowflake configuration from environment variables"""
    return {
        'account': os.getenv('SNOWFLAKE_ACCOUNT'),
        'user': os.getenv('SNOWFLAKE_USER'),
        'password': os.getenv('SNOWFLAKE_PASSWORD'),
        'role': os.getenv('SNOWFLAKE_ROLE', 'ACCOUNTADMIN'),
        'warehouse': os.getenv('SNOWFLAKE_WAREHOUSE', 'COMPUTE_WH'),
        'database': os.getenv('SNOWFLAKE_DATABASE', 'CRM_DB'),
        'schema': os.getenv('SNOWFLAKE_SCHEMA', 'PUBLIC')
    }


def main():
    """Command line interface"""
    parser = argparse.ArgumentParser(
        description='Index all files in Google Drive for incremental lead extraction',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Using Application Default Credentials (ADC) - Recommended
  python gdrive_indexer.py

  # Using service account credentials (if org policy allows)
  python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json

  # Use custom .env file
  python gdrive_indexer.py --env .env.prod

Note: If your org blocks service account keys, run 'bash setup_adc_auth.sh' first.
        """
    )

    parser.add_argument(
        '--gdrive-credentials',
        required=False,
        help='Path to Google service account JSON file (optional, uses ADC if not provided)'
    )

    parser.add_argument(
        '--env',
        default='.env',
        help='Path to .env file (default: .env)'
    )

    args = parser.parse_args()

    # Load environment variables
    try:
        from dotenv import load_dotenv
        load_dotenv(args.env)
        print(f"✅ Loaded environment from: {args.env}")
    except ImportError:
        print("⚠️  python-dotenv not installed, using system environment variables")

    # Validate Snowflake config
    config = load_snowflake_config()
    if not all([config['account'], config['user'], config['password']]):
        print("❌ Error: Missing Snowflake configuration in environment")
        print("   Please set: SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD")
        sys.exit(1)

    # Run indexer
    try:
        indexer = GDriveIndexer(args.gdrive_credentials, config)
        indexer.run_full_index()
    except KeyboardInterrupt:
        print("\n\n⚠️  Indexing interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
