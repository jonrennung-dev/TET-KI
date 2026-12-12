"""Hybrid Meta-Learning für TET: Kombiniert existierende Lernmechanismen mit Meta-RL-Fähigkeiten.

Dieses Modul ist so konzipiert, dass es:
1. Existierende Lernmechanismen (speichere_korrektur, lernzyklus) respektiert und erweitert
2. Meta-Learning-Fähigkeiten für schnelle Adaptation an neue Tasks bereitstellt
3. Vollständig lokal/offline läuft (keine externen KIs/Apis)
4. Optional in tet_core integrierbar, aber standardmäßig aktiv wenn vorhanden

Modified hybrid approach: kombiniert existierende Lernmechanismen mit neuen Meta-RL-Fähigkeiten.
Ersetzt bestehende Systeme nicht - arbeitet nebeneinanderher.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from runtime_paths import user_data_directory
from typing import Any, Optional

import numpy as np

logger = logging.getLogger("tet.meta_learning")

# Module-level Helper: Experience Collection aus bestehenden Quellen
# -------------------------------------------------------------------

def collect_experience_from_learning_history() -> list[dict[str, Any]]:
    """Sammle Experience aus dem bestehenden Lernzyklus (lernbezogene Beispiele).

    Liest aus daten/lernbeispiele.jsonl und extrahiert Transition-ähnliche Daten.
    Diese Funktion ist ein Brücke zwischen dem bestehenden Lernsystem und
    dem neuen Meta-Learning-Modul.

    Gibt Liste von Dicts mit state/next_state/reward/action Keys zurück.
    """
    from core import lernzyklus

    beispiele = lernzyklus._lese_jsonl(lernzyklus.BEISPIELE_DATEI)
    experiences = []

    for eintrag in beispiele:
        fehler = eintrag.get("fehler", "")
        korrektur = eintrag.get("korrektur", "")

        # Extrahiere mögliche "State"-Informationen aus dem Text
        combined_text = f"{fehler} {korrektur}"

        # Einfacher Transition-Eintrag erstellen
        state_vec = np.array([ord(c) for c in combined_text[:32]], dtype=np.float32)
        if len(state_vec) < 32:
            state_vec = np.pad(state_vec, (0, 32 - len(state_vec)))

        #Reward basierend auf Status
        status = eintrag.get("status", "zur_pruefung")
        reward_map = {
            "freigegeben": 1.0,
            "zur_pruefung": 0.5,
            "abgelehnt": 0.0,
        }
        reward = reward_map.get(status, 0.5)

        experience = {
            "state": state_vec,
            "next_state": state_vec * 0.9,  # Leichte Veränderung simulieren
            "reward": reward,
            "action": hash(combined_text) % 4,  # Aktionen basierend auf Text-Hash
            "source": "learning_history",
            "timestamp": eintrag.get("zeit", time.time()),
        }
        experiences.append(experience)

    logger.info(
        f"Erfahrungen aus Lernhistorie für Meta-RL gesammelt: {len(experiences)}"
    )
    return experiences


def collect_experience_from_feedback() -> list[dict[str, Any]]:
    """Sammle Experience aus dem Feedback-System (daten/feedback.jsonl).

    Extrahiere positive/negative Feedback als reward-signale für Meta-Learning.
    """
    from core import lernzyklus

    feedback = lernzyklus._lese_jsonl(lernzyklus.FEEDBACK_DATEI)
    experiences = []

    for feedback_entry in feedback:
        art = feedback_entry.get("art", "")
        text = feedback_entry.get("text", "")

        # Bestimme reward basierend auf Art
        reward_map = {"gut": 1.0, "schlecht": -0.5, "neutral": 0.0}
        reward = reward_map.get(art, 0.0)

        # State aus Text ableiten
        state_vec = np.array([ord(c) for c in text[:32]], dtype=np.float32)
        if len(state_vec) < 32:
            state_vec = np.pad(state_vec, (0, 32 - len(state_vec)))

        experience = {
            "state": state_vec,
            "next_state": state_vec * 1.0,
            "reward": reward,
            "action": hash(text) % 4 if text else 0,
            "source": "feedback_system",
            "timestamp": feedback_entry.get("zeit", time.time()),
        }
        experiences.append(experience)

    logger.info(f"Collected {len(experiences)} experiences from feedback for meta-RL")
    return experiences


# -------------------------------------------------------------------
# Convenience function für tet_core Integration
# -------------------------------------------------------------------

def create_meta_rl_instance() -> SimpleMetaRL:
    """Factory-Funktion zur Erstellung eines konfigurierten SimpleMetaRL-Instances.

    Wird von tet_core genutzt, um die Integration handhabbar zu halten.
    Erstellt Instanz und lädt vorherige Erfahrung aus dem Lernzyklus.
    """
    instance = SimpleMetaRL(context_dim=16, n_actions=4, inner_lr=0.05, meta_lr=0.001)

    # Versuche, vorherigen Zustand zu laden (falls vorhanden)
    instance.load_state()

    # Erfahrung aus bestehenden Systemen nachladen
    history_experiences = collect_experience_from_learning_history()
    feedback_experiences = collect_experience_from_feedback()

    for exp in history_experiences + feedback_experiences:
        instance.store_experience(exp)

    logger.info(
        f"Meta-RL instance created with {len(history_experiences) + len(feedback_experiences)} pre-loaded experiences"
    )
    return instance


def _fixed_vector(values: Any, size: int) -> np.ndarray:
    vector = np.zeros(size, dtype=np.float32)
    values_array = np.asarray(values, dtype=np.float32).reshape(-1)
    vector[: min(size, len(values_array))] = values_array[:size]
    return vector


class SimpleMetaRL:
    def get_status(self) -> dict[str, Any]:
        """Liefere aktuellen Status des Meta-Learning-Systems."""
        return {
            "total_experiences": self.meta_state["total_experiences"],
            "buffer_size": min(len(self.buffer), self.max_buffer),
            "policy_updates": self.meta_state["policy_updates"],
            "last_adaptation": self.meta_state["last_adaptation"],
            "context_dim": self.context_dim,
            "n_actions": self.n_actions,
            "buffer_ready": len(self.buffer) >= 10,  # Für Training ausreichend
        }

    def select_action(self, state: Any) -> tuple[int, np.ndarray]:
        context = _fixed_vector(state, self.context_dim)
        return self.policy_learner.select_action(context), context

    def save_state(self, path: Optional[Path] = None) -> None:
        """Speichere den aktuellen Meta-Lern-Zustand auf Disk.

        Speichert: Policy-Parameter, Buffer-Auszug, Meta-State.
        Wird genutzt bei App-Shutdown oder vor Modell-Änderungen.
        """
        save_path = path or self.meta_save_path
        save_path.parent.mkdir(parents=True, exist_ok=True)

        state_to_save = {
            "W": self.policy_learner.W.copy(),
            "b": self.policy_learner.b.copy(),
            "buffer": self.buffer[-100:],  # Letzte 100 Einträge
            "meta_state": self.meta_state.copy(),
            "context_dim": self.context_dim,
            "n_actions": self.n_actions,
        }

        try:
            np.save(str(save_path), state_to_save, allow_pickle=True)
            logger.info(f"Meta-Learning state saved to {save_path}")
        except Exception as e:
            logger.error(f"Failed to save meta-learning state: {e}")

    def load_state(self, path: Optional[Path] = None) -> None:
        """Lade vorherigen Meta-Lern-Zustand von Disk.

        Wiederaufnehmen von vorherigem Lernen bei App-Neustart.
        """
        load_path = path or self.meta_save_path
        if not load_path.is_file():
            logger.info(f"No meta-learning state file found at {load_path}")
            return

        try:
            loaded = np.load(str(load_path), allow_pickle=True).item()
            self.policy_learner.W = loaded["W"].astype(np.float32)
            self.policy_learner.b = loaded["b"].astype(np.float32)
            self.buffer = loaded.get("buffer", [])[-self.max_buffer :]
            self.meta_state = loaded.get("meta_state", self.meta_state.copy())
            self.meta_state["policy_updates"] = len(self.buffer) // 10  # Schätzer

            logger.info(
                f"Meta-Learning state loaded from {load_path}, "
                f"policy_updates={self.meta_state['policy_updates']}"
            )
        except Exception as e:
            logger.error(f"Failed to load meta-learning state: {e}")

    def adapt_to_task(self, initial_transitions: list[dict[str, Any]]) -> np.ndarray:
        """Adaptiere Policy an einen neuen Task anhand initialer Experience.

        Führt wenige Gradient Steps durch (inner-loop), ähnlich wie MAML,
        aber in vereinfachter Form.

        Gibt den adaptierten Context zurück, der für subsequent Actions genutzt werden kann.
        """
        if not initial_transitions:
            # Keine Experience – nutze Zero-Context
            return np.zeros(self.context_dim, dtype=np.float32)

        # Context inferenzieren
        context = self.context_inferencer.infer(initial_transitions)

        # Few-Shot Adaptation: 1-2 Policy Updates
        for _ in range(min(2, len(initial_transitions))):
            # Jede Transition nutzen für leichtes Update
            for t in initial_transitions[:3]:  # Max 3 Transitions
                state = _fixed_vector(t.get("state", [0.0]), 32)
                next_state = _fixed_vector(t.get("next_state", [0.0]), 32)
                reward = float(t.get("reward", 0.0))
                action = int(t.get("action", 0))

                context_diff = _fixed_vector(next_state - state, self.context_dim)
                self.policy_learner.update(context_diff, action, reward)

        self.meta_state["last_adaptation"] = time.time()
        logger.info(
            f"Task adaptation completed after {len(initial_transitions)} transitions"
        )

        return context

    def _lightweight_meta_update(self) -> None:
        """Führt ein leichtes Meta-Update basierend auf aktuellen Buffer-Daten durch.

        Dies ist eine vereinfachte Version des vollen Meta-Learning.
        Verändert nur die Policy-Parameter leicht basierend auf kürzester Experience.
        """
        if len(self.buffer) < 10:
            return

        # Nimm letze 10 Transitions für Update
        batch = self.buffer[-10:]

        # Gesamt-Summe der Rewards
        total_reward = sum(t["reward"] for t in batch)

        # Context aus Batch inferenzieren
        contexts = []
        for t in batch:
            state_diff = _fixed_vector(t["next_state"] - t["state"], self.context_dim)
            contexts.append(state_diff)

        if not contexts:
            return

        # Average Context
        avg_context = np.mean(contexts, axis=0).astype(np.float32)

        # Policy leicht anpassen basierend auf durchschnittlichemReward
        # Dies ist die "Adaptation" auf aktuellen Task/Context
        self.policy_learner.update(avg_context, batch[0]["action"], total_reward / len(batch))

        # Meta-State aktualisieren
        self.meta_state["policy_updates"] += 1
        self.meta_state["last_adaptation"] = time.time()

        logger.debug(
            f"Lightweight meta-update # {self.meta_state['policy_updates']} durchgeführt, "
            f"avg_reward={total_reward/len(batch):.3f}"
        )

    def store_experience(self, transition: dict[str, Any]) -> None:
        """Speichere eine Transition im Buffer für späteres Meta-Training.

        Diese Methode wird während normaler TET-Nutzung aufgerufen.
        Jede Transition sollte enthalten: state, next_state, reward, action,
        optional context_info.
        """
        # Normalisiere Transition
        normalized = {
            "state": _fixed_vector(transition.get("state", [0.0]), 32),
            "next_state": _fixed_vector(transition.get("next_state", [0.0]), 32),
            "reward": float(transition.get("reward", 0.0)),
            "action": int(transition.get("action", 0)),
            "timestamp": time.time(),
        }
        self.buffer.append(normalized)

        # Buffer size begrenzen
        if len(self.buffer) > self.max_buffer:
            # Entferne oldest Einträge (FIFO)
            self.buffer = self.buffer[-self.max_buffer :]

        self.meta_state["total_experiences"] += 1
        self.meta_state["last_adaptation"] = time.time()

        # Periodisches leichtes Training alle 50 Erfahrungen
        if self.meta_state["total_experiences"] % 50 == 0:
            self._lightweight_meta_update()

        logger.debug(
            f"Experience gespeichert. Buffer size: {len(self.buffer)}/{self.max_buffer}"
        )

    """Hybrid-Meta-Learning System für TET.

    Kombiniert:
    A. Existing Learning: Nutzt bereits gespeicherte Korrekturen aus
       daten/lernbeispiele.jsonl und daten/feedback.jsonl
    B. Meta-Adaptation: Inferred Task-Context und passt Policy leicht an
    C. Experience Sampling: Sammelt During normal usage Experience für spätere Meta-Training

    Wichtige Design-Entscheidungen (Hybrid):
    - Verändert NIEMALS Modellgewichte automatisch (like lernzyklus.py)
    - Speichert nur Meta-Parameter (Context encoder, Policy-Parameter)
    - Integration in handle_command als "leichte Adaptation"
    - Experience Collection läuft im Hintergrund über Task Manager
    """

    def __init__(
        self,
        context_dim: int = 16,
        n_actions: int = 4,
        inner_lr: float = 0.05,
        meta_lr: float = 0.001,
        max_buffer: int = 500,
    ):
        self.context_dim = context_dim
        self.n_actions = n_actions
        self.inner_lr = inner_lr  # Learning rate für inner-loop Adaptation
        self.meta_lr = meta_lr    # Learning rate für meta-level Update

        # Komponenten
        self.context_inferencer = SimpleContextInferencer(context_dim)
        self.policy_learner = SimplePolicyLearner(n_actions, context_dim, inner_lr)

        # Experience Buffer (off-policy storage)
        self.buffer: list[dict[str, Any]] = []
        self.max_buffer = max_buffer

        # Meta-Learning State (wird gespeichert/geladen)
        self.meta_state: dict[str, Any] = {
            "context_encoder_trained": False,
            "policy_updates": 0,
            "total_experiences": 0,
            "last_adaptation": 0.0,
        }

        # Pfade für Persistenz (projektintern)
        self.project_root = user_data_directory()
        self.meta_save_path = self.project_root / "tmp_path" / "meta_rl_state.npy"

        # Ensure tmp_path exists
        self.meta_save_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info("SimpleMetaRL initialisiert (hybrid mode)")

class SimplePolicyLearner:
    """Sehr simplified Policy-Gradient Learner für TETs Aktion-Space.

    Lernregel: Δw ∝ reward · ∇log π(w|context)
    Extrem leichtgewichtig – läuft in reinem Python mit numpy.
    """

    def __init__(self, n_actions: int = 4, context_dim: int = 16, lr: float = 0.01):
        self.n_actions = n_actions
        self.context_dim = context_dim
        self.lr = lr

        # Policy-Parameter: logits = W · context + b
        self.W = np.random.randn(n_actions, context_dim).astype(np.float32)
        self.b = np.random.randn(n_actions).astype(np.float32)

    def select_action(self, context: np.ndarray) -> int:
        """Wähle Aktion mittels Softmax über Context-projizierte Logits."""
        logits = self.W @ context + self.b  # shape: (n_actions,)
        # Numerisch stabile Softmax
        exp_logits = np.exp(logits - np.max(logits))
        probs = exp_logits / np.sum(exp_logits)
        # Stochastic selection
        action = int(np.random.choice(self.n_actions, p=probs))
        return action

    def update(self, context: np.ndarray, action: int, reward: float) -> None:
        """Einze-Schritt Policy-Gradient Update.

        Berechnet gradienten-basiertes Update unter Verwendung des rewards.
        """
        # Forward: compute log prob of taken action
        logits = self.W @ context + self.b
        exp_logits = np.exp(logits - np.max(logits))
        probs = exp_logits / np.sum(exp_logits)
        log_prob = np.log(probs[action] + 1e-8)

        # Gradient der Log-Policy bezüglich W und b
        # ∇_W log π = (1 - prob_action) · context^T (vereinfacht)
        # ∇_b log π = 1 - prob_action
        prob_action = probs[action]

        # Einfacher Update-Schritt
        self.W[action] += self.lr * (reward - 0.0) * (1.0 - prob_action) * context
        self.b[action] += self.lr * (reward - 0.0) * (1.0 - prob_action)

class SimpleContextInferencer:
    """Inferiert Task-Context aus begrenzter Experience – leichtgewichtig,
    off-policy kompatibel und ohne externe Dependencies."""

    def __init__(self, context_dim: int = 16):
        self.context_dim = context_dim
        # Encoder-Parameter: projiziert State-Differenzen in Context-Raum
        self.W_encoder = np.random.randn(context_dim, 32).astype(np.float32)
        self.b_encoder = np.zeros(context_dim, dtype=np.float32)

    def infer(self, transitions: list[dict[str, Any]]) -> np.ndarray:
        """Inferiere Context aus bis zu 5 Transitions.

        Jede Transition ist ein Dict mit mind. 'state' und 'next_state' als Liste/Array.
        """
        if not transitions or len(transitions) < 2:
            return np.zeros(self.context_dim, dtype=np.float32)

        # Nimm die ersten 3 (oder weniger) Transitions für Speed
        selected = transitions[:3]

        # State-Differenzen berechnen und averaging
        diffs = []
        for t in selected:
            state = _fixed_vector(t.get("state", [0.0]), 32)
            next_state = _fixed_vector(t.get("next_state", [0.0]), 32)
            diffs.append(next_state - state)

        if not diffs:
            return np.zeros(self.context_dim, dtype=np.float32)

        avg_diff = np.mean(diffs, axis=0)  # shape: (32,)

        # Projektion in Context-Raum
        context = np.tanh(
            np.dot(self.W_encoder, avg_diff) + self.b_encoder
        )  # shape: (context_dim,)
        return context