#!/usr/bin/env python3
"""
Incremental Google Drive File Processor
=========================================
Processes Google Drive files in batches via cron job.

This is Phase 2 of the AI GDrive Lead Extraction System.
It processes files that were indexed by gdrive_indexer.py and extracts
lead information (emails, companies, context).

Usage:
    python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 10

Schedule with cron job (setup_cron.sh):
    Runs every hour to process N files from the pending queue
"""

import os
import sys
import re
import json
import argparse
import time
import hmac
import hashlib
import base64
import requests
from datetime import datetime, timedelta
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

try:
    import snowflake.connector
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False


class GDriveIncrementalProcessor:
    """Process GDrive files in batches and extract lead information"""

    # Supported file types (MIME types)
    SUPPORTED_TYPES = [
        'application/pdf',
        'text/plain',
        'application/vnd.google-apps.document',
        'application/vnd.google-apps.spreadsheet',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'text/csv',
        'application/msword',
        'application/vnd.ms-excel',
        'application/rtf',
    ]

    # GLM-4 API Configuration
    GLM_API_URL = "https://api.z.ai/api/paas/v4/"  # Correct Z.AI API endpoint
    GLM_API_KEY = os.getenv('GLM_API_KEY', '62fb150019b3410da3a4bceab9cfb7b5.QrH5KqmbI0E0NcTq')

    @staticmethod
    def _generate_zhipu_token(api_key: str) -> str:
        """
        Generate JWT token for Zhipu AI API
        API key format: id.secret
        """
        try:
            # Split API key
            if '.' not in api_key:
                raise ValueError("Invalid API key format")

            api_id, api_secret = api_key.split('.', 1)

            # Create JWT payload
            # Zhipu AI uses milliseconds since epoch
            now = datetime.utcnow()
            exp_time = now + timedelta(hours=1)
            payload = {
                'api_key': api_id,
                'exp': int(exp_time.timestamp() * 1000),  # Milliseconds
                'timestamp': int(now.timestamp() * 1000)  # Milliseconds
            }

            # Encode header
            header = {
                'alg': 'HS256',
                'sign_type': 'SIGN'
            }

            # Base64 encode
            def base64url_encode(data):
                return base64.urlsafe_b64encode(data).rstrip(b'=').decode('utf-8')

            # Encode header and payload
            header_encoded = base64url_encode(json.dumps(header, separators=(',', ':')).encode())
            payload_encoded = base64url_encode(json.dumps(payload, separators=(',', ':')).encode())

            # Create signature
            message = f"{header_encoded}.{payload_encoded}"
            signature = hmac.new(
                api_secret.encode(),
                message.encode(),
                hashlib.sha256
            ).digest()

            signature_encoded = base64url_encode(signature)

            # Combine to form JWT
            token = f"{header_encoded}.{payload_encoded}.{signature_encoded}"
            return token

        except Exception as e:
            print(f"    ⚠️  Token generation error: {e}")
            return None

    def __init__(self, gdrive_credentials_path: Optional[str] = None, snowflake_config: Dict = None, use_llm: bool = True):
        """
        Initialize GDrive Processor

        Args:
            gdrive_credentials_path: Path to Google service account JSON (optional, uses ADC if not provided)
            snowflake_config: Snowflake connection configuration
            use_llm: Whether to use GLM-4 LLM for extraction (default: True)
        """
        if not GOOGLE_AVAILABLE:
            raise ImportError("Google Drive libraries not installed")

        if not SNOWFLAKE_AVAILABLE:
            raise ImportError("Snowflake connector not installed")

        self.gdrive_service = self._init_gdrive(gdrive_credentials_path)
        self.snowflake_config = snowflake_config or {}
        self.use_llm = use_llm
        self.stats = {
            'files_processed': 0,
            'leads_found': 0,
            'leads_created': 0,
            'leads_updated': 0,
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
            return service

        except Exception as e:
            if credentials_path is None and not os.path.exists('token.json'):
                raise Exception(
                    f"Failed to initialize Google Drive: {e}\n\n"
                    "To authenticate, run: python auth_helper.py"
                )
            else:
                raise Exception(f"Failed to initialize Google Drive: {e}")

    def get_pending_files(self, batch_size: int = 10, reprocess: bool = False) -> List[Dict]:
        """
        Get next batch of files from database

        Args:
            batch_size: Number of files to process in this run
            reprocess: If True, get already-processed files instead of pending ones

        Returns:
            List of file metadata
        """
        try:
            conn = snowflake.connector.connect(**self.snowflake_config)
            cursor = conn.cursor()

            # Build supported types list for SQL
            types_list = ", ".join([f"'{t}'" for t in self.SUPPORTED_TYPES])

            # Different query based on reprocess flag
            if reprocess:
                cursor.execute(f"""
                    SELECT ID, NAME, MIME_TYPE, WEB_VIEW_LINK, MODIFIED_TIME
                    FROM GDRIVE_FILES
                    WHERE STATUS = 'processed'
                      AND MIME_TYPE IN ({types_list})
                      AND LEADS_FOUND > 0
                    ORDER BY LEADS_FOUND DESC, MODIFIED_TIME DESC
                    LIMIT %s
                """, (batch_size,))
            else:
                cursor.execute(f"""
                    SELECT ID, NAME, MIME_TYPE, WEB_VIEW_LINK, MODIFIED_TIME
                    FROM GDRIVE_FILES
                    WHERE STATUS = 'pending'
                      AND MIME_TYPE IN ({types_list})
                    ORDER BY MODIFIED_TIME DESC
                    LIMIT %s
                """, (batch_size,))

            files = []
            for row in cursor.fetchall():
                files.append({
                    'id': row[0],
                    'name': row[1],
                    'mimeType': row[2],
                    'webViewLink': row[3],
                    'modifiedTime': str(row[4])
                })

            cursor.close()
            conn.close()

            return files

        except Exception as e:
            print(f"❌ Error getting pending files: {e}")
            return []

    def download_file(self, file_id: str, mime_type: str) -> Optional[str]:
        """
        Download file content from Google Drive

        Args:
            file_id: Google Drive file ID
            mime_type: File MIME type

        Returns:
            File content as text string
        """
        try:
            # Google Docs files need export
            if 'google' in mime_type and 'document' in mime_type:
                response = self.gdrive_service.files().export(
                    fileId=file_id,
                    mimeType='text/plain'
                ).execute()
                return response

            # Google Sheets
            elif 'google' in mime_type and 'spreadsheet' in mime_type:
                response = self.gdrive_service.files().export(
                    fileId=file_id,
                    mimeType='text/csv'
                ).execute()
                return response

            # Regular files (PDF, TXT, DOCX, XLSX, etc.)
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

        except HttpError as e:
            if e.resp.status == 403:
                raise Exception("Access denied - check permissions")
            elif e.resp.status == 404:
                raise Exception("File not found or deleted")
            else:
                raise Exception(f"Google Drive API error: {e}")
        except Exception as e:
            raise Exception(f"Download error: {e}")

    def _extract_leads_with_llm(self, content: str, file_metadata: Dict) -> List[Dict]:
        """
        Use GLM-4 LLM to intelligently extract lead information from content

        Args:
            content: File text content
            file_metadata: File metadata from Google Drive

        Returns:
            List of lead dictionaries with enhanced information
        """
        # Truncate content if too long (GLM-4 has token limits)
        max_content_length = 8000  # Leave room for system prompt
        truncated_content = content[:max_content_length]

        prompt = f"""You are a professional lead extraction assistant. Analyze the following document content and extract ALL potential business leads.

CRITICAL: Extract EVERY SINGLE email address you find, even if it looks generic or incomplete.

Extract information in this exact JSON format:
[
  {{
    "first_name": "First name if available",
    "last_name": "Last name if available",
    "email": "email address (required)",
    "phone": "phone number if available (format: +1-xxx-xxx-xxxx or xxx-xxx-xxxx)",
    "company": "company name or business name",
    "website": "company website URL if available (format: https://example.com)",
    "role": "job title or position (e.g., CEO, Manager, Agent, Broker)",
    "linkedin_company_url": "LinkedIn company page URL if available (format: https://www.linkedin.com/company/...)",
    "linkedin_profile_url": "LinkedIn profile URL if available (format: https://www.linkedin.com/in/...)",
    "context": "brief context about this lead (max 100 words)",
    "confidence": "high|medium|low based on data quality"
  }}
]

IMPORTANT RULES:
- Extract EVERY valid email address found - do NOT skip any emails
- Include emails like info@, support@, sales@, admin@, etc.
- Split full names into first_name and last_name when possible
- Extract phone numbers in standard format (include country code if available)
- Extract company websites - look for http://, https://, www., or domain.com
- Extract LinkedIn URLs - both company pages and personal profiles
- Extract job titles/roles from context (e.g., "CEO", "Sales Manager", "Real Estate Agent")
- Set confidence: high=has name+phone+company, medium=has name or company, low=email only
- Return valid JSON only - no markdown formatting
- If NO emails found, return empty JSON array: []

Document Content (truncated to 8000 chars):
{truncated_content}

Return ONLY the JSON array, nothing else."""

        try:
            # Use OpenAI SDK with Z.AI endpoint (simpler authentication)
            from openai import OpenAI

            client = OpenAI(
                api_key=self.GLM_API_KEY,
                base_url=self.GLM_API_URL
            )

            response = client.chat.completions.create(
                model="glm-4.7",  # Correct model name from docs
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=4000,
                top_p=0.7
            )

            llm_content = response.choices[0].message.content.strip()

            # Debug: Show what LLM returned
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
            leads_data = json.loads(llm_content)

            print(f"    📊 Parsed {len(leads_data)} leads from LLM response")

            # Convert to our lead format
            leads = []
            for lead_data in leads_data:
                email = lead_data.get('email', '').strip()

                if not email or '@' not in email:
                    continue

                # Skip invalid emails
                if any(x in email.lower() for x in ['example', 'test', 'localhost']):
                    continue

                # Split name into first and last if needed
                full_name = lead_data.get('name', '').strip()
                first_name = lead_data.get('first_name', '').strip()
                last_name = lead_data.get('last_name', '').strip()

                # If first/last not provided but full name is, try to split it
                if not first_name and not last_name and full_name:
                    name_parts = full_name.split(None, 1)  # Split on first space
                    first_name = name_parts[0] if len(name_parts) > 0 else ''
                    last_name = name_parts[1] if len(name_parts) > 1 else ''

                lead = {
                    'email': email,
                    'first_name': first_name,
                    'last_name': last_name,
                    'phone': lead_data.get('phone', '').strip(),
                    'company_name': lead_data.get('company', email.split('@')[1].split('.')[0] if '@' in email else 'Unknown'),
                    'website': lead_data.get('website', '').strip(),
                    'role': lead_data.get('role', '').strip(),
                    'linkedin_company_url': lead_data.get('linkedin_company_url', '').strip(),
                    'linkedin_profile_url': lead_data.get('linkedin_profile_url', '').strip(),
                    'context': lead_data.get('context', '')[:200],
                    'confidence': lead_data.get('confidence', 'medium'),
                    'source_file': file_metadata.get('name', ''),
                    'source_file_id': file_metadata.get('id', ''),
                    'source_file_url': file_metadata.get('webViewLink', ''),
                }

                leads.append(lead)

            print(f"    🤖 AI extracted {len(leads)} enhanced leads with GLM-4.7")
            return leads

        except ImportError:
            print("    ⚠️  OpenAI SDK not installed, falling back to regex")
            return self._extract_leads_with_regex(content, file_metadata)
        except json.JSONDecodeError as e:
            print(f"    ⚠️  LLM JSON parsing error: {e}")
            # Fallback to regex
            return self._extract_leads_with_regex(content, file_metadata)
        except Exception as e:
            print(f"    ⚠️  LLM extraction error: {e}")
            # Fallback to regex
            return self._extract_leads_with_regex(content, file_metadata)

    def _extract_leads_with_regex(self, content: str, file_metadata: Dict) -> List[Dict]:
        """
        Extract lead information using regex patterns (fallback method)

        Args:
            content: File text content
            file_metadata: File metadata from Google Drive

        Returns:
            List of lead dictionaries
        """
        leads = []

        # Email pattern (RFC 5322 compliant)
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, content, re.IGNORECASE)

        if not emails:
            return leads

        # Deduplicate emails while preserving order
        seen = set()
        unique_emails = []
        for email in emails:
            if email.lower() not in seen:
                seen.add(email.lower())
                unique_emails.append(email)

        # Extract company names (common patterns)
        company_patterns = [
            r'(?:company|organization|business|firm|enterprise)[:\s]+([A-Z][A-Za-z0-9\s&]+(?:Inc|LLC|Ltd|Corp|Co|Company)?)',
            r'@([A-Za-z0-9-]+)\.[A-Za-z]{2,}',  # Domain name
            r'(?:from|at)\s+([A-Z][A-Za-z0-9\s&]+)'
        ]

        companies = set()
        for pattern in company_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            companies.update(matches)

        # Extract context (surrounding text for each email)
        for email in unique_emails:
            # Skip common invalid emails
            if any(x in email.lower() for x in ['example', 'test', 'localhost', 'noreply']):
                continue

            # Find email context (200 chars before and after)
            email_lower = content.lower()
            email_index = email_lower.find(email.lower())

            if email_index != -1:
                start = max(0, email_index - 200)
                end = min(len(content), email_index + 200)
                context = content[start:end].strip()

                # Extract potential company from context or domain
                domain = email.split('@')[1].split('.')[0]
                company = list(companies)[0] if companies else domain.title()

                leads.append({
                    'email': email,
                    'company_name': company,
                    'context': context,
                    'source_file': file_metadata.get('name', ''),
                    'source_file_id': file_metadata.get('id', ''),
                    'source_file_url': file_metadata.get('webViewLink', ''),
                })

        return leads

    def extract_leads(self, content: str, file_metadata: Dict) -> List[Dict]:
        """
        Extract lead information from file content
        Uses LLM if enabled, otherwise falls back to regex

        Args:
            content: File text content
            file_metadata: File metadata from Google Drive

        Returns:
            List of lead dictionaries
        """
        if self.use_llm:
            print("    🤖 Using GLM-4 AI for extraction...")
            return self._extract_leads_with_llm(content, file_metadata)
        else:
            print("    🔍 Using regex extraction...")
            return self._extract_leads_with_regex(content, file_metadata)

    def store_leads(self, leads: List[Dict], file_id: str):
        """
        Store extracted leads in Snowflake

        Args:
            leads: List of lead dictionaries
            file_id: Google Drive file ID
        """
        try:
            conn = snowflake.connector.connect(**self.snowflake_config)
            cursor = conn.cursor()

            for lead in leads:
                try:
                    email = lead['email']
                    company_name = lead.get('company_name', 'Unknown')

                    # Calculate lead score based on confidence and available data
                    confidence = lead.get('confidence', 'medium')
                    base_score = 50

                    if confidence == 'high':
                        base_score = 80
                    elif confidence == 'medium':
                        base_score = 60
                    else:  # low
                        base_score = 40

                    # Boost score for additional data
                    if lead.get('first_name'):
                        base_score += 5
                    if lead.get('last_name'):
                        base_score += 5
                    if lead.get('phone'):
                        base_score += 10
                    if lead.get('website'):
                        base_score += 5
                    if lead.get('role'):
                        base_score += 5
                    if lead.get('linkedin_company_url'):
                        base_score += 5
                    if lead.get('linkedin_profile_url'):
                        base_score += 5

                    lead_score = min(100, base_score)

                    # Check if lead exists
                    cursor.execute(
                        "SELECT ID, SOURCE FROM LEADS WHERE CONTACT_EMAIL = %s",
                        (email,)
                    )
                    existing = cursor.fetchone()

                    if existing:
                        lead_id, source = existing[0], existing[1]

                        # Update existing lead with new data if we have more information
                        update_fields = []
                        update_values = []

                        # Build update query dynamically based on what data we have
                        if lead.get('first_name'):
                            update_fields.append("FIRST_NAME = %s")
                            update_values.append(lead.get('first_name'))
                        if lead.get('last_name'):
                            update_fields.append("LAST_NAME = %s")
                            update_values.append(lead.get('last_name'))
                        if lead.get('phone'):
                            update_fields.append("PHONE = %s")
                            update_values.append(lead.get('phone'))
                        if lead.get('company_name'):
                            update_fields.append("COMPANY_NAME = %s")
                            update_values.append(lead.get('company_name'))
                        if lead.get('website'):
                            update_fields.append("WEBSITE = %s")
                            update_values.append(lead.get('website'))
                        if lead.get('role'):
                            update_fields.append("ROLE = %s")
                            update_values.append(lead.get('role'))
                        if lead.get('linkedin_company_url'):
                            update_fields.append("LINKEDIN_COMPANY_URL = %s")
                            update_values.append(lead.get('linkedin_company_url'))
                        if lead.get('linkedin_profile_url'):
                            update_fields.append("LINKEDIN_PROFILE_URL = %s")
                            update_values.append(lead.get('linkedin_profile_url'))

                        # Always update score if it's higher
                        update_fields.append("LEAD_SCORE = GREATEST(COALESCE(LEAD_SCORE, 0), %s)")
                        update_values.append(lead_score)

                        if update_fields:
                            update_values.append(lead_id)
                            update_query = f"UPDATE LEADS SET {', '.join(update_fields)} WHERE ID = %s"
                            cursor.execute(update_query, update_values)

                        self.stats['leads_updated'] += 1

                    else:
                        # Insert new lead with all available fields
                        cursor.execute("""
                            INSERT INTO LEADS (
                                COMPANY_NAME, CONTACT_EMAIL, FIRST_NAME, LAST_NAME,
                                PHONE, WEBSITE, ROLE, LINKEDIN_COMPANY_URL, LINKEDIN_PROFILE_URL,
                                STATUS, LEAD_SCORE, SOURCE
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """, (
                            company_name,
                            email,
                            lead.get('first_name') or None,
                            lead.get('last_name') or None,
                            lead.get('phone') or None,
                            lead.get('website') or None,
                            lead.get('role') or None,
                            lead.get('linkedin_company_url') or None,
                            lead.get('linkedin_profile_url') or None,
                            'new',
                            lead_score,
                            'ai_gdrive'
                        ))

                        self.stats['leads_created'] += 1

                    # Log LLM-extracted details for verification
                    if self.use_llm and confidence:
                        first_name = lead.get('first_name', 'N/A')
                        last_name = lead.get('last_name', 'N/A')
                        phone = lead.get('phone', 'N/A')
                        role = lead.get('role', 'N/A')
                        website = lead.get('website', 'N/A')
                        linkedin = lead.get('linkedin_profile_url', 'N/A')
                        print(f"      ✨ {first_name} {last_name} | {email} | {phone} | {role} | {website} | {linkedin} | Score: {lead_score}")

                    conn.commit()

                except Exception as e:
                    print(f"      ❌ Error storing lead {email}: {e}")
                    self.stats['errors'] += 1

            # Update file status
            cursor.execute("""
                UPDATE GDRIVE_FILES
                SET STATUS = 'processed',
                    LEADS_FOUND = %s,
                    PROCESSED_AT = CURRENT_TIMESTAMP()
                WHERE ID = %s
            """, (len(leads), file_id))

            conn.commit()
            cursor.close()
            conn.close()

        except Exception as e:
            raise Exception(f"Database error: {e}")

    def mark_processed(self, file_id: str, leads_count: int):
        """Mark file as processed"""
        try:
            conn = snowflake.connector.connect(**self.snowflake_config)
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE GDRIVE_FILES
                SET STATUS = 'processed', LEADS_FOUND = %s, PROCESSED_AT = CURRENT_TIMESTAMP()
                WHERE ID = %s
            """, (leads_count, file_id))
            conn.commit()
            cursor.close()
            conn.close()
        except Exception as e:
            print(f"      ⚠️  Error marking file processed: {e}")

    def mark_failed(self, file_id: str, error_msg: str):
        """Mark file as failed"""
        try:
            conn = snowflake.connector.connect(**self.snowflake_config)
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE GDRIVE_FILES
                SET STATUS = 'failed', ERROR_MESSAGE = %s, LAST_RETRY_AT = CURRENT_TIMESTAMP()
                WHERE ID = %s
            """, (error_msg[:1000], file_id))
            conn.commit()
            cursor.close()
            conn.close()
        except Exception as e:
            print(f"      ⚠️  Error marking file failed: {e}")

    def process_batch(self, batch_size: int = 10, delay: float = 0.5, reprocess: bool = False):
        """
        Process one batch of files

        Args:
            batch_size: Number of files to process
            delay: Delay between files (to avoid API quota)
            reprocess: If True, reprocess already-processed files
        """
        print("\n" + "=" * 60)
        if reprocess:
            print("⚙️  Reprocessing GDrive Files")
        else:
            print("⚙️  Incremental GDrive Processor")
        print("=" * 60)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Batch size: {batch_size} files")
        print(f"Mode: {'Reprocess existing files' if reprocess else 'Process pending files'}")

        # Get files to process
        files = self.get_pending_files(batch_size, reprocess=reprocess)

        if not files:
            print("\n✅ No pending files to process!")
            print("   All files have been processed or no files match criteria")
            return

        print(f"\n📋 Processing {len(files)} files...\n")

        for i, file in enumerate(files, 1):
            print(f"[{i}/{len(files)}] {file['name'][:50]}")

            try:
                # Mark as processing
                conn = snowflake.connector.connect(**self.snowflake_config)
                cursor = conn.cursor()
                cursor.execute("UPDATE GDRIVE_FILES SET STATUS = 'processing' WHERE ID = %s", (file['id'],))
                conn.commit()
                cursor.close()
                conn.close()

                # Download content
                try:
                    content = self.download_file(file['id'], file['mimeType'])
                except Exception as e:
                    print(f"      ⚠️  Download failed: {e}")
                    self.mark_failed(file['id'], str(e))
                    self.stats['errors'] += 1
                    time.sleep(delay)
                    continue

                if not content:
                    print(f"      ⚠️  No content downloaded")
                    self.mark_failed(file['id'], "No content")
                    time.sleep(delay)
                    continue

                # Extract leads
                leads = self.extract_leads(content, file)

                if leads:
                    print(f"      ✅ Found {len(leads)} leads")
                    self.store_leads(leads, file['id'])
                    self.stats['leads_found'] += len(leads)
                else:
                    print(f"      ℹ️  No leads found")
                    self.mark_processed(file['id'], 0)

                self.stats['files_processed'] += 1

                # Small delay to avoid API quota
                if i < len(files):
                    time.sleep(delay)

            except Exception as e:
                print(f"      ❌ Error: {e}")
                self.mark_failed(file['id'], str(e))
                self.stats['errors'] += 1

        # Summary
        print("\n" + "=" * 60)
        print("📊 Batch Processing Summary")
        print("=" * 60)
        print(f"  Files processed: {self.stats['files_processed']}")
        print(f"  Leads found:     {self.stats['leads_found']}")
        print(f"  Leads created:   {self.stats['leads_created']}")
        print(f"  Leads updated:   {self.stats['leads_updated']}")
        print(f"  Errors:          {self.stats['errors']}")
        print(f"  Completed at:    {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)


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
        description='Process Google Drive files and extract lead information',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process pending files with AI extraction (default)
  python gdrive_processor.py --batch-size 10

  # Reprocess already-processed files to extract additional fields
  python gdrive_processor.py --batch-size 10 --reprocess

  # Using service account credentials
  python gdrive_processor.py --gdrive-credentials gdrive-credentials.json --batch-size 10

  # Test with small batch
  python gdrive_processor.py --batch-size 3 --reprocess

  # Custom delay between files
  python gdrive_processor.py --batch-size 20 --delay 1.0 --reprocess

Note: If your org blocks service account keys, run 'bash setup_adc_auth.sh' first.
        """
    )

    parser.add_argument(
        '--gdrive-credentials',
        required=False,
        help='Path to Google service account JSON file (optional, uses ADC if not provided)'
    )

    parser.add_argument(
        '--batch-size',
        type=int,
        default=int(os.getenv('BATCH_SIZE', 10)),
        help='Number of files to process (default: 10 or BATCH_SIZE env var)'
    )

    parser.add_argument(
        '--delay',
        type=float,
        default=0.5,
        help='Delay between files in seconds (default: 0.5)'
    )

    parser.add_argument(
        '--reprocess',
        action='store_true',
        help='Reprocess already-processed files to extract additional fields (phone, name, website, LinkedIn, etc.)'
    )

    parser.add_argument(
        '--use-llm',
        action='store_true',
        default=True,
        help='Use GLM-4 AI for intelligent lead extraction (default: enabled)'
    )

    parser.add_argument(
        '--no-llm',
        action='store_true',
        help='Disable LLM and use regex extraction instead'
    )

    parser.add_argument(
        '--env',
        default='.env',
        help='Path to .env file (default: .env)'
    )

    args = parser.parse_args()

    # Determine if LLM should be used
    use_llm = args.use_llm and not args.no_llm

    # Load environment variables
    try:
        from dotenv import load_dotenv
        load_dotenv(args.env)
    except ImportError:
        pass

    # Validate Snowflake config
    config = load_snowflake_config()
    if not all([config['account'], config['user'], config['password']]):
        print("❌ Error: Missing Snowflake configuration")
        print("   Please set: SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD")
        sys.exit(1)

    # Run processor
    try:
        processor = GDriveIncrementalProcessor(
            args.gdrive_credentials,
            config,
            use_llm=use_llm
        )
        processor.process_batch(args.batch_size, args.delay, reprocess=args.reprocess)
    except KeyboardInterrupt:
        print("\n\n⚠️  Processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
