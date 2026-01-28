#!/usr/bin/env python3
"""
Enhance Existing Leads with LLM
================================
Phase 2 of Hybrid Approach:
Selectively re-process files with GLM-4.7 to enhance lead data.

This script:
1. Identifies files with high lead counts (>= 5 leads)
2. Re-processes them with GLM-4.7 for enhanced data (names, phones, job titles)
3. Updates existing leads with richer information

Usage:
    python enhance_leads_with_llm.py --batch-size 5

Files processed:
    - CSV files
    - Files with >= 5 leads found
    - Business documents (spreadsheets, PDFs with "lead", "contact", "email")
"""

import os
import sys
import re
import json
import argparse
from datetime import datetime
from typing import List, Dict

try:
    from googleapiclient.discovery import build
    from google.oauth2.credentials import Credentials as OAuthCredentials
    from google.auth.transport.requests import Request
    from googleapiclient.errors import HttpError
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    print("❌ Google Drive libraries not installed!")
    sys.exit(1)

try:
    import snowflake.connector
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False
    print("❌ Snowflake connector not installed!")
    sys.exit(1)


class LeadEnhancer:
    """Enhance existing leads with GLM-4.7 LLM"""

    GLM_API_URL = "https://api.z.ai/api/paas/v4/"
    GLM_API_KEY = os.getenv('GLM_API_KEY', '62fb150019b3410da3a4bceab9cfb7b5.QrH5KqmbI0E0NcTq')

    def __init__(self, gdrive_credentials_path: str, snowflake_config: Dict):
        """Initialize lead enhancer"""
        self.gdrive_service = self._init_gdrive(gdrive_credentials_path)
        self.snowflake_config = snowflake_config
        self.stats = {
            'files_enhanced': 0,
            'leads_enhanced': 0,
            'errors': 0
        }

    def _init_gdrive(self, credentials_path: str):
        """Initialize Google Drive API service"""
        try:
            credentials = None

            # Use token.json (OAuth user credentials)
            if os.path.exists('token.json'):
                print("🔑 Using OAuth token.json")
                credentials = OAuthCredentials.from_authorized_user_file(
                    'token.json',
                    scopes=['https://www.googleapis.com/auth/drive.readonly']
                )
                # Refresh if needed
                if credentials.expired and credentials.refresh_token:
                    credentials.refresh(Request())

            service = build('drive', 'v3', credentials=credentials)
            print("✅ Google Drive service initialized")
            return service

        except Exception as e:
            raise Exception(f"Failed to initialize Google Drive: {e}")

    def get_files_to_enhance(self, batch_size: int = 10) -> List[Dict]:
        """
        Get files that should be enhanced with LLM

        Priority:
        1. CSV/spreadsheet files with >= 5 leads
        2. PDF files with >= 10 leads
        3. Files with names containing "lead", "contact", "email", "realestate"

        Returns:
            List of file metadata
        """
        conn = snowflake.connector.connect(**self.snowflake_config)
        cursor = conn.cursor()

        # Query for files with many leads (good candidates for enhancement)
        cursor.execute("""
            SELECT ID, NAME, MIME_TYPE, WEB_VIEW_LINK, LEADS_FOUND
            FROM GDRIVE_FILES
            WHERE STATUS = 'processed'
              AND LEADS_FOUND >= 5
              AND (
                  MIME_TYPE LIKE '%%csv%%'
                  OR MIME_TYPE LIKE '%%spreadsheet%%'
                  OR LOWER(NAME) LIKE '%%lead%%'
                  OR LOWER(NAME) LIKE '%%contact%%'
                  OR LOWER(NAME) LIKE '%%email%%'
                  OR LOWER(NAME) LIKE '%%real%%estate%%'
              )
            ORDER BY LEADS_FOUND DESC
            LIMIT %s
        """, (batch_size,))

        files = []
        for row in cursor.fetchall():
            files.append({
                'id': row[0],
                'name': row[1],
                'mimeType': row[2],
                'webViewLink': row[3],
                'leads_found': row[4]
            })

        cursor.close()
        conn.close()

        return files

    def download_file(self, file_id: str, mime_type: str) -> str:
        """Download file content from Google Drive"""
        try:
            # Google Docs files need export
            if 'google' in mime_type and 'document' in mime_type:
                response = self.gdrive_service.files().export(
                    fileId=file_id,
                    mimeType='text/plain'
                ).execute()
                return response

            # Google Sheets - export as CSV
            elif 'google' in mime_type and 'spreadsheet' in mime_type:
                response = self.gdrive_service.files().export(
                    fileId=file_id,
                    mimeType='text/csv'
                ).execute()
                return response

            # Regular files (PDF, TXT, CSV, DOCX, XLSX, etc.)
            else:
                request = self.gdrive_service.files().get_media(fileId=file_id)
                # Execute the request and get the content
                response = request.execute()

                # Response is bytes, try to decode with various encodings
                if isinstance(response, bytes):
                    # Try UTF-8 first
                    try:
                        return response.decode('utf-8')
                    except UnicodeDecodeError:
                        pass

                    # Try common encodings
                    encodings = ['latin-1', 'windows-1252', 'iso-8859-1', 'cp1252']
                    for encoding in encodings:
                        try:
                            return response.decode(encoding)
                        except UnicodeDecodeError:
                            continue

                    # Last resort: ignore errors
                    return response.decode('utf-8', errors='ignore')
                else:
                    return str(response)

        except Exception as e:
            print(f"    ⚠️ Download error: {e}")
            return None

    def _prepare_content_for_llm(self, content: str, file_metadata: Dict) -> str:
        """
        Prepare file content for LLM processing
        For CSV files, extract structured data. For others, use raw content.
        """
        file_name = file_metadata.get('name', '').lower()
        mime_type = file_metadata.get('mimeType', '').lower()

        # Check if this is a CSV file
        if file_name.endswith('.csv') or 'text/csv' in mime_type:
            # Parse CSV and extract relevant columns
            import csv
            import io

            try:
                # Parse CSV
                reader = csv.reader(io.StringIO(content))
                rows = list(reader)

                if len(rows) < 2:
                    return content  # Not enough data, return raw

                headers = rows[0]

                # Find email column
                email_col_idx = None
                for i, header in enumerate(headers):
                    if 'email' in header.lower():
                        email_col_idx = i
                        break

                if email_col_idx is None:
                    return content  # No email column found, return raw

                # Find other relevant columns
                name_cols = []
                for i, header in enumerate(headers):
                    if 'name' in header.lower() or 'first' in header.lower() or 'last' in header.lower():
                        name_cols.append(i)

                phone_col = None
                for i, header in enumerate(headers):
                    if 'phone' in header.lower() or 'mobile' in header.lower():
                        phone_col = i
                        break

                business_col = None
                for i, header in enumerate(headers):
                    if 'business' in header.lower() or 'company' in header.lower():
                        business_col = i
                        break

                # Extract data rows (skip header row)
                extracted_data = []
                for row in rows[1:]:
                    if len(row) <= email_col_idx:
                        continue  # Skip malformed rows

                    email = row[email_col_idx]
                    if not email or '@' not in email:
                        continue  # Skip rows without valid email

                    # Build lead info
                    lead_info = {'email': email}

                    # Add names if available
                    if name_cols:
                        names = [row[i] for i in name_cols if i < len(row) and row[i]]
                        if names:
                            lead_info['name'] = ' '.join(names)

                    # Add phone if available
                    if phone_col is not None and phone_col < len(row):
                        lead_info['phone'] = row[phone_col]

                    # Add business if available
                    if business_col is not None and business_col < len(row):
                        lead_info['business'] = row[business_col]

                    extracted_data.append(lead_info)

                    # Limit to 30 leads for LLM processing (to avoid truncation)
                    if len(extracted_data) >= 30:
                        break

                # Format as text for LLM
                formatted_text = f"Extracted {len(extracted_data)} leads from CSV file:\n\n"
                for i, lead in enumerate(extracted_data[:20], 1):  # Show first 20
                    formatted_text += f"{i}. Email: {lead['email']}"
                    if lead.get('name'):
                        formatted_text += f" | Name: {lead['name']}"
                    if lead.get('phone'):
                        formatted_text += f" | Phone: {lead['phone']}"
                    if lead.get('business'):
                        formatted_text += f" | Business: {lead['business']}"
                    formatted_text += "\n"

                if len(extracted_data) > 20:
                    formatted_text += f"\n... and {len(extracted_data) - 20} more leads\n"

                return formatted_text

            except Exception as e:
                print(f"    ⚠️ CSV parsing error: {e}, using raw content")
                return content
        else:
            # Not a CSV, return raw content (truncated)
            return content

    def enhance_with_llm(self, content: str, file_metadata: Dict) -> List[Dict]:
        """Use GLM-4.7 to extract enhanced lead information"""
        try:
            from openai import OpenAI

            client = OpenAI(
                api_key=self.GLM_API_KEY,
                base_url=self.GLM_API_URL
            )

            # Prepare content (parse CSV if needed)
            prepared_content = self._prepare_content_for_llm(content, file_metadata)

            # Truncate if still too long
            max_content_length = 8000
            truncated_content = prepared_content[:max_content_length]

            # DEBUG: Show content being sent to LLM
            print(f"    📄 Content length: {len(content)} chars (prepared: {len(prepared_content)} chars)")
            print(f"    📄 Content preview:\n{truncated_content[:400]}...")

            prompt = f"""You are a professional lead data enhancement assistant. Analyze the following lead data and enhance it with missing information.

Input data contains basic lead information (emails, names, phones, businesses).

Extract and enhance information in this exact JSON format:
[
  {{
    "email": "email address (required)",
    "name": "Full name if available or can be inferred from business name",
    "phone": "phone number if available",
    "company": "company name or business name",
    "job_title": "job title if available or infer from context (e.g., agent, broker, manager)",
    "context": "brief context about this lead (max 50 words)",
    "confidence": "high|medium|low based on data quality"
  }}
]

IMPORTANT RULES:
- Process ALL emails provided in the input data
- If name is available, use it. If not, infer from business name or leave empty.
- Extract phone numbers if available
- Use business/company name directly from input
- Infer job titles from context (realestate=agent/broker, business=manager/owner, etc.)
- Set confidence: high=has name+phone, medium=has name or company, low=email only
- Return valid JSON only - no markdown formatting
- If NO emails provided in input, return empty JSON array: []

Input Data:
{truncated_content}

Return ONLY the JSON array, nothing else."""

            response = client.chat.completions.create(
                model="glm-4.7",
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=8000,  # Increased to handle more leads
                top_p=0.7
            )

            llm_content = response.choices[0].message.content.strip()

            # DEBUG: Show what LLM returned
            print(f"    📝 LLM response length: {len(llm_content)} chars")
            if len(llm_content) < 500:
                print(f"    📝 LLM response preview: {llm_content[:200]}...")

            # Clean up markdown code blocks if present
            if llm_content.startswith('```'):
                llm_content = llm_content.split('```')[1]
                if llm_content.startswith('json'):
                    llm_content = llm_content[4:]
                llm_content = llm_content.strip()

            # Parse JSON response
            try:
                leads_data = json.loads(llm_content)
                print(f"    📊 LLM extracted {len(leads_data)} enhanced leads")
            except json.JSONDecodeError as e:
                print(f"    ❌ JSON parse error: {e}")
                print(f"    📝 Response preview: {llm_content[:500]}")
                leads_data = []

            return leads_data

        except ImportError:
            print("    ⚠️  OpenAI SDK not installed")
            return []
        except Exception as e:
            print(f"    ❌ LLM enhancement error: {e}")
            return []

    def update_leads_with_enhanced_data(self, enhanced_leads: List[Dict], file_id: str):
        """Update existing leads with enhanced information from LLM"""
        conn = snowflake.connector.connect(**self.snowflake_config)
        cursor = conn.cursor()

        for lead in enhanced_leads:
            try:
                email = lead.get('email')

                if not email:
                    continue

                # Check if lead exists
                cursor.execute(
                    "SELECT ID FROM LEADS WHERE CONTACT_EMAIL = %s",
                    (email,)
                )
                existing = cursor.fetchone()

                if existing:
                    lead_id = existing[0]

                    # Update lead score based on enhanced data
                    confidence = lead.get('confidence', 'medium')
                    base_score = 50

                    if confidence == 'high':
                        base_score = 80
                    elif confidence == 'medium':
                        base_score = 60
                    else:
                        base_score = 40

                    # Add boosts for enhanced data
                    if lead.get('name'):
                        base_score += 10
                    if lead.get('phone'):
                        base_score += 10
                    if lead.get('job_title'):
                        base_score += 5

                    lead_score = min(100, base_score)

                    # Update lead with enhanced score
                    cursor.execute("""
                        UPDATE LEADS
                        SET LEAD_SCORE = %s
                        WHERE ID = %s
                    """, (lead_score, lead_id))

                    self.stats['leads_enhanced'] += 1

                    print(f"      ✨ Enhanced: {email} | Score: {lead_score} | Name: {lead.get('name', 'N/A')}")

                else:
                    # Lead doesn't exist - create it with enhanced data
                    confidence = lead.get('confidence', 'medium')
                    base_score = 50

                    if confidence == 'high':
                        base_score = 80
                    elif confidence == 'medium':
                        base_score = 60
                    else:
                        base_score = 40

                    # Add boosts for enhanced data
                    if lead.get('name'):
                        base_score += 10
                    if lead.get('phone'):
                        base_score += 10
                    if lead.get('job_title'):
                        base_score += 5

                    lead_score = min(100, base_score)

                    # Insert new lead with enhanced data
                    cursor.execute("""
                        INSERT INTO LEADS (
                            COMPANY_NAME, CONTACT_EMAIL, STATUS,
                            LEAD_SCORE, SOURCE
                        ) VALUES (%s, %s, %s, %s, %s)
                    """, (
                        lead.get('company', lead.get('business', 'Unknown')),
                        email,
                        'new',
                        lead_score,
                        'ai_gdrive_llm'  # Mark as LLM-enhanced source
                    ))

                    self.stats['leads_enhanced'] += 1

                    print(f"      ✨ Created: {email} | Score: {lead_score} | Name: {lead.get('name', 'N/A')}")

                conn.commit()

            except Exception as e:
                print(f"      ❌ Error updating lead {email}: {e}")
                self.stats['errors'] += 1

        cursor.close()
        conn.close()

    def process_enhancement_batch(self, batch_size: int = 10):
        """Process one batch of file enhancements"""
        print("=" * 80)
        print("🚀 Lead Enhancement with GLM-4.7")
        print("=" * 80)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Batch size: {batch_size} files")
        print()

        # Get files to enhance
        files = self.get_files_to_enhance(batch_size)

        if not files:
            print("\n✅ No more files to enhance!")
            return

        print(f"📋 Enhancing {len(files)} files...\n")

        for i, file in enumerate(files, 1):
            print(f"[{i}/{len(files)}] {file['name']}")
            print(f"    Previous leads found: {file['leads_found']}")

            try:
                # Download file
                content = self.download_file(file['id'], file['mimeType'])

                if not content:
                    print(f"    ⚠️  Could not download content")
                    continue

                # Enhance with LLM
                enhanced_leads = self.enhance_with_llm(content, file)

                if enhanced_leads:
                    # Update existing leads
                    self.update_leads_with_enhanced_data(enhanced_leads, file['id'])
                    self.stats['files_enhanced'] += 1
                else:
                    print(f"    ℹ️  No enhanced data extracted")

            except Exception as e:
                print(f"    ❌ Error: {e}")
                self.stats['errors'] += 1

        # Summary
        print()
        print("=" * 80)
        print("📊 Enhancement Summary")
        print("=" * 80)
        print(f"  Files enhanced:   {self.stats['files_enhanced']}")
        print(f"  Leads enhanced:   {self.stats['leads_enhanced']}")
        print(f"  Errors:           {self.stats['errors']}")
        print(f"  Completed at:     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 80)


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
        description='Enhance existing leads with GLM-4.7 LLM',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Enhance top 5 files with most leads
  python enhance_leads_with_llm.py --batch-size 5

  # Enhance more files in one batch
  python enhance_leads_with_llm.py --batch-size 10

Note: Run this AFTER processing all files with regex (Phase 1).
        """
    )

    parser.add_argument(
        '--batch-size',
        type=int,
        default=5,
        help='Number of files to enhance (default: 5)'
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
        print("❌ Error: Missing Snowflake configuration")
        print("   Please set: SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD")
        sys.exit(1)

    # Run enhancer
    try:
        enhancer = LeadEnhancer(None, config)
        enhancer.process_enhancement_batch(args.batch_size)
    except KeyboardInterrupt:
        print("\n\n⚠️  Enhancement interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
