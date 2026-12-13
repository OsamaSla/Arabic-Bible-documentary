with open(r'D:\PROJECTS\Arabic-Bible-documentary\scripts\convert.py', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

with open(r'D:\PROJECTS\Arabic-Bible-documentary\scan_output.txt', 'w', encoding='utf-8') as out:
    for i in range(953, 1050):
        if i < len(lines):
            out.write(f'{i+1}: {lines[i].rstrip()}\n')