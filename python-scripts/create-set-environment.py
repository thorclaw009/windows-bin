#!/usr/bin/env python
"""
Look up user credentials from JB-Aliases.ods and generate environment scripts.

Usage:
    python create-set-environment.py <ODS_FILE> [username]       # Look up user data
    python create-set-environment.py <ODS_FILE> [username] -g    # Generate environment script
    python create-set-environment.py <ODS_FILE> [username] -g --template custom.ps1
    python create-set-environment.py <ODS_FILE> -g               # Use JB_USER, generate script
"""

import argparse
import zipfile
import xml.etree.ElementTree as ET
import re
import os
import sys

NS = {
    'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
    'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
    'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'
}

TEMPLATE_FILE = './Set-Environment-templ.ps1'

TEMPLATE_WINDOWS="""
$user = [System.IO.Path]::GetFileNameWithoutExtension($PSCommandPath) -replace '^.*-', ''
$env:JB_USER = $user

$Variables = @(
    ,@('GITHUB_TOKEN',              'dummy')
    ,@('OPENROUTER_API_KEY',        'dummy')
    ,@('MASTODON_INSTANCE_URL',     'dummy')
    ,@('MASTODON_ACCESS_TOKEN',     'dummy')
    ,@('MASTODON_HANDLE',           'dummy')
    ,@('BLUESKY_IDENTIFIER',        'dummy')
    ,@('BLUESKY_PASSWORD',          'dummy')
    ,@('LINEAR_API_KEY',            'dummy')
    ,@('NOSTR_PUBLIC_KEY',          'dummy')
    ,@('NOSTR_NSEC_KEY',            'dummy')
    ,@('NOSTR_RELAYS',              'dummy')
    ,@('HF_TOKEN',                  'dummy')
    ,@('LLAMA_CACHE',               'dummy')
    ,@('HF_HOME',                   'dummy')
    ,@('LLAMA_CPP_SERVER_IP',       'dummy')
    ,@('LLAMA_CPP_SERVER_PORT',     'dummy')
    ,@('LLAMA_CPP_SERVER_API_KEY',  'dummy')
    ,@('LLAMA_CPP_SERVER_CTX_SIZE', 'dummy')
    ,@('LLAMA_CPP_SERVER_MODEL',    'dummy')
)

$Delete = $args -contains '--delete'
$Global = $args -contains '--global'

if ($Delete) {
    foreach ($variable in $Variables) {
        $name = [string]$variable[0]
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
        [Environment]::SetEnvironmentVariable($name, $null, 'User')
    }
} else {
    foreach ($variable in $Variables) {
        $name  = [string]$variable[0]
        $value = [string]$variable[1]
        Set-Item -Path "Env:$($name)" -Value $value
        if ($Global) {
            [Environment]::SetEnvironmentVariable($name, $value, 'User')
        }
    }
}
"""

DEFAULT_DATA = {
    'GITHUB_TOKEN': 'dummy',
    'OPENROUTER_API_KEY': 'dummy',
    'MASTODON_INSTANCE_URL': 'http://mastodon.social',
    'MASTODON_ACCESS_TOKEN': 'dummy',
    'MASTODON_HANDLE': '{JB_USER}',
    'BLUESKY_IDENTIFIER': '{JB_USER}.bsky.social',
    'BLUESKY_PASSWORD': 'dummy',
    'LINEAR_API_KEY': 'dummy',
    'NOSTR_PUBLIC_KEY': 'dummy',
    'NOSTR_NSEC_KEY': 'dummy',
    'NOSTR_RELAYS': 'wss://relay.damus.io,wss://relay.primal.net,wss://nos.lol',
    'HF_TOKEN': 'dummy',
    'HF_HOME': 'dummy',
    'LLAMA_CACHE': '{HF_HOME}/hub',
    'LLAMA_CPP_SERVER_IP': '127.0.0.1',
    'LLAMA_CPP_SERVER_PORT': '3180',
    'LLAMA_CPP_SERVER_API_KEY': 'sk-jb-11223355',
    'LLAMA_CPP_SERVER_CTX_SIZE': "<NONE>",
    'LLAMA_CPP_SERVER_MODEL': 'DavidAU/Qwen3.8-27B-Cold-Fusion-GAIN-V1.1-NM-DAU-NEO-MAX-MTP-GGUF:Q6_K'
}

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


def extract_user_data(ods_file, username, user_data):
    """Extract all data for a username from all sheets."""
    sheets = read_ods(ods_file)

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


def update_env_variables(user_data):
    """Update environment variables based on user data."""

    replaced = True
    while replaced:
        replaced = False
        for key, value in user_data.items():
            s = value.format(**user_data)
            if value != s:
                user_data[key] = s
                replaced = True
    return user_data

def generate_env_script(ods_file, template, output_file, username):
    """Generate an environment script from template and ODS data."""

    data = DEFAULT_DATA.copy()
    data['JB_USER'] = username

    for d in ["C:/LLMs", "D:/LLMs", "E:/LLMs", "F:/LLMs"]:
        if os.path.exists(d):
            data['HF_HOME'] = str(d)
            data['LLAMA_CACHE'] = str(d) + '/hub'
            break

    data = update_env_variables(data)

    data = extract_user_data(ods_file, username, data)

    result = template

    for var_name, value in data.items():
        pattern = rf"(@\('{re.escape(var_name)}',\s*')[^']*('\s*\))"
        print(f"Replacing {var_name} with {value} in template... pattern: {pattern}")
        result = re.sub(
            pattern,
            lambda match: f"{match.group(1)}{value}{match.group(2)}",
            result
        )

    print(f"Writing environment script to {output_file}...")
    with open(output_file, 'w') as f:
        f.write(result)

    return data


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser(
        description="Look up user credentials possibly generate an environment script."
    )
    parser.add_argument(
        'ods_file',
        metavar='ODS_FILE',
        help="ODS file to read."
    )
    parser.add_argument(
        'username',
        nargs='?',
        help="Username to look up (defaults to the JB_USER environment variable)."
    )
    parser.add_argument(
        '-g', '--generate',
        action='store_true',
        help="Generate an environment script."
    )
    parser.add_argument(
        '--template',
        metavar='TEMPLATE_FILENAME',
        help="Read the environment script template from TEMPLATE_FILENAME."
    )

    args = parser.parse_args(argv)
    username = args.username or os.environ.get('JB_USER')
    if not username:
        parser.error("username is required unless JB_USER is set")

    if args.generate:
        print(f"Generating environment script for {username}...")
        output_file = f'Set-Environment-{username}.ps1'
        template = TEMPLATE_WINDOWS
        if args.template:
            with open(args.template, encoding='utf-8') as template_file:
                template = template_file.read()
        user_data = generate_env_script(args.ods_file, template, output_file, username)
        print(f"Generated {output_file}")

        print(f"\nExtracted data for {username}:")
        for key, value in user_data.items():
            sval = str(value)
            display_value = sval[:20] + '...' if len(sval) > 20 else sval
            print(f"  {key}: {display_value}")
    else:
        print(f"Looking up: {username}")
        print()

        results = find_user_info(args.ods_file, username)
        print(format_results(results))


if __name__ == '__main__':
    main()