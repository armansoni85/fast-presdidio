import pandas as pd
import os
import time
import json
import pickle
import logging
from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
from typing import List
from concurrent.futures import ThreadPoolExecutor
import re
from .config import cache_enabled  # Import cache_enabled from config.py

# Configure the logger
logger = logging.getLogger("presidio-analyzer.ICD10Recognizer")
logger.setLevel(logging.DEBUG)  # Set the desired log level (DEBUG, INFO, etc.)
handler = logging.StreamHandler()  # Log to console
handler.setLevel(logging.DEBUG)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
logger.addHandler(handler)

# Paths
base_path = '/usr/share/data'
json_file = os.path.join(base_path, 'ValidICD10-Jan2024.json')
preprocessed_patterns_file = os.path.join(base_path, 'icd10_patterns.pkl')

# Cache patterns to avoid repeated loading
_cached_patterns = None

def load_preprocessed_patterns() -> List[Pattern]:
    """Load preprocessed ICD-10 regex patterns from a file."""
    global _cached_patterns
    if cache_enabled and _cached_patterns is not None:
        logger.debug("Using cached patterns.")
        return _cached_patterns

    start_time = time.time()
    try:
        with open(preprocessed_patterns_file, 'rb') as f:
            patterns = pickle.load(f)
        logger.info(f"Loaded preprocessed patterns in {time.time() - start_time:.4f} seconds.")
        if cache_enabled:
            _cached_patterns = patterns
        return patterns
    except Exception as e:
        logger.error(f"Failed to load preprocessed patterns: {e}")
        return []

def preprocess_and_save_patterns():
    """Preprocess ICD-10 data and save regex patterns to a file."""
    try:
        start_time = time.time()

        # Load JSON data
        logger.info("Loading JSON data...")
        with open(json_file, 'r') as f:
            data = json.load(f)
        logger.info(f"Loaded JSON data in {time.time() - start_time:.4f} seconds.")

        # Convert JSON to DataFrame
        start_time = time.time()
        logger.info("Converting JSON to DataFrame...")
        icd10_df = pd.DataFrame(data)
        icd10_df.fillna("", inplace=True)
        logger.info(f"Converted JSON to DataFrame in {time.time() - start_time:.4f} seconds.")

        # Create patterns in parallel
        start_time = time.time()
        logger.info("Creating regex patterns in parallel...")
        patterns = create_patterns_parallel(icd10_df)
        logger.info(f"Created regex patterns in {time.time() - start_time:.4f} seconds.")

        # Save patterns to a file
        start_time = time.time()
        with open(preprocessed_patterns_file, 'wb') as f:
            pickle.dump(patterns, f)
        logger.info(f"Saved patterns to {preprocessed_patterns_file} in {time.time() - start_time:.4f} seconds.")
    except Exception as e:
        logger.error(f"Error during preprocessing: {e}")

def create_patterns_parallel(icd10_df: pd.DataFrame) -> List[Pattern]:
    """Create regex patterns in parallel for ICD-10 data."""
    with ThreadPoolExecutor() as executor:
        code_patterns = list(executor.map(
            lambda code: Pattern(f"ICD-10 Code: {code}", rf"\b{re.escape(code)}\b", 1.0),
            icd10_df['CODE']
        ))
        short_desc_patterns = list(executor.map(
            lambda desc: Pattern(f"ICD-10 Short Desc: {desc}", re.escape(desc), 0.7),
            icd10_df['SHORT DESCRIPTION (VALID ICD-10 FY2024)']
        ))
        long_desc_patterns = list(executor.map(
            lambda desc: Pattern(f"ICD-10 Long Desc: {desc}", re.escape(desc), 0.7),
            icd10_df['LONG DESCRIPTION (VALID ICD-10 FY2024)']
        ))

    return code_patterns + short_desc_patterns + long_desc_patterns

def load_icd10_data() -> List[Pattern]:
    """Load ICD-10 regex patterns, either from preprocessed file or by preprocessing."""
    if os.path.exists(preprocessed_patterns_file) and cache_enabled:
        return load_preprocessed_patterns()
    else:
        logger.info("Preprocessed patterns not found or cache disabled. Preprocessing now...")
        preprocess_and_save_patterns()
        return load_preprocessed_patterns()

class ICD10Recognizer(PatternRecognizer):
    """Recognizer for identifying ICD-10 codes and descriptions."""
    
    def __init__(
        self,
        supported_language: str = "en",
        supported_entity: str = "ICD10_CODE",
    ):
        # Measure the start time for recognizer initialization
        start_time = time.time()

        # Load patterns
        self.patterns = load_icd10_data()

        # Precompile patterns for faster matching
        self.compiled_patterns = [
            (pattern.name, re.compile(pattern.regex), pattern.score) for pattern in self.patterns
        ]

        context = ["icd-10", "code", "diagnosis", "disease", "condition", "medical"]
        super().__init__(
            supported_entity=supported_entity,
            patterns=self.patterns,
            context=context,
            supported_language=supported_language,
        )
        
        # Measure the end time for recognizer initialization
        end_time = time.time()
        logger.info(f"Time taken to initialize ICD10Recognizer: {end_time - start_time:.4f} seconds")
        logger.debug(f"Loaded {len(self.patterns)} patterns for ICD10Recognizer.")

    def analyze(self, text, entities, nlp_artifacts=None):
        """
        Analyze the given text to find matches for ICD-10 patterns and align with tokens.

        Args:
            text (str): The text to analyze.
            entities (list): The entities to look for.
            nlp_artifacts: NLP artifacts (e.g., tokenization) provided by Presidio.

        Returns:
            List[RecognizerResult]: List of matches found in the text.
        """
        start_time = time.time()
        logger.info(f"Starting analysis for text: {text}")

        results = []

        if nlp_artifacts:
            # Create a map of token start and end positions for alignment
            tokens = nlp_artifacts.tokens
            token_start_map = {token.idx: token for token in tokens}
            token_end_map = {token.idx + len(token.text): token for token in tokens}
        else:
            token_start_map = {}
            token_end_map = {}

        for name, regex, score in self.compiled_patterns:
            for match in regex.finditer(text):
                match_start = match.start()
                match_end = match.end()

                # Ensure start and end align with tokens
                if not nlp_artifacts or (match_start in token_start_map and match_end in token_end_map):
                    results.append(RecognizerResult(
                        entity_type="ICD10_CODE",
                        start=match_start,
                        end=match_end,
                        score=score
                    ))
                else:
                    logger.warning(f"Match '{text[match_start:match_end]}' does not align with tokens. Skipping.")

        end_time = time.time()
        execution_time = end_time - start_time
        logger.info(f"Finished analysis. Total execution time: {execution_time:.4f} seconds.")
        logger.info(f"Found {len(results)} results during analysis.")

        return results
