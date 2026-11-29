"""Portable encoder and prediction rule for the approved CAP-SIS trees."""
import numpy as np
import pandas as pd

CATEGORICAL = {'term_type', 'major', 'error_type', 'class_raw', 'requested_course_form'}
MIN_CATEGORY = 10
UNKNOWN = 'unknown'
BLANK_TEXT = {'', 'nan', 'None', 'NA', '<NA>', 'NaN', UNKNOWN}
NEW_SECTION_BAR = 0.7


class Encoder:
    def fit(self, table, columns):
        self.columns = list(columns)
        self.levels = {}
        self.has_unknown = {}
        for col in [c for c in self.columns if c in CATEGORICAL]:
            values = self._text(table[col])
            counts = values[values != UNKNOWN].value_counts()
            self.levels[col] = sorted(counts[counts >= MIN_CATEGORY].index)
            self.has_unknown[col] = bool((values == UNKNOWN).any())
        return self

    @staticmethod
    def _text(series):
        values = series.astype(object).where(series.notna(), UNKNOWN).astype(str).str.strip()
        return values.where(~values.isin(BLANK_TEXT), UNKNOWN)

    def transform(self, table):
        out = {}
        for col in self.columns:
            if col in self.levels:
                values = self._text(table[col])
                for level in self.levels[col]:
                    out[f'{col}={level}'] = (values == level).astype(float)
                out[f'{col}=other'] = (~values.isin(self.levels[col]) & (values != UNKNOWN)).astype(float)
                if self.has_unknown[col]:
                    out[f'{col}={UNKNOWN}'] = (values == UNKNOWN).astype(float)
            else:
                values = table[col]
                if values.dtype == object:
                    values = values.map(lambda value: {'True': 1.0, 'False': 0.0}.get(value, value)
                                        if isinstance(value, str) else value)
                out[col] = pd.to_numeric(values, errors='coerce').astype(float)
        return pd.DataFrame(out, index=table.index)


def recommend(model, encoded, threshold=NEW_SECTION_BAR):
    classes = list(model.classes_)
    if threshold is None or 'new section' not in classes:
        return model.predict(encoded)
    probabilities = model.predict_proba(encoded)
    new_index = classes.index('new section')
    other = probabilities.copy()
    other[:, new_index] = -1.0
    fallback = np.asarray(classes, dtype=object)[other.argmax(axis=1)]
    return np.where(probabilities[:, new_index] >= threshold, 'new section', fallback).astype(object)

