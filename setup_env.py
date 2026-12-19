"""First-run helper: creates a .env file with a fresh random SECRET_KEY.

Safe to run many times – it never overwrites an existing .env.
"""
import secrets
from pathlib import Path

BASE = Path(__file__).resolve().parent
env = BASE / '.env'
example = BASE / '.env.example'

if env.exists():
    print(".env already exists – leaving it unchanged.")
else:
    text = example.read_text(encoding='utf-8') if example.exists() else 'DEBUG=True\n'
    lines = []
    for line in text.splitlines():
        if line.startswith('SECRET_KEY='):
            line = 'SECRET_KEY=' + secrets.token_urlsafe(50)
        lines.append(line)
    env.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print("Created .env with a new random SECRET_KEY.")
