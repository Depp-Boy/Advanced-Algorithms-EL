
"""Location suitability scoring using Weighted Linear Combination (WLC)."""

import math

import pandas as pd


COMPONENTS = {
    "climate": "climate_score",
    "landcover": "landcover_score",
    "accessibility": "accessibility_score",
}

DEFAULT_WEIGHTS = {
    "climate": 1 / 3,
    "landcover": 1 / 3,
    "accessibility": 1 / 3,
}


def calculate_suitability(locations_df, weights=None):
    """
    Calculate apiary location suitability using a weighted sum.

    Parameters
    ----------
    locations_df : pandas.DataFrame
        Must contain location_id and all three component scores.
    weights : dict, optional
        Example:
        {
            "climate": 0.4,
            "landcover": 0.35,
            "accessibility": 0.25
        }
        Weights must be non-negative and sum to 1.

    Returns
    -------
    pandas.DataFrame
        location_id, component scores and suitability_score.
    """

    if not isinstance(locations_df, pd.DataFrame):
        raise ValueError("locations_df must be a pandas DataFrame.")

    required_columns = [
        "location_id",
        "climate_score",
        "landcover_score",
        "accessibility_score",
    ]

    missing_columns = [
        col for col in required_columns
        if col not in locations_df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    if locations_df.empty:
        raise ValueError("locations_df must contain at least one location.")

    # Validate location IDs
    ids = locations_df["location_id"]

    if ids.isna().any():
        raise ValueError("Missing location_id values found.")

    if not ids.map(
        lambda x: isinstance(x, str) and bool(x.strip())
    ).all():
        raise ValueError("All location_id values must be non-empty strings.")

    if ids.duplicated().any():
        raise ValueError("Duplicate location_id values found.")

    # Validate component scores
    result = locations_df[required_columns].copy()

    for column in COMPONENTS.values():

        if result[column].isna().any():
            raise ValueError(f"Missing values found in {column}.")

        try:
            result[column] = pd.to_numeric(
                result[column], errors="raise"
            )
        except (ValueError, TypeError):
            raise ValueError(
                f"Non-numeric values found in {column}."
            ) from None

        if not all(
            math.isfinite(float(value))
            for value in result[column]
        ):
            raise ValueError(
                f"Infinite or non-finite values found in {column}."
            )

        if ((result[column] < 0) | (result[column] > 1)).any():
            raise ValueError(
                f"Values in {column} must be between 0 and 1."
            )

    # Validate weights
    if weights is None:
        weights = DEFAULT_WEIGHTS.copy()

    if not isinstance(weights, dict):
        raise ValueError("weights must be a dictionary.")

    if set(weights.keys()) != set(COMPONENTS.keys()):
        raise ValueError(
            "Weights must contain exactly: "
            "'climate', 'landcover', 'accessibility'."
        )

    validated_weights = {}

    for name, weight in weights.items():
        if isinstance(weight, bool):
            raise ValueError(f"Invalid weight for {name}.")

        try:
            weight = float(weight)
        except (ValueError, TypeError):
            raise ValueError(
                f"Weight for {name} must be numeric."
            ) from None

        if not math.isfinite(weight) or weight < 0:
            raise ValueError(
                f"Weight for {name} must be finite and non-negative."
            )

        validated_weights[name] = weight

    if not math.isclose(
        sum(validated_weights.values()),
        1.0,
        rel_tol=0.0,
        abs_tol=1e-9,
    ):
        raise ValueError("Weights must sum to 1.")

    # Weighted Linear Combination
    result["suitability_score"] = sum(
        validated_weights[name] * result[column]
        for name, column in COMPONENTS.items()
    )

    return result.reset_index(drop=True)
