"""Tests des vidéos d'agencement (assembly_video.py), sans rendu."""
import numpy as np

import assembly_video as V


def test_frames_go_in_hold_then_out():
    poses = [np.eye(4)] * 5
    seq, t_in, t_out = V._frames_for_step(poses, fps=10, move_s=0.5, hold_s=0.3)
    assert seq[0] == 4 and seq[t_in - 1] == 0          # montage : du bout du geste à la place
    assert seq[t_in:t_out] == [0, 0, 0]                 # pause en place
    assert seq[-1] == 4 and t_out == 8                  # retrait : retour au bout du geste


def test_slug_is_ascii_and_short():
    assert V._slug("Plateau du sac (baïonnette)") == "plateau-du-sac-baionnette"
    assert len(V._slug("x" * 100)) == 40


def test_quat_identity():
    assert np.allclose(V._quat(np.eye(3)), [1, 0, 0, 0])
