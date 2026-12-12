with open('gesten/deck.py', 'r', encoding='utf-8') as f:
    content = f.read()

if 'def save_state' in content:
    print('save_state existiert bereits')
else:
    new_methods = '''
    def save_state(self, filepath: str) -> None:
        """Speichert den Deck-Zustand in eine JSON-Datei."""
        import json
        from pathlib import Path
        from typing import Optional

        def card_to_dict(karte: Optional[Card]) -> Optional[dict]:
            if karte is None:
                return None
            return {
                'id': karte.id,
                'title': karte.title,
                'body': karte.body,
                'label': karte.label,
                'x': karte.x,
                'y': karte.y,
                'vx': karte.vx,
                'vy': karte.vy,
                'angle': karte.angle,
                'angular_velocity': karte.angular_velocity,
                'scale': karte.scale,
                'grabbed': karte.grabbed,
                'docked': karte.docked,
                'dismissed': karte.dismissed,
                'z': karte.z,
                'home_x': karte.home_x,
                'home_y': karte.home_y,
            }

        data = {
            'cards': [card_to_dict(k) for k in self.state.cards],
            'editing_card': self.state.editing_card,
            'reader_open': self.state.reader_open,
            'reader_card': self.state.reader_card,
            'reader_scroll': self.state.reader_scroll,
            'last_deleted_card': card_to_dict(self.state.last_deleted_card),
            'undo_available': self.state.undo_available,
            'last_interacted_card_id': self.state.last_interacted_card_id,
            'scene_reset_count': self.state.scene_reset_count,
            'jarvis_comment': self.state.jarvis_comment,
        }
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f'Gespeichert nach {filepath}')

    def load_state(self, filepath: str) -> 'DeckState':
        """Lädt einen Deck-Zustand aus einer JSON-Datei."""
        import json
        from pathlib import Path
        from typing import Optional

        filepath = Path(filepath)
        if not filepath.exists():
            return DeckState()
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        def dict_to_card(d: dict) -> Card:
            return Card(
                id=d['id'],
                title=d['title'],
                body=d.get('body', ''),
                label=d.get('label', ''),
                x=d.get('x', 0.5),
                y=d.get('y', 0.5),
                vx=d.get('vx', 0.0),
                vy=d.get('vy', 0.0),
                angle=d.get('angle', 0.0),
                angular_velocity=d.get('angular_velocity', 0.0),
                scale=d.get('scale', 1.0),
                grabbed=d.get('grabbed', False),
                docked=d.get('docked', False),
                dismissed=d.get('dismissed', False),
                z=d.get('z', 0),
                home_x=d.get('home_x', 0.5),
                home_y=d.get('home_y', 0.5),
            )

        cards = [dict_to_card(c) for c in data.get('cards', [])]

        return DeckState(
            cards=cards,
            editing_card=data.get('editing_card'),
            reader_open=data.get('reader_open', False),
            reader_card=data.get('reader_card'),
            reader_scroll=data.get('reader_scroll', 0.0),
            last_deleted_card=data.get('last_deleted_card') and dict_to_card(data['last_deleted_card']) or None,
            undo_available=data.get('undo_available', False),
            last_interacted_card_id=data.get('last_interacted_card_id'),
            scene_reset_count=data.get('scene_reset_count', 0),
            jarvis_comment=data.get('jarvis_comment', ''),
        )
'''
    content = content.rstrip() + '\n' + new_methods + '\n'
    with open('gesten/deck.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('save_state und load_state hinzugefügt')
