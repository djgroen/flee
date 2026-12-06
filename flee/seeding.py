"""
Helpers for reproducible random number streams.

FLEE uses Python's ``random`` module and NumPy's global random state. Setting
the ``FLEE_SEED`` environment variable seeds both, so ensemble runs can be
reproduced. In MPI runs each rank derives a distinct stream from the base
seed.
"""

import os
import random

import numpy as np


def seed_rngs():
    """
    Seed Python's and NumPy's global RNGs when ``FLEE_SEED`` is set.

    Returns:
        int or None: The per-rank seed used, or None if FLEE_SEED is unset.
    """
    seed = os.environ.get("FLEE_SEED")
    if seed in (None, ""):
        return None

    try:
        seed = int(seed)
    except ValueError:
        raise ValueError("FLEE_SEED must be an integer, got %r" % seed)

    try:
        from mpi4py import MPI

        rank = MPI.COMM_WORLD.Get_rank()
    except Exception:
        rank = 0

    rank_seed = seed * 1000 + rank
    random.seed(rank_seed)
    np.random.seed(rank_seed)
    return rank_seed
