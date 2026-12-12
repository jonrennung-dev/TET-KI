"""Tests für SimpleMetaRL - hybriden Meta-Lern-Mechanismus für TET.

Diese Tests prüfen den hybriden Meta-Learning-Mechanismus, der:
1. Existierende Lernmechanismen (lernzyklus) respektiert
2. Meta-Adaptation für schnelle Task-Adaption bereitstellt
3. Vollständig lokal/offline läuft
4. Optional in tet_core integrierbar ist
"""

import logging

import numpy as np
import pytest

from core.meta_learning import (
    SimpleMetaRL,
    SimpleContextInferencer,
    SimplePolicyLearner,
    create_meta_rl_instance,
)


def test_context_inferencer_with_enough_transitions():
    """Context kann aus ausreichend Transitions inferiert werden."""
    inferencer = SimpleContextInferencer(context_dim=16)
    transitions = [
        {"state": [0.1, 0.2, 0.3], "next_state": [0.4, 0.5, 0.6]},
        {"state": [0.2, 0.3, 0.4], "next_state": [0.5, 0.6, 0.7]},
        {"state": [0.3, 0.4, 0.5], "next_state": [0.6, 0.7, 0.8]},
    ]
    context = inferencer.infer(transitions)
    assert context.shape == (16,)
    assert not np.allclose(context, 0.0)


def test_context_inferencer_with_few_transitions():
    """Context mit wenigen Transitions (>= 2) funktioniert."""
    inferencer = SimpleContextInferencer(context_dim=16)
    transitions = [
        {"state": [0.1, 0.2], "next_state": [0.4, 0.5]},
        {"state": [0.2, 0.3], "next_state": [0.5, 0.6]},
    ]
    context = inferencer.infer(transitions)
    assert context.shape == (16,)


def test_context_inferencer_with_insufficient_transitions():
    """Context mit zu wenigen Transitions gibt Zero-Context."""
    inferencer = SimpleContextInferencer(context_dim=16)
    context = inferencer.infer([])
    assert np.allclose(context, 0.0)

    context2 = inferencer.infer([{"state": [0.1], "next_state": [0.2]}])
    assert np.allclose(context2, 0.0)


def test_policy_learner_select_action():
    """Policy kann Aktion wählen."""
    learner = SimplePolicyLearner(n_actions=4, context_dim=16)
    context = np.random.randn(16).astype(np.float32)
    action = learner.select_action(context)
    assert 0 <= action < 4


def test_policy_learner_update():
    """Policy kann mit Update verändert werden."""
    learner = SimplePolicyLearner(n_actions=4, context_dim=16, lr=0.1)
    learner.W.fill(0.0)
    learner.b.fill(0.0)
    context = np.ones(16, dtype=np.float32)
    action = learner.select_action(context)
    W_orig = learner.W.copy()
    b_orig = learner.b.copy()
    learner.update(context, action, reward=1.0)
    assert not np.allclose(learner.W, W_orig)
    assert not np.allclose(learner.b, b_orig)


def test_missing_meta_state_is_normal_on_first_start(tmp_path, monkeypatch, caplog):
    monkeypatch.chdir(tmp_path)
    learner = SimpleMetaRL()

    with caplog.at_level(logging.WARNING):
        learner.load_state()

    assert "No meta-learning state file found" not in caplog.text
