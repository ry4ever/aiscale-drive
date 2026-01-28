#!/usr/bin/env python3
"""
Update Lead Status
==================
Update the 758 recently processed leads from 'old' to 'new' status.
"""

import os
import snowflake.connector
from dotenv import load_dotenv

load_dotenv('.env')

# Connect to Snowflake
conn = snowflake.connector.connect(
    account=os.getenv('SNOWFLAKE_ACCOUNT'),
    user=os.getenv('SNOWFLAKE_USER'),
    password=os.getenv('SNOWFLAKE_PASSWORD'),
    role=os.getenv('SNOWFLAKE_ROLE', 'ACCOUNTADMIN'),
    warehouse=os.getenv('SNOWFLAKE_WAREHOUSE', 'COMPUTE_WH'),
    database=os.getenv('SNOWFLAKE_DATABASE', 'CRM_DB'),
    schema=os.getenv('SNOWFLAKE_SCHEMA', 'PUBLIC')
)

cursor = conn.cursor()

print("=" * 80)
print("🔄 Updating Lead Status")
print("=" * 80)

# Check current status
cursor.execute("""
    SELECT STATUS, COUNT(*)
    FROM LEADS
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
    GROUP BY STATUS
""")

print("\n📊 Current status distribution:")
for status, count in cursor.fetchall():
    print(f"  {status}: {count:,}")

# Update to 'new'
print("\n🔄 Updating status to 'new'...")
cursor.execute("""
    UPDATE LEADS
    SET STATUS = 'new'
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
      AND STATUS = 'old'
""")

rows_updated = cursor.rowcount
conn.commit()

print(f"✅ Updated {rows_updated:,} leads to STATUS='new'")

# Verify the update
cursor.execute("""
    SELECT STATUS, COUNT(*)
    FROM LEADS
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
    GROUP BY STATUS
""")

print("\n📊 New status distribution:")
for status, count in cursor.fetchall():
    print(f"  {status}: {count:,}")

# Show sample
cursor.execute("""
    SELECT FIRST_NAME, LAST_NAME, CONTACT_EMAIL, STATUS, LEAD_SCORE
    FROM LEADS
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
      AND STATUS = 'new'
    LIMIT 5
""")

print("\n📋 Sample leads with new status:")
for i, (first, last, email, status, score) in enumerate(cursor.fetchall(), 1):
    print(f"  {i}. {first} {last} | {email} | Status: {status} | Score: {score}")

cursor.close()
conn.close()

print("\n" + "=" * 80)
print("✅ Status update complete!")
print("=" * 80)
