#!/usr/bin/env python3
"""
AI GDrive Lead Extraction System - Monitoring Dashboard
========================================================

Monitor the progress of your Google Drive lead extraction system.
Shows file processing status, lead extraction stats, and top files.

Usage:
    python monitor.py
"""

import os
import sys
from datetime import datetime, timedelta

try:
    import snowflake.connector
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False
    print("❌ Snowflake connector not installed!")
    print("   Run: pip install snowflake-connector-python")
    sys.exit(1)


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


def show_file_status(cursor):
    """Display file processing status breakdown"""
    print("\n" + "=" * 70)
    print("📁 File Processing Status")
    print("=" * 70)

    cursor.execute("""
        SELECT STATUS, COUNT(*) as count
        FROM GDRIVE_FILES
        GROUP BY STATUS
        ORDER BY count DESC
    """)

    rows = cursor.fetchall()
    if not rows:
        print("  No files found in GDRIVE_FILES table")
        print("  Run gdrive_indexer.py first to index your Google Drive")
        return

    total_files = sum(row[1] for row in rows)
    print(f"  Total files: {total_files:,}\n")

    for status, count in rows:
        percentage = (count / total_files * 100) if total_files > 0 else 0
        bar = "█" * int(percentage / 2)
        print(f"  {status:15} {count:8,}  [{bar:50}] {percentage:5.1f}%")

    # Calculate completion
    completed = sum(count for status, count in rows if status == 'processed')
    completion_pct = (completed / total_files * 100) if total_files > 0 else 0

    print("\n" + "─" * 70)
    print(f"  Progress: {completed:,} / {total_files:,} files processed ({completion_pct:.1f}%)")
    print(f"  Remaining: {total_files - completed:,} files")


def show_lead_stats(cursor):
    """Display lead extraction statistics"""
    print("\n" + "=" * 70)
    print("🎯 Lead Extraction Statistics")
    print("=" * 70)

    # Total GDrive leads
    cursor.execute("SELECT COUNT(*) FROM LEADS WHERE SOURCE = 'ai_gdrive'")
    total_leads = cursor.fetchone()[0]
    print(f"  Total GDrive Leads:     {total_leads:,}")

    # Leads from file tracking
    cursor.execute("""
        SELECT SUM(LEADS_FOUND)
        FROM GDRIVE_FILES
        WHERE STATUS = 'processed' AND LEADS_FOUND > 0
    """)
    total_from_files = cursor.fetchone()[0] or 0
    print(f"  Leads from Files:       {total_from_files:,}")

    # Leads created vs updated
    cursor.execute("""
        SELECT
            COUNT(CASE WHEN CREATED_AT >= DATEADD(day, -1, CURRENT_TIMESTAMP()) THEN 1 END) as today,
            COUNT(CASE WHEN CREATED_AT >= DATEADD(day, -7, CURRENT_TIMESTAMP()) THEN 1 END) as week
        FROM LEADS
        WHERE SOURCE = 'ai_gdrive'
    """)
    today, week = cursor.fetchone()
    print(f"  Created today:          {today:,}")
    print(f"  Created this week:      {week:,}")

    # Average leads per file
    cursor.execute("""
        SELECT AVG(LEADS_FOUND)
        FROM GDRIVE_FILES
        WHERE STATUS = 'processed' AND LEADS_FOUND > 0
    """)
    avg_leads = cursor.fetchone()[0] or 0
    if avg_leads:
        print(f"  Avg leads per file:     {avg_leads:.1f}")

    # Lead quality
    cursor.execute("""
        SELECT
            COUNT(CASE WHEN COMPANY_NAME != 'Unknown' THEN 1 END) as with_company,
            COUNT(*) as total
        FROM LEADS
        WHERE SOURCE = 'ai_gdrive'
    """)
    with_company, total = cursor.fetchone()
    if total > 0:
        quality_pct = (with_company / total * 100)
        print(f"  Leads with companies:   {with_company:,} / {total:,} ({quality_pct:.1f}%)")


def show_top_files(cursor, limit=10):
    """Display top files by lead count"""
    print("\n" + "=" * 70)
    print(f"🏆 Top {limit} Files by Lead Count")
    print("=" * 70)
    print(f"  {'Leads':<8} {'File Name':<50} {'Processed':<12}")
    print("  " + "─" * 70)

    cursor.execute("""
        SELECT NAME, LEADS_FOUND, PROCESSED_AT
        FROM GDRIVE_FILES
        WHERE STATUS = 'processed' AND LEADS_FOUND > 0
        ORDER BY LEADS_FOUND DESC
        LIMIT %s
    """, (limit,))

    rows = cursor.fetchall()
    if not rows:
        print("  No files processed yet")
        return

    for name, leads, processed in rows:
        processed_str = processed.strftime('%Y-%m-%d') if processed else 'N/A'
        name_display = name[:47] + "..." if len(name) > 50 else name
        print(f"  {leads:<8} {name_display:<50} {processed_str:<12}")


def show_recent_activity(cursor, limit=10):
    """Display recent processing activity"""
    print("\n" + "=" * 70)
    print(f"📋 Recent Processing Activity (Last {limit} files)")
    print("=" * 70)
    print(f"  {'Status':<12} {'Leads':<8} {'File Name':<45} {'When':<12}")
    print("  " + "─" * 70)

    cursor.execute("""
        SELECT STATUS, LEADS_FOUND, NAME, PROCESSED_AT, INDEXED_AT
        FROM GDRIVE_FILES
        WHERE PROCESSED_AT IS NOT NULL OR INDEXED_AT IS NOT NULL
        ORDER BY COALESCE(PROCESSED_AT, INDEXED_AT) DESC
        LIMIT %s
    """, (limit,))

    rows = cursor.fetchall()
    if not rows:
        print("  No recent activity")
        return

    for status, leads, name, processed, indexed in rows:
        timestamp = processed if processed else indexed
        timestamp_str = timestamp.strftime('%Y-%m-%d') if timestamp else 'N/A'
        leads_str = str(leads) if leads else '0'
        name_display = name[:42] + "..." if len(name) > 45 else name

        status_emoji = {
            'processed': '✅',
            'failed': '❌',
            'processing': '⏳',
            'pending': '⏸️ '
        }.get(status, '❓')

        print(f"  {status_emoji} {status:<10} {leads_str:<8} {name_display:<45} {timestamp_str:<12}")


def show_errors(cursor, limit=10):
    """Display recent failed files"""
    print("\n" + "=" * 70)
    print(f"⚠️  Failed Files (Last {limit})")
    print("=" * 70)

    cursor.execute("""
        SELECT NAME, ERROR_MESSAGE, LAST_RETRY_AT
        FROM GDRIVE_FILES
        WHERE STATUS = 'failed'
        ORDER BY LAST_RETRY_AT DESC
        LIMIT %s
    """, (limit,))

    rows = cursor.fetchall()
    if not rows:
        print("  ✅ No failed files!")
        return

    for name, error, retry_at in rows:
        retry_str = retry_at.strftime('%Y-%m-%d %H:%M') if retry_at else 'N/A'
        error_display = error[:40] + "..." if error and len(error) > 40 else error
        print(f"  📄 {name[:50]}")
        print(f"     Error: {error_display}")
        print(f"     Last retry: {retry_str}")
        print()


def show_processing_summary(cursor):
    """Display processing summary statistics"""
    print("\n" + "=" * 70)
    print("📊 Processing Summary")
    print("=" * 70)

    # Files processed today
    cursor.execute("""
        SELECT COUNT(*)
        FROM GDRIVE_FILES
        WHERE STATUS = 'processed'
          AND DATE(PROCESSED_AT) = CURRENT_DATE()
    """)
    today_processed = cursor.fetchone()[0] or 0
    print(f"  Files processed today:    {today_processed:,}")

    # Estimated time remaining
    cursor.execute("""
        SELECT
            COUNT(CASE WHEN STATUS = 'pending' THEN 1 END) as pending,
            COUNT(CASE WHEN STATUS = 'processed' THEN 1 END) as processed
        FROM GDRIVE_FILES
    """)
    pending, processed = cursor.fetchone()

    if pending > 0 and processed > 0:
        # Calculate average processing rate (files per day)
        cursor.execute("""
            SELECT COUNT(*)
            FROM GDRIVE_FILES
            WHERE STATUS = 'processed'
              AND PROCESSED_AT >= DATEADD(day, -1, CURRENT_TIMESTAMP())
        """)
        daily_rate = cursor.fetchone()[0] or 1  # Avoid division by zero

        days_remaining = pending / daily_rate if daily_rate > 0 else 0

        completion_date = datetime.now() + timedelta(days=days_remaining)
        print(f"  Processing rate:          {daily_rate:,} files/day")
        print(f"  Est. completion:          {days_remaining:.1f} days ({completion_date.strftime('%Y-%m-%d')})")


def show_dashboard():
    """Display complete monitoring dashboard"""
    print("\n" + "█" * 70)
    print("█" + " " * 68 + "█")
    print("█" + "  AI GDrive Lead Extraction System - Monitoring Dashboard".center(68) + "█")
    print("█" + " " * 68 + "█")
    print("█" * 70)
    print(f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    # Load config
    config = load_snowflake_config()

    if not all([config['account'], config['user'], config['password']]):
        print("\n❌ Error: Missing Snowflake configuration")
        print("   Please set: SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD")
        sys.exit(1)

    try:
        conn = snowflake.connector.connect(**config)
        cursor = conn.cursor()

        # Show all sections
        show_file_status(cursor)
        show_lead_stats(cursor)
        show_processing_summary(cursor)
        show_top_files(cursor, limit=10)
        show_recent_activity(cursor, limit=10)
        show_errors(cursor, limit=5)

        cursor.close()
        conn.close()

        print("\n" + "█" * 70)
        print("✅ Monitoring complete!")
        print("\nQuick Actions:")
        print("  • View leads:     SELECT * FROM LEADS WHERE SOURCE = 'ai_gdrive' LIMIT 10")
        print("  • Retry failed:   UPDATE GDRIVE_FILES SET STATUS = 'pending' WHERE STATUS = 'failed'")
        print("  • Re-index:       python gdrive_indexer.py --gdrive-credentials gdrive-credentials.json")
        print("  • Process batch:  python gdrive_processor.py --gdrive-credentials gdrive-credentials.json")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Monitor GDrive extraction progress')
    parser.add_argument('--env', default='.env', help='Path to .env file (default: .env)')
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv
        load_dotenv(args.env)
    except ImportError:
        pass

    show_dashboard()
