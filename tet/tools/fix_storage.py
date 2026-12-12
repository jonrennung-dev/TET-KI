path = 'ui/graph_window.py'
content = open(path, encoding='utf-8').read()
content = content.replace('        save_state(self.deck.state, Path("daten/deck_state.json"))',
                          '        self.deck.save_state("daten/deck_state.json")')
open(path, 'w', encoding='utf-8').write(content)
print('OK')