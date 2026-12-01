
# Apiary Location Suitability Scoring

## 1. Introduction

Apiary location suitability refers to how appropriate a geographical location is for placing managed honeybee colonies.

The project uses a Weighted Linear Combination (WLC) model to calculate a suitability score between 0 and 1.

A higher score indicates better suitability based on the selected parameters.

## 2. Suitability Parameters

The current implementation uses three parameters.

### 2.1 Climate Suitability

Climate suitability represents how favorable the climatic conditions of a location are for maintaining honeybee colonies.

Factors relevant to real-world assessment include:
- Temperature
- Humidity
- Rainfall
- Wind conditions
- Extreme weather exposure

A higher score indicates more favorable climatic conditions.

The current project uses an illustrative climate score. It is not a measurement obtained from field observations.

### 2.2 Land-cover Suitability

Land-cover suitability represents the suitability of the surrounding land and vegetation for supporting apiary placement.

Relevant real-world considerations include:
- Vegetation availability
- Natural habitat
- Agricultural land use
- Environmental disturbance
- Availability of flowering vegetation

A higher score indicates more favorable land-cover conditions.

The current project uses illustrative land-cover scores.

### 2.3 Accessibility Suitability

Accessibility represents how easily beekeepers can reach and maintain a candidate apiary location.

Relevant considerations include:
- Road connectivity
- Distance from accessible roads
- Transportation convenience
- Ease of colony inspection and maintenance

A higher score indicates better accessibility.

The current project uses illustrative accessibility scores.

## 3. Weighted Linear Combination Model

The project uses a Weighted Linear Combination (WLC) approach.

The suitability score is calculated using:

S(l) = wc × C(l) + wl × L(l) + wa × A(l)

Where:

- S(l) = Suitability score of location l
- C(l) = Climate score
- L(l) = Land-cover score
- A(l) = Accessibility score
- wc = Climate weight
- wl = Land-cover weight
- wa = Accessibility weight

All component scores are normalized between 0 and 1.

All weights must be non-negative and their sum must equal 1.

## 4. Default Weights

The implementation uses equal weights:

- Climate = 1/3
- Land cover = 1/3
- Accessibility = 1/3

Equal weighting is used because validated evidence is not currently available to justify a different weighting scheme.

The implementation also supports configurable weights.

Example:

- Climate = 0.5
- Land cover = 0.3
- Accessibility = 0.2

Custom weights allow future experiments with different suitability priorities.

These weights should be justified through ecological research or expert validation before real-world use.

## 5. Suitability Calculation

The implementation is available in suitability.py.

Main function:

calculate_suitability(locations_df, weights=None)

The function:

1. Checks required columns.
2. Validates location IDs.
3. Rejects duplicate IDs.
4. Checks missing values.
5. Validates numeric and finite component scores.
6. Ensures scores are between 0 and 1.
7. Validates configurable weights.
8. Calculates the weighted suitability score.
9. Returns the component scores and final score.

The output contains:

- location_id
- climate_score
- landcover_score
- accessibility_score
- suitability_score

The location order is preserved.

## 6. Sample Results

The current sample dataset contains four candidate locations.

Using equal weights:

| Location | Suitability Score |
|---|---:|
| LOC_01 | 0.8100 |
| LOC_02 | 0.8033 |
| LOC_03 | 0.7867 |
| LOC_04 | 0.7733 |

These values are calculated from illustrative input scores.

They must not be interpreted as verified ecological suitability measurements.

## 7. Difference Between Suitability and Forage Availability

General location suitability and monthly forage availability are separate concepts.

Suitability represents relatively stable characteristics of a candidate location.

Forage availability represents the seasonal availability of nectar and pollen sources.

The project stores monthly forage information separately in:

data/flowering_calendar.csv

This separation allows the migration optimizer to consider both location suitability and seasonal forage conditions.

## 8. Additional Real-World Factors

Several factors are important for practical apiary placement but are not currently implemented.

### Water Availability
Honeybee colonies require access to clean water.

### Pesticide Exposure
Exposure to harmful agricultural chemicals can affect colony health.

### Shelter and Drainage
Locations should provide protection from strong winds and excessive water accumulation.

### Field Validation
Candidate locations should be assessed through field observations and expert input.

These factors are identified as future improvements and are not included in the current calculation.

## 9. Data Limitations

The current prototype uses illustrative environmental scores.

The data is intended to demonstrate the algorithm and software integration.

It is not a validated Karnataka-wide apiary suitability assessment.

Real-world implementation would require:

- Verified meteorological data.
- Land-cover and vegetation datasets.
- Road-network and accessibility data.
- Bee-flora surveys.
- Flowering-period observations.
- Water availability information.
- Pesticide exposure assessments.
- Field validation by apiculture experts.

## 10. Conclusion

The suitability module provides a simple, explainable and reusable method for ranking candidate apiary locations.

The WLC approach combines three normalized environmental and practical parameters.

The module produces a suitability score between 0 and 1 and is compatible with the project's Dynamic Programming migration optimizer.
