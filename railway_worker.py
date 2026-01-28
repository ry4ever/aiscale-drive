#!/usr/bin/env python3
"""
Railway Worker for AI GDrive Lead Extraction
==============================================
Continuously monitors /app/data directory for new files and processes them.
Designed to run 24/7 on Railway platform.
"""

import os
import sys
import time
import logging
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/app/worker.log')
    ]
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv('/app/.env')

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

def get_processed_files():
    """Get set of already processed files"""
    processed_file = '/app/processed_files.txt'
    if os.path.exists(processed_file):
        with open(processed_file, 'r') as f:
            return set(line.strip() for line in f)
    return set()

def save_processed_file(filename):
    """Save processed file to track it"""
    processed_file = '/app/processed_files.txt'
    with open(processed_file, 'a') as f:
        f.write(f"{filename}\n")

def scan_data_directory(data_dir: Path):
    """
    Scan data directory for unprocessed files

    Returns:
        List of file paths to process
    """
    processed = get_processed_files()

    # Supported file extensions
    extensions = ['.csv', '.pdf', '.docx', '.xlsx', '.txt', '.rtf']

    # Find all files
    files_to_process = []
    for ext in extensions:
        files_to_process.extend(data_dir.glob(f"*{ext}"))
        files_to_process.extend(data_dir.glob(f"**/*{ext}"))

    # Filter out already processed files
    new_files = [f for f in files_to_process if f.name not in processed]

    return new_files

def process_files(processor: LocalFileProcessor, files: list):
    """Process a list of files"""
    for file_path in files:
        try:
            logger.info(f"Processing file: {file_path.name}")

            # Determine file type and process accordingly
            if file_path.suffix.lower() == '.csv':
                # Use direct CSV processing
                leads = processor._process_csv_file(file_path)

                if leads:
                    processor.store_leads(leads, file_path.name)
                    logger.info(f"✅ Processed {len(leads)} leads from {file_path.name}")
                    save_processed_file(file_path.name)
                else:
                    logger.warning(f"⚠️  No leads found in {file_path.name}")
                    save_processed_file(file_path.name)  # Mark as processed even if no leads

            else:
                # Use AI extraction for other file types
                content = processor._read_file_content(file_path)

                if content:
                    # Use LLM for extraction
                    leads = processor.extract_leads_with_llm(content, {
                        'name': file_path.name,
                        'mimeType': file_path.suffix
                    })

                    if leads:
                        processor.store_leads(leads, file_path.name)
                        logger.info(f"✅ Processed {len(leads)} leads from {file_path.name}")
                        save_processed_file(file_path.name)
                    else:
                        logger.warning(f"⚠️  No leads found in {file_path.name}")
                        save_processed_file(file_path.name)
                else:
                    logger.error(f"❌ Could not read file: {file_path.name}")

        except Exception as e:
            logger.error(f"❌ Error processing {file_path.name}: {e}")
            # Don't mark as processed so it will be retried

def run_worker():
    """Main worker loop"""
    logger.info("=" * 80)
    logger.info("🚀 Railway Worker - AI GDrive Lead Extraction")
    logger.info("=" * 80)
    logger.info(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Data directory: /app/data")
    logger.info(f"Scan interval: {os.getenv('SCAN_INTERVAL', '60')} seconds")
    logger.info("")

    # Validate environment variables
    config = load_snowflake_config()
    required_vars = ['SNOWFLAKE_ACCOUNT', 'SNOWFLAKE_USER', 'SNOWFLAKE_PASSWORD', 'GLM_API_KEY']
    missing = [var for var in required_vars if not os.getenv(var)]

    if missing:
        logger.error(f"❌ Missing required environment variables: {', '.join(missing)}")
        logger.error("Please set these variables in Railway dashboard:")
        for var in missing:
            logger.error(f"  - {var}")
        sys.exit(1)

    # Create data directory
    data_dir = Path('/app/data')
    data_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"✅ Data directory ready: {data_dir}")

    # Initialize processor
    try:
        processor = LocalFileProcessor(str(data_dir), config)
        logger.info("✅ Processor initialized")
    except Exception as e:
        logger.error(f"❌ Failed to initialize processor: {e}")
        sys.exit(1)

    # Get scan interval
    scan_interval = int(os.getenv('SCAN_INTERVAL', '60'))

    # Main loop
    logger.info("🔄 Starting worker loop...")
    logger.info("")

    while True:
        try:
            # Scan for new files
            files = scan_data_directory(data_dir)

            if files:
                logger.info(f"📁 Found {len(files)} new file(s) to process")

                # Process files
                process_files(processor, files)

                # Log summary
                logger.info(f"📊 Session Stats:")
                logger.info(f"  Leads found:    {processor.stats['leads_found']}")
                logger.info(f"  Leads created:  {processor.stats['leads_created']}")
                logger.info(f"  Leads updated:  {processor.stats['leads_updated']}")
                logger.info(f"  Errors:          {processor.stats['errors']}")
                logger.info("")

            # Wait before next scan
            logger.debug(f"⏳ Waiting {scan_interval} seconds before next scan...")
            time.sleep(scan_interval)

        except KeyboardInterrupt:
            logger.info("\n⚠️  Worker interrupted by user")
            break
        except Exception as e:
            logger.error(f"❌ Error in worker loop: {e}")
            logger.info("⏳ Waiting 60 seconds before retry...")
            time.sleep(60)

    logger.info("=" * 80)
    logger.info("👋 Worker stopped")
    logger.info("=" * 80)

if __name__ == '__main__':
    run_worker()
