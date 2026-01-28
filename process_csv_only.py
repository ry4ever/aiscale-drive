#!/usr/bin/env python3
"""
Process Single CSV File
========================
Process a specific CSV file and update leads in database.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment
load_dotenv('.env')

# Import after loading env
from local_processor import LocalFileProcessor

def load_snowflake_config():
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

if __name__ == '__main__':
    # Config
    config = load_snowflake_config()

    # Create processor (data_dir is required but we won't use it)
    processor = LocalFileProcessor('gdrive-data', config)

    # Process only the CSV file
    csv_file = Path('gdrive-data/prospects_allbenefitsteam_1715159305190_export.csv')

    if not csv_file.exists():
        print(f"❌ File not found: {csv_file}")
        sys.exit(1)

    print("=" * 80)
    print("📄 Processing Single CSV File")
    print("=" * 80)
    print(f"File: {csv_file.name}")
    print(f"Size: {csv_file.stat().st_size:,} bytes")
    print()

    try:
        # Process the file using direct CSV parsing
        leads = processor._process_csv_file(csv_file)

        if not leads:
            print("❌ No leads extracted from CSV")
            sys.exit(1)

        print(f"\n✅ Extracted {len(leads)} leads from CSV")
        print("\nFirst 5 leads:")
        for i, lead in enumerate(leads[:5], 1):
            print(f"  {i}. {lead.get('first_name', 'N/A')} {lead.get('last_name', 'N/A')} | {lead.get('email')}")

        # Store in database
        print(f"\n💾 Storing leads in database...")
        processor.store_leads(leads, csv_file.name)

        # Summary
        print("\n" + "=" * 80)
        print("📊 Processing Summary")
        print("=" * 80)
        print(f"  Leads found:     {processor.stats['leads_found']}")
        print(f"  Leads created:   {processor.stats['leads_created']}")
        print(f"  Leads updated:   {processor.stats['leads_updated']}")
        print(f"  Errors:          {processor.stats['errors']}")
        print("=" * 80)

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
