#!/usr/bin/env python
"""
jb-lookup - Look up user credentials from JB-Aliases.ods and generate environment scripts.

Usage:
    python jb-lookup.py <username>              # Look up user data
    python jb-lookup.py <username> -g           # Generate environment script
    python jb-lookup.py -g                      # Use $env:JB_USER, generate script
"""

import zipfile
import xml.etree.ElementTree as ET
import sys
import re
import os

NS = {
    'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
    'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
    'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'
}

ODS_FILE = 'Data/JB-Aliases.ods'
TEMPLATE_FILE = 'Data/Set-Environment-templ.ps1'

# Map header keywords to readable sheet names
SHEET_NAME_MAP = {
    'github': 'Github',
    'linear': 'Linear',
    'hf': 'Huggingface',
    'hugging': 'Huggingface',
    'openrouter': 'OpenRouter',
    'cloudflare': 'Cloudflare',
    'cloudfare': 'Cloudflare',  # Misspelling in ODS file
    'bluesky': 'Bluesky',
    'mastodon': 'Mastodon',
    'nostr': 'Nostr',
    'gitlab': 'Gitlab',
    'pangolin': 'Pangolin',
    'journal': 'Journal',
    'url': 'Users',
    'password': 'Users',
}


def get_cell_text(cell):
    """Extract text from a cell."""
    text_elem = cell.find('.//text:p', NS)
    if text_elem is not None and text_elem.text:
        return text_elem.text.strip()
    return ''


def read_ods(filepath):
    """Read an ODS file and return sheet data."""
    sheets = []

    with zipfile.ZipFile(filepath, 'r') as z:
        content = z.read('content.xml')

    root = ET.fromstring(content)

    body = root.find('office:body', NS)
    spreadsheet = body.find('office:spreadsheet', NS)

    for table in spreadsheet.findall('table:table', NS):
        sheet_name = table.get('table:name')
        rows = []

        for row in table.findall('table:table-row', NS):
            cells = []
            for cell in row.findall('table:table-cell', NS):
                cells.append(get_cell_text(cell))
            rows.append(cells)

        sheets.append({
            'name': sheet_name,
            'rows': rows
        })

    return sheets


def infer_sheet_name(header):
    """Infer sheet name from header row."""
    for cell in header:
        if not cell:
            continue
        cell_lower = cell.lower()
        for keyword, name in SHEET_NAME_MAP.items():
            if keyword in cell_lower:
                return name
    return "(unnamed)"


def find_user_info(ods_file, username):
    """Look up username in all sheets and return matching rows."""
    sheets = read_ods(ods_file)

    results = []
    for sheet in sheets:
        rows = sheet['rows']
        if not rows:
            continue

        header = rows[0]
        data_rows = rows[1:]

        sheet_id = infer_sheet_name(header)

        for i, cell in enumerate(header):
            if 'alias' in cell.lower() or 'user id' in cell.lower() or 'username' in cell.lower():
                for row in data_rows:
                    if i < len(row) and row[i].lower() == username.lower():
                        results.append({
                            'sheet': sheet_id,
                            'header': header,
                            'row': row
                        })
                break

    return results


def format_results(results):
    """Format lookup results for display."""
    if not results:
        return "No information found."

    output = []
    for result in results:
        for i, (header, value) in enumerate(zip(result['header'], result['row'])):
            if header or value:
                output.append(f"  [{result['sheet']}] {header}: {value}")
        output.append("")

    return "\n".join(output)


def extract_user_data(ods_file, username):
    """Extract all data for a username from all sheets."""
    sheets = read_ods(ods_file)

    user_data = {}
    for sheet in sheets:
        rows = sheet['rows']
        if not rows:
            continue

        header = rows[0]
        data_rows = rows[1:]

        user_col = None
        for i, cell in enumerate(header):
            if 'alias' in cell.lower() or 'user id' in cell.lower() or 'username' in cell.lower():
                user_col = i
                break

        if user_col is None:
            continue

        for row in data_rows:
            if user_col < len(row) and row[user_col].lower() == username.lower():
                for i, (header_cell, value) in enumerate(zip(header, row)):
                    if header_cell and value and i != user_col:
                        user_data[header_cell] = value
                break

    return user_data


def generate_env_script(ods_file, template_file, output_file, username):
    """Generate an environment script from template and ODS data."""
    user_data = extract_user_data(ods_file, username)

    with open(template_file, 'r') as f:
        template = f.read()

    result = template
    for var_name, value in user_data.items():
        pattern = rf"(@\('{re.escape(var_name)}',\s*')[^']*('\s*\))"
        result = re.sub(pattern, rf"\1{value}\2", result)

    with open(output_file, 'w') as f:
        f.write(result)

    return user_data


def main():
    # Parse arguments
    args = sys.argv[1:]

    username = None
    generate = '-g' in args

    if not generate:
        # First argument is username
        if args:
            username = args[0]
        else:
            # Check $env:JB_USER
            username = os.environ.get('JB_USER')

    if generate:
        if args:
            username = args[0]
        else:
            # Check $env:JB_USER
            username = os.environ.get('JB_USER')

    if not username:
        print("Usage: python jb-lookup.py <username> [-g]")
        print("Or set $env:JB_USER and run without arguments")
        sys.exit(1)

    if generate:
        print(f"Generating environment script for {username}...")
        output_file = f'Set-Environment-{username}.ps1'
        user_data = generate_env_script(ODS_FILE, TEMPLATE_FILE, output_file, username)
        print(f"Generated {output_file}")

        print(f"\nExtracted data for {username}:")
        for key, value in user_data.items():
            display_value = value[:20] + '...' if len(value) > 20 else value
            print(f"  {key}: {display_value}")
    else:
        print(f"Looking up: {username}")
        print()

        results = find_user_info(ODS_FILE, username)
        print(format_results(results))


if __name__ == '__main__':
    main()