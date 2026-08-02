FUSION_MAP = {
    "ranked": "rankedFusion",
    "relative_score": "relativeScoreFusion",
}


def map_fusion_type(value: str) -> str:
    try:
        return FUSION_MAP[value]
    except KeyError as exc:
        supported = ", ".join(sorted(FUSION_MAP))
        raise ValueError(
            f"Unsupported fusion type '{value}'; expected one of: {supported}"
        ) from exc
