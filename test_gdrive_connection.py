import os
from dotenv import load_dotenv
import snowflake.connector

load_dotenv()

print("🔍 Testing connection to Snowflake...")

try:
    conn = snowflake.connector.connect(
        account=os.getenv('SNOWFLAKE_ACCOUNT'),
        user=os.getenv('SNOWFLAKE_USER'),
        password=os.getenv('SNOWFLAKE_PASSWORD'),
        role=os.getenv('SNOWFLAKE_ROLE'),
        warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
        database=os.getenv('SNOWFLAKE_DATABASE'),
        schema=os.getenv('SNOWFLAKE_SCHEMA')
    )

    print("✅ Connected successfully!")

    cursor = conn.cursor()

    # Check current context
    cursor.execute("SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA()")
    result = cursor.fetchone()

    print(f"  User: {result[0]}")
    print(f"  Role: {result[1]}")
    print(f"  Database: {result[2]}")
    print(f"  Schema: {result[3]}")

    # Test query
    cursor.execute("SELECT COUNT(*) FROM LEADS")
    count = cursor.fetchone()[0]
    print(f"  Total leads in database: {count}")

    cursor.close()
    conn.close()

    print("\n✨ All tests passed! Your .env is configured correctly.")

except Exception as e:
    print(f"\n❌ Error: {e}")
    print("\nTroubleshooting:")
    print("1. Check .env file has correct values")
    print("2. Run: ALTER USER AI_GDRIVE_USER SET DEFAULT_NAMESPACE = CRM_DB.PUBLIC;")
    print("3. Verify user exists: SHOW USERS LIKE 'AI_GDRIVE_USER';")
