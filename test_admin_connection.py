import os
import snowflake.connector

print("Testing with ADMIN account...")

try:
    conn = snowflake.connector.connect(
        account='SFDCVBM-GB01813',
        user='ROUEYECPOT',
        password='RY4Ever:)RY4Life:)',
        role='ACCOUNTADMIN',
        warehouse='COMPUTE_WH',
        database='CRM_DB',
        schema='PUBLIC'
    )

    print("Admin connection works!")
    conn.close()

except Exception as e:
    print(f"Admin connection failed: {e}")
