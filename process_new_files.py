#!/usr/bin/env python3
"""
Auto Process New Files
======================
Automatically processes new files in gdrive-data and moves them to processed folder.

Usage:
    python process_new_files.py                    # Process all new files
    python process_new_files.py --batch-size 5     # Process in smaller batches
    python process_new_files.py --dry-run          # Preview what will be processed
    python process_new_files.py --no-llm           # Use regex instead of AI

This script will:
1. Scan gdrive-data for new files (not in processed folder)
2. Process them using local_processor.py
3. Move processed files to gdrive-data/processed
4. Keep a log of processed files
"""

import os
import sys
import shutil
import argparse
import json
from datetime import datetime
from pathlib import Path

class NewFileProcessor:
    """Automate processing of new files only"""

    def __init__(self, data_dir='gdrive-data', batch_size=10, dry_run=False):
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / 'processed'
        self.batch_size = batch_size
        self.dry_run = dry_run
        self.log_file = self.data_dir / 'processing_log.json'

        # Ensure directories exist
        self.data_dir.mkdir(exist_ok=True)
        self.processed_dir.mkdir(exist_ok=True)

        # Supported file extensions
        self.supported_extensions = ['.csv', '.xlsx', '.xls', '.pdf', '.txt', '.docx', '.doc', '.rtf']

    def load_log(self):
        """Load processing log"""
        if self.log_file.exists():
            with open(self.log_file, 'r') as f:
                return json.load(f)
        return {'processed_files': {}, 'last_run': None}

    def save_log(self, log_data):
        """Save processing log"""
        log_data['last_run'] = datetime.now().isoformat()
        with open(self.log_file, 'w') as f:
            json.dump(log_data, f, indent=2)

    def get_new_files(self):
        """Get list of new files to process"""
        new_files = []

        # Scan for supported files in data directory (not in processed subdirectory)
        for ext in self.supported_extensions:
            for file_path in self.data_dir.glob(f'*{ext}'):
                # Skip if it's in the processed directory
                if file_path.parent != self.data_dir:
                    continue

                # Skip if it's a directory
                if file_path.is_dir():
                    continue

                new_files.append(file_path)

        return sorted(new_files)

    def move_to_processed(self, file_path, status='processed'):
        """Move file to processed folder with status prefix"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        new_name = f"{timestamp}_{status}_{file_path.name}"
        new_path = self.processed_dir / new_name

        try:
            shutil.move(str(file_path), str(new_path))
            return new_path
        except Exception as e:
            print(f"  ⚠️  Could not move file: {e}")
            return file_path

    def run_local_processor(self, use_llm=True):
        """Run the local processor"""
        import subprocess

        cmd = ['python3', 'local_processor.py', '--batch-size', str(self.batch_size)]

        if not use_llm:
            cmd.append('--no-llm')

        print(f"\n🚀 Running: {' '.join(cmd)}\n")

        result = subprocess.run(
            cmd,
            capture_output=False,
            text=True,
            env=os.environ.copy()
        )

        return result.returncode == 0

    def process(self, use_llm=True):
        """Main processing workflow"""
        print("\n" + "=" * 70)
        print("📁 Auto Process New Files")
        print("=" * 70)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Data directory: {self.data_dir.absolute()}")
        print(f"Processed directory: {self.processed_dir.absolute()}")
        print(f"Batch size: {self.batch_size}")
        print(f"Mode: {'DRY RUN (preview only)' if self.dry_run else 'LIVE'}")
        print()

        # Load log
        log_data = self.load_log()

        # Get new files
        new_files = self.get_new_files()

        if not new_files:
            print("✅ No new files to process!")
            print(f"   Add new files to: {self.data_dir.absolute()}")
            return

        print(f"📋 Found {len(new_files)} new file(s) to process:\n")

        total_size = 0
        for i, file_path in enumerate(new_files, 1):
            size = file_path.stat().st_size
            total_size += size
            size_mb = size / (1024 * 1024)

            # Check if previously processed
            last_processed = log_data['processed_files'].get(file_path.name, {}).get('timestamp')

            print(f"  {i}. {file_path.name}")
            print(f"     Size: {size_mb:.2f} MB")
            if last_processed:
                print(f"     ⚠️  Previously processed: {last_processed}")
            print()

        print(f"Total size: {total_size / (1024 * 1024):.2f} MB")

        if self.dry_run:
            print("\n" + "=" * 70)
            print("🔍 DRY RUN COMPLETE - No files were processed")
            print("=" * 70)
            print("\nTo process these files, run without --dry-run flag:")
            print("  python process_new_files.py")
            return

        # Confirm processing
        try:
            response = input("\n▶️  Process these files? (y/n): ").strip().lower()
            if response not in ['y', 'yes']:
                print("❌ Processing cancelled")
                return
        except (EOFError, KeyboardInterrupt):
            print("\n❌ Processing cancelled")
            return

        # Run the local processor
        print("\n" + "=" * 70)
        success = self.run_local_processor(use_llm=use_llm)

        # Move files to processed directory
        print("\n" + "=" * 70)
        print("📦 Moving processed files...")

        moved_count = 0
        for file_path in new_files:
            if file_path.exists():
                status = 'processed' if success else 'failed'
                new_path = self.move_to_processed(file_path, status)

                # Update log
                log_data['processed_files'][file_path.name] = {
                    'timestamp': datetime.now().isoformat(),
                    'status': status,
                    'original_path': str(file_path),
                    'new_path': str(new_path),
                    'size': file_path.stat().st_size
                }

                moved_count += 1
                print(f"  ✅ Moved: {file_path.name} -> {new_path.name}")

        # Save log
        self.save_log(log_data)

        # Summary
        print("\n" + "=" * 70)
        print("📊 Processing Summary")
        print("=" * 70)
        print(f"  Files found:     {len(new_files)}")
        print(f"  Files moved:     {moved_count}")
        print(f"  Processing:      {'✅ Success' if success else '❌ Failed'}")
        print(f"  Completed at:    {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  Processed folder: {self.processed_dir.absolute()}")
        print("=" * 70)


def main():
    """Command line interface"""
    parser = argparse.ArgumentParser(
        description='Automatically process new files in gdrive-data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process all new files
  python process_new_files.py

  # Preview what will be processed (dry run)
  python process_new_files.py --dry-run

  # Process with smaller batch size
  python process_new_files.py --batch-size 5

  # Process without AI (faster, less accurate)
  python process_new_files.py --no-llm

Workflow:
  1. Add new files to gdrive-data folder
  2. Run this script
  3. Files are automatically moved to gdrive-data/processed after processing
        """
    )

    parser.add_argument(
        '--data-dir',
        default='gdrive-data',
        help='Directory containing files to process (default: gdrive-data)'
    )

    parser.add_argument(
        '--batch-size',
        type=int,
        default=10,
        help='Number of files to process per batch (default: 10)'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Preview what will be processed without actually processing'
    )

    parser.add_argument(
        '--no-llm',
        action='store_true',
        help='Disable AI and use regex extraction instead'
    )

    args = parser.parse_args()

    # Load environment variables
    try:
        from dotenv import load_dotenv
        load_dotenv('.env')
        print("✅ Loaded environment from: .env")
    except ImportError:
        print("⚠️  python-dotenv not installed, using system environment variables")

    try:
        processor = NewFileProcessor(
            data_dir=args.data_dir,
            batch_size=args.batch_size,
            dry_run=args.dry_run
        )
        processor.process(use_llm=not args.no_llm)

    except KeyboardInterrupt:
        print("\n\n⚠️  Processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
