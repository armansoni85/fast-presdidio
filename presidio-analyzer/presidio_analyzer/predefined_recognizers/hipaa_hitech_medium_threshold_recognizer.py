from typing import List, Optional
from presidio_analyzer import Pattern, PatternRecognizer
import pandas as pd
import re
import os
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

class HIPAAHITECHMEDIUMRecognizer(PatternRecognizer):
    """
    Recognize entities associated with HIPAA and HITECH medium-threshold violations.
    Includes detection of custom patient numbers, SSNs, National Provider IDs, and healthcare-related terms.
    """

    def __init__(
        self,
        patterns: Optional[List[Pattern]] = None,
        context: Optional[List[str]] = None,
        supported_language: str = "en",
        supported_entity: str = "HIPAA_HITECH_MEDIUM",
        base_file_path: str = '/home/asoni/web/presidio_celery/presidio-analyzer/data/',
    ):
        self.base_file_path = base_file_path

        # Load healthcare data only once during initialization using parallel processing
        if patterns is None:
            patterns = self._load_patterns()
        if context is None:
            context = self._load_context()
        
        super().__init__(
            supported_entity=supported_entity,
            patterns=patterns,
            context=context,
            supported_language=supported_language,
        )

    def _load_patterns(self) -> List[Pattern]:
        """
        Load all patterns, including custom patient numbers, SSNs, National Provider IDs, and healthcare-related terms.
        Healthcare dictionaries are loaded once using parallel processing.
        """
        # Predefined patterns for Patient Number, SSN, and National Provider ID
        patterns = [
            Pattern(
                "4+ Digit Number",
                r"\b\d{4,}\b",
                0.4,
            ),
            Pattern(
                "Unformatted SSN",
                r"\b\d{3}\d{2}\d{4}\b",
                0.9,
            ),
            Pattern(
                "National Provider ID",
                r"\b\d{10}\b",
                0.8,
            ),
        ]

        # Load healthcare-related patterns in parallel using ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(self._load_icd9_data): 'ICD-9',
                executor.submit(self._load_icd10_data): 'ICD-10',
                executor.submit(self._load_drug_and_ingredient_data): 'Drugs and Compounds'
            }

            for future in as_completed(futures):
                try:
                    result = future.result()
                    patterns.extend(result)
                except Exception as e:
                    print(f"Error loading {futures[future]} data: {e}")

        return patterns

    @staticmethod
    def _load_context() -> List[str]:
        return [
            "patient identification number",
            "patient id",
            "patient number",
            "patient #",
            "pin",
            "disease",
            "injury",
            "medical procedure",
            "drug",
            "compound",
        ]

    def _load_icd9_data(self) -> List[Pattern]:
        """
        Load ICD-9 patterns lazily from a Parquet file.
        """
        icd9_patterns = []
        icd9_file_path = os.path.join(self.base_file_path, 'ValidICD9-Jan2024.parquet')

        # Read ICD-9 data from Parquet file
        df_icd9 = pd.read_parquet(icd9_file_path, columns=['CODE', 'LONG DESCRIPTION (VALID ICD-9 FY2024)'])
        for _, row in df_icd9.iterrows():
            code = str(row['CODE'])
            description = re.escape(str(row['LONG DESCRIPTION (VALID ICD-9 FY2024)']))
            icd9_patterns.append(Pattern(f"ICD-9 Code: {code}", fr"\b{code}\b|\b{description}\b", 0.8))
        
        return icd9_patterns

    def _load_icd10_data(self) -> List[Pattern]:
        """
        Load ICD-10 patterns lazily from a Parquet file.
        """
        icd10_patterns = []
        icd10_file_path = os.path.join(self.base_file_path, 'ValidICD10-Jan2024.parquet')

        # Read ICD-10 data from Parquet file
        df_icd10 = pd.read_parquet(icd10_file_path, columns=['CODE', 'SHORT DESCRIPTION (VALID ICD-10 FY2024)', 'LONG DESCRIPTION (VALID ICD-10 FY2024)'])
        for _, row in df_icd10.iterrows():
            code = str(row['CODE'])
            description_short = re.escape(str(row['SHORT DESCRIPTION (VALID ICD-10 FY2024)']))
            description_long = re.escape(str(row['LONG DESCRIPTION (VALID ICD-10 FY2024)']))
            icd10_patterns.append(Pattern(f"ICD-10 Code: {code}", fr"\b{code}\b|\b{description_short}\b|\b{description_long}\b", 0.8))
        
        return icd10_patterns

    def _load_drug_and_ingredient_data(self) -> List[Pattern]:
        """
        Load drug and ingredient patterns lazily from JSON files.
        """
        patterns = []

        # Load drugs from JSON file
        drug_file_path = os.path.join(self.base_file_path, 'drug.json')
        with open(drug_file_path, 'r') as file:
            drugs = json.load(file)
            for drug in drugs:
                patterns.append(Pattern(f"Drug: {drug}", fr"\b{re.escape(drug)}\b", 0.8))

        # Load ingredients from JSON file
        ingredients_file_path = os.path.join(self.base_file_path, 'Ingredients.json')
        with open(ingredients_file_path, 'r') as file:
            ingredients = json.load(file)
            for ingredient in ingredients:
                patterns.append(Pattern(f"Compound: {ingredient}", fr"\b{re.escape(ingredient)}\b", 0.8))

        return patterns
