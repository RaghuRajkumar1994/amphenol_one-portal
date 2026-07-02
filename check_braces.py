import pathlib
import re
path = pathlib.Path(r'd:/v3/v12/scrap.html')
text = path.read_text(encoding='utf-8')
m = re.search(r'<script[^>]*>(.*?)</script>', text, re.S)
script = m.group(1) if m else ''
count = 0
in_single = in_double = in_back = False
in_line = in_block = False
prev = ''
for ch in script:
    if in_line:
        if ch == '\n':
            in_line = False
        prev = ch
        continue
    if in_block:
        if prev == '*' and ch == '/':
            in_block = False
        prev = ch
        continue
    if in_single:
        if ch == '\\' and prev != '\\':
            prev = ch
            continue
        if ch == "'" and prev != '\\':
            in_single = False
        prev = ch
        continue
    if in_double:
        if ch == '\\' and prev != '\\':
            prev = ch
            continue
        if ch == '"' and prev != '\\':
            in_double = False
        prev = ch
        continue
    if in_back:
        if ch == '\\' and prev != '\\':
            prev = ch
            continue
        if ch == '`' and prev != '\\':
            in_back = False
        prev = ch
        continue
    if prev == '/' and ch == '/':
        in_line = True
        prev = ''
        continue
    if prev == '/' and ch == '*':
        in_block = True
        prev = ''
        continue
    if ch == "'":
        in_single = True
    elif ch == '"':
        in_double = True
    elif ch == '`':
        in_back = True
    elif ch == '{':
        count += 1
    elif ch == '}':
        count -= 1
    prev = ch
print('brace count', count)
