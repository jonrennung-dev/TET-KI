
import math
from dataclasses import dataclass, field
from typing import Optional

# --------------------------------------------------------------- Physik
GRAVITY = 0.0            # keine Schwerkraft
FRICTION = 0.0           # keine Reibung
SPRING = 0.0             # keine Federkraft
DAMPING = 0.0            # keine Dämpfung
RESTITUTION = 0.0        # kein Stoß
FLOOR_REST_VY = 0.0      # keine Ruhegeschwindigkeit
DOCK_X = 0.90            # rechter Rand: Dock-Zone (normiert)
SHELF_Y = 0.86           # Shelf: untere Kante (normiert)
SHELF_FLOOR = SHELF_Y - 0.02   # Auflagefläche, auf der Karten ruhen
FLICK_MIN = 0.0          # Mindestgeschwindigkeit für einen Wurf
CARD_RADIUS = 0.09       # Treffer-Radius einer Karte (normiert)


@dataclass
class Card:
    """Eine Karte im Deck. Positionen sind normiert (0..1)."""

    id: str
    title: str
    body: str = ""
    label: str = ""  # Beschriftung/Label fuer die Karte
    x: float = 0.5
    y: float = 0.5
    vx: float = 0.0
    vy: float = 0.0
    angle: float = 0.0
    angular_velocity: float = 0.0
    scale: float = 1.0
    grabbed: bool = False
    docked: bool = False
    dismissed: bool = False
    z: int = 0
    home_x: float = 0.5
    home_y: float = 0.5

    @property
    def alive(self) -> bool:
        return not self.dismissed

    def clamp(self) -> None:
        """Haelt die Karte im sichtbaren Bereich."""
        self.x = min(max(self.x, 0.02), 0.98)
        self.y = min(max(self.y, 0.02), 0.98)


@dataclass
class Orb:
    """Ein Orb (Kugel) im Deck. Orbs halten Karten und dienen als Anker."""

    id: str
    x: float = 0.5
    y: float = 0.5
    radius: float = 0.08
    opened: bool = False
    cards: list[str] = field(default_factory=list)


@dataclass
class Particle:
    """Ein kurzes Partikel (Funken) fuer das Deck-Rendering."""

    x: float
    y: float
    vx: float
    vy: float
    life: float
    color: str = "#7dd3fc"


@dataclass
class Stroke:
    """Eine gezeichnete Linie (Ink-Geste)."""

    points: list[tuple[float, float]] = field(default_factory=list)
    color: str = "#38bdf8"


@dataclass
class DeckEvent:
    """Ein Eingabe-Event fuer das Deck (Maus, Tastatur oder Geste).

    Schliesst sich an ``gesten.engine.Event`` an: der Name liegt in
    ``kind``, damit beide Quellen ueber ``Deck.apply_event`` laufen.
    """

    kind: str
    x: float = 0.0
    y: float = 0.0
    value: float = 0.0

    @property
    def name(self) -> str:
        return self.kind


@dataclass
class DeckState:
    """Vollstaendiger Zustand des Decks."""

    cards: list[Card] = field(default_factory=list)
    editing_card: Optional[str] = None  # ID der Karte, die im Inline-Editor editiert wird
    orbs: list[Orb] = field(default_factory=list)
    particles: list[Particle] = field(default_factory=list)
    strokes: list[Stroke] = field(default_factory=list)
    reader_open: bool = False
    reader_card: str | None = None
    reader_scroll: float = 0.0
    last_interacted_card_id: Optional[str] = None
    scene_reset_count: int = 0
    jarvis_comment: str = ""


class Deck:
    """Deck-Szenenlogik: Karten, Orbs, Shelf, Reader, Physik.

    Die Klasse ist rein: sie kennt weder Qt noch Kamera. Gesten-Primitive
    (aus gesten.engine.Event) werden ueber ``apply_event`` verarbeitet.
    """

    def __init__(self, width: int = 1280, height: int = 800) -> None:
        self.width = max(1, width)
        self.height = max(1, height)
        self.state = DeckState()
        self._card_seq = 0
        self._grabbed_card: str | None = None
        self._grab_offset: tuple[float, float] = (0.0, 0.0)
        self._ink_points: list[tuple[float, float]] = []

    # ------------------------------------------------------------ Aufbau
    def add_card(self, title: str, body: str = "", x: float = 0.5,
                 y: float = 0.5) -> Card:
        """Legt eine Karte an und liefert sie zurueck."""
        self._card_seq += 1
        card = Card(id=f"card_{self._card_seq}", title=title, body=body,
                    x=x, y=y, z=self._card_seq, home_x=x, home_y=y)
        self.state.cards.append(card)
        return card

    def add_orb(self, x: float = 0.5, y: float = 0.5) -> Orb:
        """Legt einen Orb an und liefert ihn zurueck."""
        orb = Orb(id=f"orb_{len(self.state.orbs) + 1}", x=x, y=y)
        self.state.orbs.append(orb)
        return orb

    def card_by_id(self, card_id: str | None) -> Optional[Card]:
        if not card_id:
            return None
        return next((c for c in self.state.cards if c.id == card_id), None)

    def top_card(self) -> Optional[Card]:
        """Die oberste Karte (Z-Order) gewinnt."""
        lebend = [c for c in self.state.cards if c.alive]
        if not lebend:
            return None
        return max(lebend, key=lambda c: c.z)

    def _set_last_interacted(self, card: Optional[Card]) -> None:
        """Setzt die Karte, die zuletzt interagiert wurde."""
        self.state.last_interacted_card_id = card.id if card else None

    def get_last_interacted_card(self) -> Optional[Card]:
        """Liefert die Karte, die zuletzt interagiert wurde."""
        if self.state.last_interacted_card_id is None:
            return None
        return next((c for c in self.state.cards if c.id == self.state.last_interacted_card_id), None)

    def delete_last_interacted_card(self) -> None:
        """Entfernt die Karte, die zuletzt interagiert wurde."""
        karte = self.get_last_interacted_card()
        if karte is not None:
            self.state.cards = [c for c in self.state.cards if c.id != karte.id]
            # Wenn die gelöschte Karte die letzteinteracted war, setzen wir auf None
            if self.state.last_interacted_card_id == karte.id:
                self.state.last_interacted_card_id = None

    def card_at(self, x: float, y: float,
                radius: float = CARD_RADIUS) -> Optional[Card]:
        """Oberste Karte unter einer normierten Position."""
        treffer = [c for c in self.state.cards
                   if c.alive and math.hypot(c.x - x, c.y - y) <= radius]
        if not treffer:
            return None
        return max(treffer, key=lambda c: c.z)

    def orb_at(self, x: float, y: float) -> Optional[Orb]:
        """Erster Orb unter einer normierten Position."""
        for orb in self.state.orbs:
            if math.hypot(orb.x - x, orb.y - y) <= orb.radius:
                return orb
        return None

    # ------------------------------------------------------------ Physik
    def step(self, dt: float) -> None:
        """Ein Physikschritt. ``dt`` in Sekunden."""
        dt = min(max(dt, 0.0), 0.1)
        for card in self.state.cards:
            if not card.alive or card.grabbed:
                continue
            card.vy += GRAVITY * dt
            card.vx -= card.vx * FRICTION * dt
            card.vy -= card.vy * FRICTION * dt
            card.x += card.vx * dt
            card.y += card.vy * dt
            card.angle += card.angular_velocity * dt
            card.angular_velocity -= card.angular_velocity * FRICTION * dt
            # Das Shelf ist eine Auflageflaeche: die Karte landet darauf und
            # ruht dort, statt durch die Szene hindurchzufallen.
            if card.y > SHELF_FLOOR + 0.06:
                # Die Karte liegt bereits unterhalb des Shelfs: sie ist
                # aus dem Bild gefallen und wird entfernt.
                card.dismissed = True
                continue
            if card.y >= SHELF_FLOOR:
                card.y = SHELF_FLOOR
                if card.vy > FLOOR_REST_VY:
                    card.vy = -card.vy * RESTITUTION
                else:
                    card.vy = 0.0
                card.vx -= card.vx * FRICTION * dt
                card.angle += (0.0 - card.angle) * SPRING * dt * 0.5
            card.clamp()
        for orb in self.state.orbs:
            if orb.opened:
                continue
            orb.x = min(max(orb.x, orb.radius), 1.0 - orb.radius)
            orb.y = min(max(orb.y, orb.radius), 1.0 - orb.radius)
        self._step_particles(dt)

    def _step_particles(self, dt: float) -> None:
        lebend: list[Particle] = []
        for p in self.state.particles:
            p.life -= dt
            if p.life <= 0:
                continue
            p.vy += GRAVITY * 0.35 * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            lebend.append(p)
        self.state.particles = lebend

    def spawn_particles(self, x: float, y: float, count: int = 12,
                        color: str = "#7dd3fc") -> None:
        """Erzeugt einen kleinen Funken-Impuls (rein kosmetisch)."""
        for i in range(max(0, count)):
            winkel = (i / max(1, count)) * math.tau
            geschwindigkeit = 0.35 + (i % 3) * 0.12
            self.state.particles.append(Particle(
                x=x, y=y,
                vx=math.cos(winkel) * geschwindigkeit,
                vy=math.sin(winkel) * geschwindigkeit,
                life=0.6, color=color))

    # --------------------------------------------------- Gesten-Events
    def apply_event(self, event, x: float | None = None,
                    y: float | None = None) -> str:
        """Wendet ein Gesten-Event an und liefert eine kurze Rueckmeldung.

        Akzeptiert sowohl ``gesten.engine.Event`` (Feld ``kind``) als auch
        einfache Objekte mit ``name``. Die Position kann ueber die
        Parameter oder ueber die Event-Felder ``x``/``y`` kommen.
        """
        name = (getattr(event, "name", None)
                or getattr(event, "kind", "")
                or "")
        wert = float(getattr(event, "value", 0.0) or 0.0)
        if x is None:
            x = float(getattr(event, "x", 0.0) or 0.0)
        if y is None:
            y = float(getattr(event, "y", 0.0) or 0.0)
        handler = getattr(self, f"_on_{name}", None)
        if handler is None:
            return ""
        return handler(x, y, wert) or ""

    def _on_grab(self, x: float, y: float, wert: float) -> str:
        karte = self.card_at(x, y)
        if karte is None:
            return ""
        karte.grabbed = True
        karte.vx = karte.vy = 0.0
        self._grabbed_card = karte.id
        self._grab_offset = (karte.x - x, karte.y - y)
        self.spawn_particles(karte.x, karte.y, 8)
        return f"Gegriffen: {karte.title}"

    def _on_drag(self, x: float, y: float, wert: float) -> str:
        karte = self.card_by_id(self._grabbed_card)
        if karte is None:
            return ""
        karte.x = x + self._grab_offset[0]
        karte.y = y + self._grab_offset[1]
        karte.clamp()
        return ""

    def _on_drop(self, x: float, y: float, wert: float) -> str:
        karte = self.card_by_id(self._grabbed_card)
        self._grabbed_card = None
        if karte is None:
            return ""
        karte.grabbed = False
        if x >= DOCK_X:
            karte.docked = True
            karte.x = DOCK_X
            return f"Angedockt: {karte.title}"
        return f"Losgelassen: {karte.title}"

    def _on_flick(self, x: float, y: float, wert: float) -> str:
        karte = self.card_by_id(self._grabbed_card) or self.top_card()
        if karte is None:
            return ""
        karte.grabbed = False
        self._grabbed_card = None
        if wert >= FLICK_MIN:
            karte.vx = 2.2 * (1 if x >= 0.5 else -1)
            karte.vy = -0.6
            karte.angular_velocity = 4.0 * (1 if x >= 0.5 else -1)
            self.spawn_particles(karte.x, karte.y, 10)
            return f"geworfen: {karte.title}"
        return ""

    def _on_open(self, x: float, y: float, wert: float) -> str:
        orb = self.orb_at(x, y)
        if orb is not None:
            orb.opened = True
            self.spawn_particles(orb.x, orb.y, 14)
            return "Orb geoeffnet"
        karte = self.card_at(x, y) or self.top_card()
        if karte is None:
            return ""
        self.state.reader_open = True
        self.state.reader_card = karte.id
        self.state.reader_scroll = 0.0
        return f"Reader: {karte.title}"

    def _on_close(self, x: float, y: float, wert: float) -> str:
        if not self.state.reader_open:
            return ""
        self.state.reader_open = False
        self.state.reader_card = None
        return "Reader geschlossen"

    def _on_spin(self, x: float, y: float, wert: float) -> str:
        karte = self.card_by_id(self._grabbed_card) or self.top_card()
        if karte is None:
            return ""
        karte.angular_velocity += 6.0
        return f"rotiert: {karte.title}"

    def _on_push(self, x: float, y: float, wert: float) -> str:
        """Karte nach vorn drücken (vergrößern) und direkt im Inline-Editor öffnen."""
        karte = self.top_card()
        if karte is None:
            return ""
        karte.scale = min(karte.scale + 0.08, 1.6)
        # Inline-Editor aktivieren: die Karte selbst wird zum Editor
        self.state.editing_card = karte.id
        self.state.reader_open = False
        self.state.reader_card = None
        return f"vergrößert: {karte.title}"

    def _on_dock(self, x: float, y: float, wert: float) -> str:
        karte = self.top_card()
        if karte is None:
            return ""
        karte.docked = True
        karte.x = DOCK_X
        return f"angedockt: {karte.title}"

    def _on_peace(self, x: float, y: float, wert: float) -> str:
        """Friedenszeichen: Szene zuruecksetzen.

        Die Karten selbst bleiben erhalten (Objektbestand), sie kehren nur
        an ihre Ausgangsposition zurueck und verlieren Bewegung.
        """
        for karte in self.state.cards:
            karte.grabbed = False
            karte.vx = karte.vy = 0.0
            karte.angular_velocity = 0.0
            karte.angle = 0.0
            karte.scale = 1.0
            karte.x = karte.home_x
            karte.y = karte.home_y
        self.state.strokes.clear()
        self.state.reader_open = False
        self.state.reader_card = None
        self.state.scene_reset_count += 1
        self._grabbed_card = None
        self._ink_points = []
        return "Szene zurueckgesetzt"

    def _on_ink(self, x: float, y: float, wert: float) -> str:
        """Ink-Modus: der Zeiger malt Linien."""
        self._ink_points.append((x, y))
        if len(self._ink_points) > 2:
            self.state.strokes.append(Stroke(points=list(self._ink_points)))
            self._ink_points = [(x, y)]
        return ""

    def _on_squeeze(self, x: float, y: float, wert: float) -> str:
        """Beide Haende greifen zu: alle Karten werden eingefangen."""
        for karte in self.state.cards:
            if karte.alive and not karte.docked:
                karte.grabbed = True
                karte.vx = karte.vy = 0.0
        self.spawn_particles(0.5, 0.5, 16, "#a78bfa")
        return "Alles gegriffen"

    def _on_tidy(self, x: float, y: float, wert: float) -> str:
        """Aufraeumen: alle Karten ordentlich ins Shelf."""
        for karte in self.state.cards:
            if not karte.alive or karte.docked:
                continue
            karte.grabbed = False
            karte.vx = 0.0
            karte.vy = 0.0
            karte.x = 0.15 + (karte.z % 5) * 0.16
            karte.y = SHELF_Y - 0.02
            karte.angle = 0.0
        return "Aufgeraeumt"

    def _on_pull(self, x: float, y: float, wert: float) -> str:
        karte = self.top_card()
        if karte is None:
            return ""
        karte.scale = min(karte.scale + 0.05, 1.6)
        return ""

    def _on_zoom(self, x: float, y: float, wert: float) -> str:
        for karte in self.state.cards:
            if not karte.alive:
                continue
            karte.scale = min(max(karte.scale + wert * 0.02, 0.4), 2.0)
        return ""

    def _on_clap(self, x: float, y: float, wert: float) -> str:
        self.spawn_particles(0.5, 0.5, 12, "#fde68a")
        return "Klatschen"

    def _on_grab(self, x: float, y: float, wert: float = 0.0) -> str:
        """Eine Karte greifen (links-klicken oder Berührung).

        Es wird die oberste Karte am Position (x, y) ausgewählt und
        als ``grabbed`` markiert. Während des Greifs bleibt die Karte
        an der Mausposition stehen – Physik wird explizit deaktiviert
        (keine automatische Bewegung durch Schwerkraft oder Reibung).
        """
        karte = self.card_at(x, y)
        if karte is None:
            return ""
        if not karte.alive or karte.grabbed:
            return ""
        karte.grabbed = True
        self._grabbed_card = karte.id
        # Kartenposition bei Grab merken (falls nicht schon gesetzt)
        if karte.home_x == 0.5 and karte.home_y == 0.5:
            karte.home_x = karte.x
            karte.home_y = karte.y
        return "Karte gegriffen"

    def _on_drag(self, x: float, y: float, wert: float = 0.0) -> str:
        """Karte während des Ziehens bewegen.

        Die Karte folgt der Mausposition in normierten Koordinaten.
        Es wird sichergestellt, dass die Karte im Fensterbereich bleibt
        (clamp) und nicht durch das Shelf gleitet, solange sie gegriffen
        ist.
        """
        if self._grabbed_card is None:
            return ""
        karte = self.card_by_id(self._grabbed_card)
        if karte is None:
            return ""
        # Karte an Mausposition bewegen (normiert: 0..1)
        karte.x = min(max(x, 0.02), 0.98)
        karte.y = min(max(y, 0.02), 0.98)
        # Während des Ziehens keine Physik-Anwendung
        return "Karte bewegt"

    def _on_flick(self, x: float, y: float, wert: float = 0.0) -> str:
        """Karte flicken (schnelles Wischen loslassen).

        Wenn die Finger/ Maus losgelassen werden, erhält die Karte eine
        Endgeschwindigkeit basierend auf der Richtung (x, y) und dem
        Wert (wert). Die Karte fliegt dann frei – aber ohne
        standardmäßige Gravity-/Friction-Simulation, da Physik
        deaktiviert ist. Die Karte bleibt dort, wo sie landet.
        """
        karte = (
            self.top_card()
            if self._grabbed_card is None
            else self.card_by_id(self._grabbed_card)
        )
        if karte is None:
            return ""
        # Endgeschwindigkeit basierend auf wert und Richtung
        speed = max(abs(wert), 0.01)
        karte.vx = x * speed
        karte.vy = y * speed
        karte.grabbed = False
        self._grabbed_card = None
        # Nach dem Flicken ruft das UI-eventually step() auf,
        # aber mit physik=0 bleiben die Karten an ihrer Position.
        return "Karte geflickt"

    # ------------------------------------------------------- Szenen-API
    def reset_scene(self) -> None:
        """Setzt die Szene zurueck (Karten, Orbs, Spuren)."""
        self.state.cards.clear()
        self.state.orbs.clear()
        self.state.strokes.clear()
        self.state.particles.clear()
        self.state.reader_open = False
        self.state.reader_card = None
        self.state.scene_reset_count += 1
        self._grabbed_card = None
        self._ink_points = []

    def reader_content(self) -> str:
        """Text der aktuell geoeffneten Karte."""
        karte = self.card_by_id(self.state.reader_card)
        if karte is None:
            return ""
        return f"{karte.title}\n\n{karte.body}"

    def shelf_cards(self) -> list[Card]:
        """Karten, die frei im Raum liegen (nach unten sortiert)."""
        return sorted((c for c in self.state.cards if c.alive and not c.grabbed),
                      key=lambda c: (-c.y, c.z))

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

