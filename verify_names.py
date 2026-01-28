#!/usr/bin/env python3
"""
Verify Names in Database
=========================
Check if names were successfully stored for the 758 leads.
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
print("📊 Database Verification: Lead Names")
print("=" * 80)

# Check leads with names - check all sources since local processor updates existing leads
cursor.execute("""
    SELECT
        COUNT(*) as total,
        COUNT(FIRST_NAME) as with_first_name,
        COUNT(LAST_NAME) as with_last_name,
        COUNT(PHONE) as with_phone,
        COUNT(ROLE) as with_role
    FROM LEADS
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
""")

row = cursor.fetchone()
print(f"\n📈 Leads from local processing:")
print(f"  Total leads:        {row[0]:,}")
print(f"  With first name:    {row[1]:,} ({row[1]/row[0]*100:.1f}%)")
print(f"  With last name:     {row[2]:,} ({row[2]/row[0]*100:.1f}%)")
print(f"  With phone:         {row[3]:,} ({row[3]/row[0]*100:.1f}%)")
print(f"  With role:          {row[4]:,} ({row[4]/row[0]*100:.1f}%)")

# Show sample leads
print("\n📋 Sample leads with names:")
cursor.execute("""
    SELECT FIRST_NAME, LAST_NAME, CONTACT_EMAIL, PHONE, ROLE, STATUS, LEAD_SCORE
    FROM LEADS
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
    LIMIT 10
""")

for i, (first, last, email, phone, role, status, score) in enumerate(cursor.fetchall(), 1):
    print(f"  {i}. {first} {last} | {email} | {phone} | {role} | Status: {status} | Score: {score}")

# Check status distribution
print("\n📊 Status distribution:")
cursor.execute("""
    SELECT STATUS, COUNT(*) as count
    FROM LEADS
    WHERE CONTACT_EMAIL LIKE '%@pillsburylaw.com'
    GROUP BY STATUS
    ORDER BY count DESC
""")

for status, count in cursor.fetchall():
    print(f"  {status}: {count:,}")

cursor.close()
conn.close()

print("\n" + "=" * 80)
