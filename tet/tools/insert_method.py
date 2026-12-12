with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Insert _on_cluster_toggled after _on_cluster_selected
# Find the line with 'def _on_cluster_toggled' - it should be around line 1636 originally
# But now it may have shifted. Let me search for it.
new_method = [
    '    def _on_cluster_toggled(self, cluster_id: str, visible: bool) -> None:\n',
    '        self.canvas._rebuild()\n',
    '        self._update_status(f"Cluster {"eingeblendet" if visible else "ausgeblendet"}")\n',
    '\n'
]

# Find the line index of _on_cluster_toggled
# Search for it in the lines
toggle_idx = None
for i, line in enumerate(lines):
    if 'def _on_cluster_toggled' in line:
        toggle_idx = i
        break

if toggle_idx is not None:
    # Remove the old method (find its extent)
    # First, find where it ends (look for next method at same or less indent)
    end_idx = toggle_idx + 1
    while end_idx < len(lines) and (lines[end_idx].startswith('    ') or lines[end_idx].startswith('        ')):
        end_idx += 1
    
    # Remove the old method lines
    del lines[toggle_idx:end_idx]
    print(f'Removed old _on_cluster_toggled at line {toggle_idx+1}-{end_idx}')
else:
    print('Could not find _on_cluster_toggled to remove')

# Insert _on_cluster_toggled after _on_cluster_selected
# _on_cluster_selected should now be at around line 1535 (inserted at 1533 + 6 lines = 1539)
# Let me find it
selected_idx = None
for i, line in enumerate(lines):
    if 'def _on_cluster_selected' in line:
        selected_idx = i
        break

if selected_idx is not None:
    # Insert after the _on_cluster_selected method (after the empty line that follows it)
    # The method ends at selected_idx + 5 (the 6 lines including def, 4 body lines, and empty line)
    insert_idx = selected_idx + 6  # after the method and its empty line
    lines[insert_idx:insert_idx] = new_method
    print(f'Inserted _on_cluster_toggled at line {insert_idx+1}')
else:
    print('Could not find _on_cluster_selected to insert after')

with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Done')