with open('_build_gui_part1.py', 'r', encoding='utf-8') as f:
    raw = f.read()

start_marker = "content = '''"
start = raw.index(start_marker) + len(start_marker)
# Skip the backslash-newline continuation
if raw[start:start+2] == '\\\\\n':
    start += 2
elif raw[start:start+1] == '\\\\':
    start += 1

end_marker = "\nwith open('_gui_part"
end = raw.index(end_marker, start)

part1 = raw[start:end]

with open('_gui_note_editor.py', 'r', encoding='utf-8') as f:
    part2 = f.read()
with open('_gui_dialogs.py', 'r', encoding='utf-8') as f:
    part3 = f.read()
with open('_gui_main.py', 'r', encoding='utf-8') as f:
    part4 = f.read()

combined = part1 + '\n\n' + part2 + '\n\n' + part3 + '\n\n' + part4

import os
os.makedirs('ui', exist_ok=True)
with open('ui/graph_window.py', 'w', encoding='utf-8') as f:
    f.write(combined)

print('graph_window.py written,', len(combined), 'chars')