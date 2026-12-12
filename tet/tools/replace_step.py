from pathlib import Path

p = Path('gesten/deck.py')
text = p.read_text(encoding='utf-8')

start_marker = '    def step(self, dt: float) -> None:'
end_marker = '    def _step_particles(self, dt: float) -> None:'

start = text.find(start_marker)
if start == -1:
    raise RuntimeError('step function not found')
end = text.find(end_marker, start)
if end == -1:
    raise RuntimeError('_step_particles function not found')

# Move to the beginning of the step function line
start_line = text.rfind('\n', 0, start) + 1

# Include the newline after end_marker line
end = text.find('\n', end)

new_step = '''    def step(self, dt: float) -> None:
        """Ein Physikschritt. ``dt`` in Sekunden.

        Karten werden jetzt passiv behandelt: Sie bleiben an ihrer
        Position, bis sie per Maus/Geste verschoben werden.
        """
        dt = min(max(dt, 0.0), 0.1)

        # Karten: keine Physik mehr, Positionen bleiben unverändert.
        # Nur Orbs und Partikel werden verarbeitet.

        for orb in self.state.orbs:
            if orb.opened:
                continue
            orb.x = min(max(orb.x, orb.radius), 1.0 - orb.radius)
            orb.y = min(max(orb.y, orb.radius), 1.0 - orb.radius)

        self._step_particles(dt)

'''

new_text = text[:start_line] + new_step + text[end:]

p.write_text(new_text, encoding='utf-8')
print('Step function replaced.')