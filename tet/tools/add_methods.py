with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Insert _on_note_saved before line 1597 (the class end, index 1596)
# The class ends at line 1597 (1-indexed), which is index 1596 (0-indexed)
# Insert before the blank line that precedes def main()

new_method_saved = [
    '    def _on_note_saved(self, card_id: str) -> None:\n',
    '        self.canvas._rebuild()\n',
    '        self.cluster_sidebar.refresh()\n',
    '        self._update_status("Notiz gespeichert")\n',
    '        self._undo.push(self.state)\n',
    '\n'
]

# Insert at index 1596 (before line 1597 which is the blank line)
lines[1596:1596] = new_method_saved
print(f'Inserted _on_note_saved at index 1596')

# Insert _on_note_deleted after _on_note_saved
# _on_note_saved is now at indices 1596-1601 (6 lines)
# Insert _on_note_deleted at index 1602 (after the 6 lines of _on_note_saved)
new_method_deleted = [
    '    def _on_note_deleted(self, card_id: str) -> None:\n',
    '        self.canvas._rebuild()\n',
    '        self.cluster_sidebar.refresh()\n',
    '        self.note_editor.clear()\n',
    '        self._update_status("Notiz gelöscht")\n',
    '        self._undo.push(self.state)\n',
    '\n'
]

lines[1602:1602] = new_method_deleted
print(f'Inserted _on_note_deleted at index 1602')

with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Done inserting both methods')