with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

# Find 'def main()' after _on_note_deleted
for i, line in enumerate(lines):
    if 'def main()' in line and 1600 < i < 1620:
        print(f'def main at index {i} (line {i+1})')
        # Insert _on_note_duplicate before it
        new_method = (
            '    def _on_note_duplicate(self, card_id: str) -> None:\n'
            '        from ui.graph_window import new_id\n'
            '        card = self.state.cards.get(card_id)\n'
            '        if not card:\n'
            '            return\n'
            '        new_id_val = new_id()\n'
            '        new_card = Card(\n'
            '            id=new_id_val,\n'
            '            title=f\"{card.title} (Kopie)\",\n'
            '            body=card.body,\n'
            '            cluster_id=card.cluster_id,\n'
            '            x=card.x + 30,\n'
            '            y=card.y\n'
            '        )\n'
            '        self.state.cards[new_id_val] = new_card\n'
            '        self.canvas._rebuild()\n'
            '        self._update_status("Notiz dupliziert")\n'
        )
        lines.insert(i, new_method)
        print(f'Inserted _on_note_duplicate at index {i}')
        break

with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'w', encoding='utf-8', errors='replace') as f:
    f.writelines(lines)
print('Done')