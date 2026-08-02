def distance_to_relevance(distance: float) -> float:
    """Map non-negative vector distance to [0, 1]; this is not a probability."""
    return 1.0 / (1.0 + max(distance, 0.0))
