with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find _on_note_deleted
for i, line in enumerate(lines):
    if 'def _on_note_deleted' in line:
        # Insert _on_note_saved before _on_note_deleted
        new_method_saved = [
            '    def _on_note_saved(self, card_id: str) -> None:\n',
            '        self.canvas._rebuild()\n',
            '        self.cluster_sidebar.refresh()\n',
            '        self._update_status("Notiz gespeichert")\n',
            '        self._undo.push(self.state)\n',
            '\n'
        ]
        lines[i:i] = new_method_saved
        print(f'Inserted _on_note_saved at line {i+1}')
        break

# Now find and remove the old _on_note_deleted (it shifted by 6 lines)
# Search again for _on_note_deleted
for i, line in enumerate(lines):
    if 'def _on_note_deleted' in line:
        # Remove the old method (6 lines: def + 4 body + empty)
        del lines[i:i+6]
        print(f'Removed old _on_note_deleted at line {i+1}-{i+6}')
        break

with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Done inserting _on_note_saved')