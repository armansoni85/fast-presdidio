from presidio_analyzer import RecognizerResult, LocalRecognizer
from typing import List
from .hipaa_and_hitech_ICD9_recognizer import ICD9Recognizer
from .hipaa_and_hitech_ICD10_recognizer import ICD10Recognizer
from .hipaa_and_hitech_drug_recognizer import DrugRecognizer
from .hipaa_and_hitech_ingredients_recognizer import IngredientRecognizer
from .us_ssn_recognizer import UsSsnRecognizer
from .npi_recognizer import NPIRecognizer

class HipaaRegRecognizer(LocalRecognizer):
    """Recognizer that combines multiple recognizers according to HIPAAREG policy."""

    def __init__(self, supported_language="en", supported_entity="HIPAAREG"):
        self.icd9 = ICD9Recognizer()
        self.icd10 = ICD10Recognizer()
        self.drug = DrugRecognizer()
        self.ingredient = IngredientRecognizer()
        self.ssn = UsSsnRecognizer()
        self.npi = NPIRecognizer()
        super().__init__(
            supported_entities=[supported_entity],
            supported_language=supported_language
        )

    def analyze(self, text: str, entities: List[str], nlp_artifacts=None):
        results = []

        # Condition A: Healthcare Dictionaries
        dict_matches = (
            self.icd9.analyze(text, entities, nlp_artifacts) +
            self.icd10.analyze(text, entities, nlp_artifacts) +
            self.drug.analyze(text, entities, nlp_artifacts) +
            self.ingredient.analyze(text, entities, nlp_artifacts)
        )

        # Condition B: SSN or NPI
        id_matches = (
            self.ssn.analyze(text, entities, nlp_artifacts) +
            self.npi.analyze(text, entities, nlp_artifacts)
        )

        # Only trigger if both conditions are satisfied
        if dict_matches and id_matches:
            results.extend(dict_matches)
            results.extend(id_matches)

        # Optionally, apply scoring logic here if needed

        return self._filter_overlaps(results)

    def _filter_overlaps(self, results: List[RecognizerResult]) -> List[RecognizerResult]:
        """Remove overlapping results, keeping highest scores."""
        results.sort(key=lambda x: (x.start, -x.score))
        filtered = []
        seen = set()

        for res in results:
            key = (res.start, res.end, res.entity_type)
            if key not in seen:
                filtered.append(res)
                seen.add(key)
        return filtered
