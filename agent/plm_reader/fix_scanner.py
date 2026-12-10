
path = r'D:\AI\tools\agent\plm_reader\plm_scanner.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old_line = '    con.execute("UPDATE items SET n_files = 1 WHERE item_key=?", (pp["item_key"],))'
new_line = '    con.execute("UPDATE items SET n_files = (SELECT COUNT(*) FROM snapshots WHERE item_key=?) WHERE item_key=?", (pp["item_key"], pp["item_key"]))'

if old_line in content:
    new_content = content.replace(old_line, new_line)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print('SUCCESS')
else:
    print('FAILED: Old line not found')
    print(f'Looking for: {old_line}')
    # Let's see what's actually there for debugging
    lines = content.splitlines()
    for i, line in enumerate(lines):
        if 'UPDATE items SET n_files =' in line:
            print(f'Line {i+1}: {line}')
