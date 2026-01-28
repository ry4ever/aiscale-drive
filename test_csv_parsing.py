#!/usr/bin/env python3
"""
Test CSV Name Extraction
=========================
Quick test to verify CSV name parsing is working correctly.
"""

import csv
import io

# Test CSV data (matching the actual file structure)
test_csv = """Email,First name,Last name,Prospect owner,Account name,Phone,Job title
nathaniel.cartmell@pillsburylaw.com,Nathaniel Cartmell,III,Paul Grande,pillsburylaw.com,415.983.1570,Senior Counsel
aaron.coombs@pillsburylaw.com,Aaron,Coombs,Paul Grande,pillsburylaw.com,202.663.8071,Counsel
john.smith@example.com,John Smith,Jr,Test Owner,example.com,555-1234,Manager
jane.doe@example.com,Jane Marie,Johnson,Test Owner,example.com,555-5678,Director"""

def parse_csv_name_extraction(content):
    """Test the name extraction logic"""
    reader = csv.reader(io.StringIO(content))
    rows = list(reader)

    headers = rows[0]
    print(f"Headers: {headers}")

    # Create column mapping (same as local_processor.py)
    col_map = {}
    for i, header in enumerate(headers):
        header_lower = header.lower()
        if 'email' in header_lower and 'email' not in col_map:
            col_map['email'] = i
        elif 'first' in header_lower and 'name' in header_lower and 'first' not in col_map:
            col_map['first_name'] = i
        elif 'last' in header_lower and 'name' in header_lower and 'last' not in col_map:
            col_map['last_name'] = i
        elif 'full' in header_lower and 'name' in header_lower and 'full' not in col_map:
            col_map['full_name'] = i
        elif 'phone' in header_lower and 'phone' not in col_map:
            col_map['phone'] = i
        elif 'job' in header_lower or 'title' in header_lower:
            col_map['role'] = i

    print(f"Column mapping: {col_map}\n")

    # Process rows
    results = []
    for row in rows[1:]:
        email = row[col_map['email']].strip()
        first_name = row[col_map['first_name']].strip() if 'first_name' in col_map else ''
        last_name = row[col_map['last_name']].strip() if 'last_name' in col_map else ''

        print(f"Before splitting:")
        print(f"  Email: {email}")
        print(f"  First name column: '{first_name}'")
        print(f"  Last name column: '{last_name}'")

        # Apply the splitting logic (same as local_processor.py)
        suffixes = ['jr', 'sr', 'ii', 'iii', 'iv', 'v', 'vi', 'md', 'phd', 'esq', 'dds']
        is_suffix = last_name.lower().replace('.', '').replace(',', '') in suffixes if last_name else False

        if first_name and ' ' in first_name and (not last_name or is_suffix):
            name_parts = first_name.split(None, 1)
            first_name = name_parts[0]
            middle_name = name_parts[1] if len(name_parts) > 1 else ''
            last_name = middle_name + (' ' + last_name if last_name else '')

        print(f"After splitting:")
        print(f"  First name: '{first_name}'")
        print(f"  Last name: '{last_name}'")
        print()

        results.append({
            'email': email,
            'first_name': first_name,
            'last_name': last_name
        })

    return results

if __name__ == '__main__':
    print("=" * 60)
    print("CSV Name Extraction Test")
    print("=" * 60)
    print()

    results = parse_csv_name_extraction(test_csv)

    print("=" * 60)
    print("Final Results:")
    print("=" * 60)
    for i, result in enumerate(results, 1):
        print(f"{i}. {result['email']}")
        print(f"   First: {result['first_name']} | Last: {result['last_name']}")
