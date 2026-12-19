"""Forgiving .env reader (no extra package needed).

Handles the mistakes people make when editing .env in Notepad:
  * the same key twice (e.g. an empty RAZORPAY_KEY_ID= from the template and the real one below) –
    a non-empty value always wins over an empty one, and a later value wins over an earlier one;
  * the invisible "BOM" Notepad may add, and files saved as "Unicode" (UTF-16);
  * spaces around '=', ':' instead of '=', quotes around values, 'export ' in front, trailing # comments;
  * Notepad saving the file as ".env.txt" (read as a fallback).
Real environment variables (set by the hosting provider) always win over the file.
"""
import os
import re

KEY_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def read_text(path):
    data = path.read_bytes()
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', errors='replace')
    if len(data) > 4 and data[1:2] == b'\x00' and data[3:4] == b'\x00':  # UTF-16 without BOM
        return data.decode('utf-16-le', errors='replace')
    return data.decode('utf-8-sig', errors='replace')


def parse_env(text):
    values = {}
    for raw in text.lstrip('﻿').splitlines():
        line = raw.strip().lstrip('﻿')
        if not line or line.startswith('#'):
            continue
        if line.lower().startswith('export '):
            line = line[7:].strip()
        if '=' in line:
            key, value = line.split('=', 1)
        elif ':' in line:
            key, value = line.split(':', 1)
        else:
            continue
        key = key.strip().upper()
        value = value.strip()
        if value[:1] in ('"', "'") and value.count(value[0]) >= 2:
            value = value[1:value.index(value[0], 1)]
        elif ' #' in value:
            value = value.split(' #', 1)[0].strip()
        if not KEY_RE.match(key):
            continue
        if value or key not in values:
            values[key] = value
    return values


def candidate_files(base_dir):
    return [base_dir / '.env', base_dir / '.env.txt']


def load_env_file(base_dir):
    """Load .env (and .env.txt as a fallback) into os.environ without overriding real env vars."""
    merged = {}
    for path in reversed(candidate_files(base_dir)):  # .env wins over .env.txt
        if path.exists():
            for key, value in parse_env(read_text(path)).items():
                if value or key not in merged:
                    merged[key] = value
    for key, value in merged.items():
        if not os.environ.get(key):
            os.environ[key] = value
    return merged


def diagnose(base_dir, names=('RAZORPAY_KEY_ID', 'RAZORPAY_KEY_SECRET')):
    """Explain, in plain words, where the store looked for the keys and what it found."""
    notes = []
    env = base_dir / '.env'
    notes.append(f"Store folder: {base_dir}")
    if not env.exists():
        notes.append("No file named exactly '.env' in that folder.")
    for path in [env, base_dir / '.env.txt', base_dir / '.env.example', base_dir / 'env', base_dir / 'env.txt']:
        if not path.exists():
            continue
        text = read_text(path)
        values = parse_env(text)
        found = {n: values.get(n, None) for n in names}
        status = ', '.join(f"{n}={'(set, ' + str(len(v)) + ' characters)' if v else '(empty)' if v == '' else '(not in file)'}"
                           for n, v in found.items())
        role = {'.env': 'used', '.env.txt': 'used as fallback'}.get(path.name, 'NOT used by the store')
        notes.append(f"{path.name} [{role}]: {status}")
        if role == 'NOT used by the store' and any(found.values()):
            notes.append(f"  -> Your keys are in '{path.name}'. Copy those two lines into the file named '.env'.")
        for raw in text.splitlines():
            stripped = raw.strip()
            if re.match(r'#\s*(export\s+)?RAZORPAY_KEY_(ID|SECRET)\s*[=:]\s*\S', stripped, re.I):
                notes.append(f"  -> In {path.name} a key line starts with '#', which switches it off. Remove the '#'.")
            elif not stripped.startswith('#') and 'rzp_' in stripped and not any(re.sub(r'^EXPORT\s+', '', stripped.upper()).startswith(n) for n in names):
                notes.append(f"  -> In {path.name} a line contains a key but its name is not RAZORPAY_KEY_ID: '{stripped.split('=')[0].strip()[:30]}'")
    return list(dict.fromkeys(notes))
