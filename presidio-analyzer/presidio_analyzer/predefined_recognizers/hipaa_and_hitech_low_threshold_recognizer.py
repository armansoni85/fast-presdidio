from presidio_analyzer import RecognizerResult, LocalRecognizer
from typing import List
from .hipaa_and_hitech_drug_recognizer import DrugRecognizer
from .hipaa_and_hitech_ICD9_recognizer import ICD9Recognizer
from .hipaa_and_hitech_ICD10_recognizer import ICD10Recognizer
from .hipaa_and_hitech_ingredients_recognizer import IngredientRecognizer
import re


class LowThresholdHIPAARecognizer(LocalRecognizer):
    """Recognizer implementing the combined Low Threshold HIPAA policy."""

    NUMBER_PATTERN = re.compile(r"\b\d{6,}\b")
    SSN_PATTERN = re.compile(r"\b\d{9}\b")
    DATE_PATTERN = re.compile(r"\b(?:DOB|DOS|Date of Birth|Date of Service)[:\s]*(\d{2}[/-]\d{2}[/-]\d{4})\b", re.IGNORECASE)
    NAME_PATTERN = re.compile(r"\b[A-Z][a-z]+\s[A-Z][a-z]+\b")  # Simple Proper Name detection (First Last)

    def __init__(self, supported_language="en"):
        super().__init__(
            supported_entities=["HIPAA_HITECH_LOW_THRESHOLD"],
            supported_language=supported_language,
        )
        self.drug_recognizer = DrugRecognizer()
        self.ingredient_recognizer = IngredientRecognizer()
        self.icd9_recognizer = ICD9Recognizer()
        self.icd10_recognizer = ICD10Recognizer()

    def analyze(self, text, entities, nlp_artifacts=None):
        results = []

        # Condition 1: Numbers (6+ digits) or Unformatted SSNs
        condition1_results = [
            RecognizerResult("NUMBER", m.start(), m.end(), 0.8)
            for m in self.NUMBER_PATTERN.finditer(text)
        ]
        condition1_results += [
            RecognizerResult("US_SSN_UNFORMATTED", m.start(), m.end(), 0.9)
            for m in self.SSN_PATTERN.finditer(text)
        ]

        # Condition 2: Diseases, Procedures, Drugs, Ingredients
        condition2_results = []
        condition2_results += self.drug_recognizer.analyze(text, entities, nlp_artifacts)
        condition2_results += self.ingredient_recognizer.analyze(text, entities, nlp_artifacts)
        condition2_results += self.icd9_recognizer.analyze(text, entities, nlp_artifacts)
        condition2_results += self.icd10_recognizer.analyze(text, entities, nlp_artifacts)

        # Condition 3: Proper Names
        condition3_results = [
            RecognizerResult("PROPER_NAME", m.start(), m.end(), 0.7)
            for m in self.NAME_PATTERN.finditer(text)
        ]

        # Condition 4: US Date Formats
        condition4_results = [
            RecognizerResult("US_DATE", m.start(1), m.end(1), 0.8)
            for m in self.DATE_PATTERN.finditer(text)
        ]

        # Check all conditions
        if condition1_results and condition2_results and condition3_results and condition4_results:
            results.extend(condition1_results)
            results.extend(condition2_results)
            results.extend(condition3_results)
            results.extend(condition4_results)

        return self._filter_overlaps(results)

    def _filter_overlaps(self, results: List[RecognizerResult]) -> List[RecognizerResult]:
        results.sort(key=lambda x: (x.start, -x.score))
        filtered = []
        seen = set()

        for res in results:
            key = (res.start, res.end, res.entity_type)
            if key not in seen:
                filtered.append(res)
                seen.add(key)
        return filtered

