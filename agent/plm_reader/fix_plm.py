import os
import re

def fix_plm():
    # 4) plm_graph.py
    path4 = r'D:\AI\tools\agent\plm_reader\plm_graph.py'
    if os.path.exists(path4):
        with open(path4, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        new_lines = []
        found_hashlib = False
        found_try = False
        
        for i, line in enumerate(lines):
            if 'import hashlib' in line:
                found_hashlib = True
            
            # Insert _c before the 'try:' that follows 'import hashlib'
            if found_hashlib and not found_try and '    try:' in line and i > 220:
                new_lines.append('    _c = _load_media_cache() if media_dir else {}\n')
                new_lines.append(line)
                found_try = True
                continue
            
            # If we are in the block and find the old _c call, skip it
            if found_try and '_c = _load_media_cache()' in line:
                continue
                
            # If we find the old img, img2 line, replace it
            if found_try and 'img, img2 = (_hit + [\"\"])[:1][0]' in line:
                new_lines.append('                    img, img2 = (_hit + [""])[0], (_hit[1] if len(_hit) > 1 else "")\n')
                continue

            new_lines.append(line)

        with open(path4, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
        print(f"Fixed {path4}")
    else:
        print(f"Not found: {path4}")

    # 5) plm_build_links.py
    path5 = r'D:\AI\tools\agent\plm_reader\plm_build_links.py'
    if os.path.exists(path5):
        with open(path5, 'r', encoding='utf-8') as f:
            content = f.read()
        
        old_pattern = '"model_ref": "чертёж",'
        new_pattern = '"model_ref": "чертёж",\n    "mfg": "обратный мануфактуринг",'
        if old_pattern in content:
            new_content = content.replace(old_pattern, new_pattern)
            with open(path5, 'w', encoding='utf-8') as f:
                f.write(new_content)
            print(f"Fixed {path5}")
        else:
            print(f"Pattern not found in {path5}")
    else:
        print(f"Not found: {path5}")

    # 6) plm_queries.py
    path6 = r'D:\AI\tools\agent\plm_reader\plm_queries.py'
    if os.path.exists(path6):
        with open(path6, 'r', encoding='utf-8') as f:
            content = f.read()
        
        def fix_queries(c):
            lines = c.splitlines()
            for i in range(len(lines)-1):
                if 'frontier = [stem(model)]' in lines[i] and 'for _ in range(depth):' in lines[i+1]:
                    is_down = False
                    for j in range(i, 0, -1):
                        if 'def plm_down_data' in lines[j]:
                            is_down = True
                            break
                        if 'def ' in lines[j]:
                            break
                    
                    if is_down:
                        for k in range(i+1, len(lines)):
                            if 'frontier = nxt' in lines[k]:
                                new_block = []
                                new_block.append(lines[i])
                                new_block.append('        seen = set(frontier)')
                                new_block.append(lines[i+1])
                                
                                for m in range(i+2, k+1):
                                    if 'nxt.append(ch)' in lines[m]:
                                        indent = re.match(r'(\s*)', lines[m]).group(1)
                                        new_block.append(f'{indent}if ch not in seen:')
                                        new_block.append(f'{indent}    seen.add(ch)')
                                        new_block.append(f'{indent}    nxt.append(ch)')
                                    else:
                                        new_block.append(lines[m])
                                
                                lines[i:k+1] = new_block
                                return '\n'.join(lines)
            return c

        content = fix_queries(content)
        with open(path6, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Fixed {path6}")
    else:
        print(f"Not found: {path6}")

if __name__ == "__main__":
    fix_plm()
