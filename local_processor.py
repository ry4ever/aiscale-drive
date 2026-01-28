#!/usr/bin/env python3
"""
Local File Lead Processor
==========================
Process files from local gdrive-data directory and extract lead information.

This bypasses Google Drive API authentication and works directly with local files.

Usage:
    python local_processor.py --batch-size 10
    python local_processor.py --reprocess  # Re-process already processed files

Supported file types:
- PDF (.pdf)
- Text files (.txt, .csv)
- Word documents (.docx, .doc)
- Excel files (.xlsx, .xls)
"""

import os
import sys
import re
import json
import argparse
import time
from datetime import datetime
from typing import List, Dict, Optional
from pathlib import Path

try:
    import snowflake.connector
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False
    print("❌ Snowflake connector not installed!")
    print("   Run: pip install snowflake-connector-python")
    sys.exit(1)


class LocalFileProcessor:
    """Process local files and extract lead information"""

    # GLM-4 API Configuration
    GLM_API_URL = "https://api.z.ai/api/paas/v4/"
    GLM_API_KEY = os.getenv('GLM_API_KEY', '62fb150019b3410da3a4bceab9cfb7b5.QrH5KqmbI0E0NcTq')

    # Supported file extensions
    SUPPORTED_EXTENSIONS = ['.pdf', '.txt', '.csv', '.docx', '.doc', '.xlsx', '.xls', '.rtf']

    def __init__(self, data_dir: str = 'gdrive-data', snowflake_config: Dict = None):
        """
        Initialize Local File Processor

        Args:
            data_dir: Directory containing files to process
            snowflake_config: Snowflake connection configuration
        """
        self.data_dir = Path(data_dir)
        self.snowflake_config = snowflake_config or {}
        self.stats = {
            'files_processed': 0,
            'leads_found': 0,
            'leads_created': 0,
            'leads_updated': 0,
            'errors': 0
        }

        # Create data directory if it doesn't exist
        self.data_dir.mkdir(exist_ok=True)

    def _process_csv_file(self, file_path: Path) -> List[Dict]:
        """
        Process CSV file and extract leads directly (more accurate than LLM for structured data)

        Args:
            file_path: Path to the CSV file

        Returns:
            List of lead dictionaries
        """
        import csv
        import io

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Parse CSV
            reader = csv.reader(io.StringIO(content))
            rows = list(reader)

            if len(rows) < 2:
                print(f"      ⚠️  CSV has no data rows")
                return []

            headers = [h.strip().lower() for h in rows[0]]

            # Create column mapping (prioritize "first name" over "firstname")
            col_map = {}

            # First pass: prioritize exact matches
            for i, header in enumerate(headers):
                if header == 'email' and 'email' not in col_map:
                    col_map['email'] = i
                elif header == 'first name' and 'first_name' not in col_map:
                    col_map['first_name'] = i
                elif header == 'last name' and 'last_name' not in col_map:
                    col_map['last_name'] = i
                elif header == 'full name' and 'full_name' not in col_map:
                    col_map['full_name'] = i
                elif header == 'phone' and 'phone' not in col_map:
                    col_map['phone'] = i
                elif header == 'company' and 'company' not in col_map:
                    col_map['company'] = i
                elif header == 'job title' and 'role' not in col_map:
                    col_map['role'] = i
                elif header == 'linkedin url' and 'linkedin' not in col_map:
                    col_map['linkedin'] = i

            # Second pass: map remaining columns using pattern matching
            for i, header in enumerate(headers):
                if 'email' in header and 'email' not in col_map:
                    col_map['email'] = i
                elif 'first' in header and 'name' in header and 'first_name' not in col_map:
                    col_map['first_name'] = i
                elif 'last' in header and 'name' in header and 'last_name' not in col_map:
                    col_map['last_name'] = i
                elif 'full' in header and 'name' in header and 'full_name' not in col_map:
                    col_map['full_name'] = i
                elif 'phone' in header and 'phone' not in col_map:
                    col_map['phone'] = i
                elif 'company' in header and 'company' not in col_map:
                    col_map['company'] = i
                elif 'account' in header and 'company' not in col_map:
                    col_map['company'] = i
                elif ('job' in header or 'title' in header) and 'role' not in col_map:
                    col_map['role'] = i
                elif 'linkedin' in header and 'linkedin' not in col_map:
                    col_map['linkedin'] = i
                elif 'website' in header and 'website' not in col_map:
                    col_map['website'] = i

            print(f"      📊 CSV columns found: {list(col_map.keys())}")
            print(f"      📝 CSV headers: {headers[:15]}...")  # Show first 15 headers
            print(f"      🔍 First 3 data rows for debugging:")
            for i, row in enumerate(rows[1:4], 1):
                if row and len(row) > 0:
                    print(f"         Row {i}: {row[:min(8, len(row))]}")  # Show first 8 columns

            # Extract leads from data rows
            leads = []
            for row in rows[1:]:
                if not row or len(row) == 0:
                    continue

                # Get email
                email_idx = col_map.get('email')
                if email_idx is None or email_idx >= len(row):
                    continue

                email = row[email_idx].strip() if email_idx < len(row) else ''
                if not email or '@' not in email:
                    continue

                # Skip invalid emails
                if any(x in email.lower() for x in ['example', 'test', 'localhost', 'noreply']):
                    continue

                # Extract other fields
                first_name = row[col_map['first_name']].strip() if 'first_name' in col_map and col_map['first_name'] < len(row) else ''
                last_name = row[col_map['last_name']].strip() if 'last_name' in col_map and col_map['last_name'] < len(row) else ''

                # Debug: Show raw extraction
                if len(leads) < 3:
                    print(f"         🔍 Raw extraction: first_name_col={col_map.get('first_name')}, last_name_col={col_map.get('last_name')}")
                    print(f"         🔍 Raw values: first_name='{first_name}', last_name='{last_name}'")

                # Handle Full Name column
                if 'full_name' in col_map and col_map['full_name'] < len(row):
                    full_name_val = row[col_map['full_name']].strip()
                    if full_name_val and not first_name and not last_name:
                        # Split full name into first and last
                        # Handle common patterns: "FirstName LastName", "FirstName MiddleName LastName", etc.
                        name_parts = full_name_val.split()
                        if len(name_parts) >= 2:
                            # Take first word as first name, last word as last name
                            first_name = name_parts[0]
                            last_name = ' '.join(name_parts[1:])
                        elif len(name_parts) == 1:
                            first_name = name_parts[0]
                            last_name = ''

                # If First name column contains full name (common issue), split it
                # Check if last_name is empty OR if it's just a suffix (Jr, Sr, III, etc.)
                suffixes = ['jr', 'sr', 'ii', 'iii', 'iv', 'v', 'vi', 'md', 'phd', 'esq', 'dds']
                is_suffix = last_name.lower().replace('.', '').replace(',', '') in suffixes if last_name else False

                if first_name and ' ' in first_name and (not last_name or is_suffix):
                    name_parts = first_name.split(None, 1)  # Split on first space
                    first_name = name_parts[0]
                    middle_name = name_parts[1] if len(name_parts) > 1 else ''
                    # Combine middle name with last name (or suffix)
                    last_name = middle_name + (' ' + last_name if last_name else '')

                    if len(leads) < 3:
                        print(f"         🔍 After splitting: first_name='{first_name}', last_name='{last_name}'")

                # Combine first + last if we have both but first looks like it contains last name too
                if first_name and last_name and last_name.lower() in [x.lower() for x in ['jr', 'sr', 'ii', 'iii', 'iv', 'md', 'phd']]:
                    # Last name is a suffix, keep first_name as is but it might contain last name
                    pass  # Keep as is
                elif first_name and ' ' in first_name:
                    # First name still has spaces, might be "FirstName MiddleName"
                    name_parts = first_name.split()
                    first_name = name_parts[0]
                    if len(name_parts) > 1:
                        last_name = ' '.join(name_parts[1:]) + (' ' + last_name if last_name else '')

                # Debug: Show extracted names for first few leads
                if len(leads) < 3:
                    print(f"         🔍 Extracted: first_name='{first_name}', last_name='{last_name}', email='{email}'")

                phone = row[col_map['phone']].strip() if 'phone' in col_map and col_map['phone'] < len(row) else ''

                # Try multiple phone columns
                if not phone and 'phone number' in headers:
                    phone_idx = headers.index('phone number')
                    if phone_idx < len(row):
                        phone = row[phone_idx].strip()

                company = row[col_map['company']].strip() if 'company' in col_map and col_map['company'] < len(row) else ''

                role = row[col_map['role']].strip() if 'role' in col_map and col_map['role'] < len(row) else ''

                linkedin = row[col_map['linkedin']].strip() if 'linkedin' in col_map and col_map['linkedin'] < len(row) else ''
                website = row[col_map['website']].strip() if 'website' in col_map and col_map['website'] < len(row) else ''

                # Calculate confidence based on available data
                confidence = 'low'
                if first_name or last_name:
                    confidence = 'medium'
                if phone and company:
                    confidence = 'high'

                lead = {
                    'email': email,
                    'first_name': first_name,
                    'last_name': last_name,
                    'phone': phone,
                    'company_name': company or email.split('@')[1].split('.')[0] if '@' in email else 'Unknown',
                    'website': website,
                    'role': role,
                    'linkedin_company_url': '',
                    'linkedin_profile_url': linkedin,
                    'context': f'From CSV: {file_path.name}',
                    'confidence': confidence,
                    'source_file': file_path.name,
                    'source_file_id': file_path.name,
                    'source_file_url': f"local://{file_path.name}",
                }

                leads.append(lead)

            return leads

        except Exception as e:
            print(f"      ⚠️  CSV processing error: {e}")
            return None

    def _read_file_content(self, file_path: Path) -> Optional[str]:
        """
        Read file content based on file type

        Args:
            file_path: Path to the file

        Returns:
            File content as text string
        """
        try:
            file_ext = file_path.suffix.lower()

            # PDF files
            if file_ext == '.pdf':
                try:
                    import PyPDF2
                    with open(file_path, 'rb') as f:
                        reader = PyPDF2.PdfReader(f)
                        content = ""
                        for page in reader.pages:
                            content += page.extract_text() + "\n"
                        return content
                except ImportError:
                    print("      ⚠️  PyPDF2 not installed, skipping PDF")
                    return None
                except Exception as e:
                    print(f"      ⚠️  PDF read error: {e}")
                    return None

            # Text files (txt, csv)
            elif file_ext in ['.txt', '.csv', '.rtf']:
                try:
                    # Try multiple encodings
                    encodings = ['utf-8', 'latin-1', 'windows-1252', 'iso-8859-1']
                    for encoding in encodings:
                        try:
                            with open(file_path, 'r', encoding=encoding) as f:
                                return f.read()
                        except UnicodeDecodeError:
                            continue
                    return None
                except Exception as e:
                    print(f"      ⚠️  Text read error: {e}")
                    return None

            # Word documents
            elif file_ext in ['.docx', '.doc']:
                try:
                    import docx
                    doc = docx.Document(file_path)
                    content = "\n".join([para.text for para in doc.paragraphs])
                    return content
                except ImportError:
                    print("      ⚠️  python-docx not installed, skipping DOCX")
                    return None
                except Exception as e:
                    print(f"      ⚠️  DOCX read error: {e}")
                    return None

            # Excel files
            elif file_ext in ['.xlsx', '.xls']:
                try:
                    import openpyxl
                    wb = openpyxl.load_workbook(file_path, read_only=True)
                    content = ""
                    for sheet in wb.worksheets:
                        for row in sheet.iter_rows(values_only=True):
                            # Filter out None values and join
                            row_values = [str(cell) if cell is not None else '' for cell in row]
                            content += " | ".join(row_values) + "\n"
                    return content
                except ImportError:
                    print("      ⚠️  openpyxl not installed, skipping XLSX")
                    return None
                except Exception as e:
                    print(f"      ⚠️  Excel read error: {e}")
                    return None

            else:
                print(f"      ⚠️  Unsupported file type: {file_ext}")
                return None

        except Exception as e:
            print(f"      ❌ Error reading file: {e}")
            return None

    def _extract_leads_with_llm(self, content: str, file_metadata: Dict) -> List[Dict]:
        """
        Use GLM-4 LLM to intelligently extract lead information from content

        Args:
            content: File text content
            file_metadata: File metadata

        Returns:
            List of lead dictionaries with enhanced information
        """
        # Truncate content if too long
        max_content_length = 8000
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
            from openai import OpenAI

            client = OpenAI(
                api_key=self.GLM_API_KEY,
                base_url=self.GLM_API_URL
            )

            response = client.chat.completions.create(
                model="glm-4.7",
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
                    name_parts = full_name.split(None, 1)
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
                    'source_file_id': file_metadata.get('name', ''),  # Use filename as ID
                    'source_file_url': f"local://{file_metadata.get('name', '')}",
                }

                leads.append(lead)

            print(f"    🤖 AI extracted {len(leads)} enhanced leads with GLM-4.7")
            return leads

        except ImportError:
            print("    ⚠️  OpenAI SDK not installed")
            return []
        except json.JSONDecodeError as e:
            print(f"    ⚠️  LLM JSON parsing error: {e}")
            return []
        except Exception as e:
            print(f"    ⚠️  LLM extraction error: {e}")
            return []

    def _extract_leads_with_regex(self, content: str, file_metadata: Dict) -> List[Dict]:
        """
        Extract lead information using regex patterns (fallback method)

        Args:
            content: File text content
            file_metadata: File metadata

        Returns:
            List of lead dictionaries
        """
        leads = []

        # Email pattern
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, content, re.IGNORECASE)

        if not emails:
            return leads

        # Deduplicate emails
        seen = set()
        unique_emails = []
        for email in emails:
            if email.lower() not in seen:
                seen.add(email.lower())
                unique_emails.append(email)

        # Extract phone numbers
        phone_pattern = r'(\+?1[-.\s]?)?(\(?[0-9]{3}\)?[-.\s]?)[0-9]{3}[-.\s]?[0-9]{4}'
        phones = re.findall(phone_pattern, content)

        # Extract websites
        website_pattern = r'https?://[^\s<>"]+|www\.[^\s<>"]+'
        websites = re.findall(website_pattern, content, re.IGNORECASE)

        for email in unique_emails:
            if any(x in email.lower() for x in ['example', 'test', 'localhost', 'noreply']):
                continue

            # Extract company from domain
            domain = email.split('@')[1].split('.')[0]

            leads.append({
                'email': email,
                'first_name': '',
                'last_name': '',
                'phone': phones[0][1] + phones[0][2] if phones else '',
                'company_name': domain.title(),
                'website': websites[0] if websites else '',
                'role': '',
                'linkedin_company_url': '',
                'linkedin_profile_url': '',
                'context': '',
                'confidence': 'low',
                'source_file': file_metadata.get('name', ''),
                'source_file_id': file_metadata.get('name', ''),
                'source_file_url': f"local://{file_metadata.get('name', '')}",
            })

        return leads

    def store_leads(self, leads: List[Dict], file_name: str):
        """
        Store extracted leads in Snowflake

        Args:
            leads: List of lead dictionaries
            file_name: Name of the source file
        """
        try:
            conn = snowflake.connector.connect(**self.snowflake_config)
            cursor = conn.cursor()

            for lead in leads:
                try:
                    email = lead['email']
                    company_name = lead.get('company_name', 'Unknown')

                    # Calculate lead score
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

                        # Debug: Show what we're trying to update
                        if self.stats['leads_updated'] < 3:
                            print(f"         🔍 Updating existing lead {email}:")
                            print(f"            first_name='{lead.get('first_name')}', last_name='{lead.get('last_name')}'")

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
                            'ai_local'
                        ))

                        self.stats['leads_created'] += 1

                    # Log extracted details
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

            cursor.close()
            conn.close()

        except Exception as e:
            raise Exception(f"Database error: {e}")

    def get_files_to_process(self, batch_size: int = 10) -> List[Path]:
        """
        Get list of files to process from gdrive-data directory

        Args:
            batch_size: Maximum number of files to return

        Returns:
            List of file paths
        """
        files = []

        for ext in self.SUPPORTED_EXTENSIONS:
            files.extend(self.data_dir.glob(f"*{ext}"))
            files.extend(self.data_dir.glob(f"**/*{ext}"))

        # Remove duplicates and sort
        files = sorted(list(set(files)))

        return files[:batch_size]

    def move_to_processed(self, file_path: Path):
        """
        Move a processed file to the processed subdirectory

        Args:
            file_path: Path to the file to move
        """
        try:
            # Create processed directory if it doesn't exist
            processed_dir = self.data_dir / 'processed'
            processed_dir.mkdir(exist_ok=True)

            # Create new path with timestamp prefix
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            new_filename = f"{timestamp}_processed_{file_path.name}"
            new_path = processed_dir / new_filename

            # Move the file
            file_path.rename(new_path)
            print(f"      📦 Moved to: processed/{new_filename}")

        except Exception as e:
            print(f"      ⚠️  Could not move file to processed: {e}")

    def process_files(self, batch_size: int = 10, use_llm: bool = True):
        """
        Process files from gdrive-data directory

        Args:
            batch_size: Number of files to process
            use_llm: Whether to use LLM for extraction (default: True)
        """
        print("\n" + "=" * 60)
        print("📁 Local File Lead Processor")
        print("=" * 60)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Data directory: {self.data_dir.absolute()}")
        print(f"Batch size: {batch_size} files")
        print(f"Extraction mode: {'AI (GLM-4)' if use_llm else 'Regex'}")
        print()

        # Get files to process
        files = self.get_files_to_process(batch_size)

        if not files:
            print("✅ No files found to process!")
            print(f"   Add files to: {self.data_dir.absolute()}")
            return

        print(f"📋 Found {len(files)} files to process...\n")

        for i, file_path in enumerate(files, 1):
            print(f"[{i}/{len(files)}] {file_path.name}")

            try:
                # Check if this is a CSV file - process directly for better accuracy
                if file_path.suffix.lower() == '.csv':
                    print(f"      📊 Processing CSV file directly...")
                    leads = self._process_csv_file(file_path)

                    if leads is None:
                        print(f"      ⚠️  CSV processing failed")
                        continue

                    if not leads:
                        print(f"      ℹ️  No leads found in CSV")
                        continue
                else:
                    # Read file content
                    content = self._read_file_content(file_path)

                    if not content:
                        print(f"      ⚠️  Could not read file content")
                        continue

                    print(f"      📄 Content length: {len(content)} characters")

                    # Extract leads
                    file_metadata = {
                        'name': file_path.name,
                        'id': file_path.name,
                        'path': str(file_path)
                    }

                    if use_llm:
                        print(f"      🤖 Using AI extraction...")
                        leads = self._extract_leads_with_llm(content, file_metadata)
                    else:
                        print(f"      🔍 Using regex extraction...")
                        leads = self._extract_leads_with_regex(content, file_metadata)

                if leads:
                    print(f"      ✅ Found {len(leads)} leads")
                    self.store_leads(leads, file_path.name)
                    self.stats['leads_found'] += len(leads)

                    # Move processed file to processed subdirectory
                    self.move_to_processed(file_path)
                else:
                    print(f"      ℹ️  No leads found")
                    # Still move the file even if no leads found
                    self.move_to_processed(file_path)

                self.stats['files_processed'] += 1

                # Small delay between files
                if i < len(files):
                    time.sleep(0.5)

            except Exception as e:
                print(f"      ❌ Error: {e}")
                self.stats['errors'] += 1

        # Summary
        print("\n" + "=" * 60)
        print("📊 Processing Summary")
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
        description='Process local files and extract lead information',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process files from gdrive-data directory
  python local_processor.py --batch-size 10

  # Process with regex only (no AI)
  python local_processor.py --batch-size 10 --no-llm

  # Custom data directory
  python local_processor.py --data-dir /path/to/files --batch-size 5

Supported file types:
  - PDF (.pdf)
  - Text files (.txt, .csv, .rtf)
  - Word documents (.docx, .doc)
  - Excel files (.xlsx, .xls)

Add your files to the gdrive-data directory and run this script.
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
        default=int(os.getenv('BATCH_SIZE', 10)),
        help='Number of files to process (default: 10)'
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

    # Run processor
    try:
        processor = LocalFileProcessor(
            data_dir=args.data_dir,
            snowflake_config=config
        )
        processor.process_files(
            batch_size=args.batch_size,
            use_llm=not args.no_llm
        )
    except KeyboardInterrupt:
        print("\n\n⚠️  Processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
