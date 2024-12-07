import pandas as pd
import os
import re
from presidio_analyzer import Pattern, PatternRecognizer
from typing import List
import time

base_path = '/usr/share/data'
excel_file = os.path.join(base_path, 'ValidICD9-Jan2024.xlsx')
parquet_file = os.path.join(base_path, 'ValidICD9-Jan2024.parquet')

def convert_excel_to_parquet():
    """Convert Excel file to Parquet format if not already converted."""
    if not os.path.exists(parquet_file) or os.path.getmtime(parquet_file) < os.path.getmtime(excel_file):
        try:
            start_time = time.time()
            print("Converting Excel to Parquet...")
            df = pd.read_excel(excel_file)
            df.to_parquet(parquet_file, index=False)
            print(f"Conversion complete in {time.time() - start_time:.4f} seconds.")
        except Exception as e:
            print(f"Error during conversion to Parquet: {e}")

# Load ICD-9 data from Excel file with column pruning
def load_icd9_data() -> List[Pattern]:
    """Load ICD-9 data with column pruning from Parquet file."""
    try:
        # Convert Excel to Parquet if necessary
        convert_excel_to_parquet()

        # Start timing the read operation
        start_time = time.time()
        
        # Read only required columns from Parquet
        required_columns = ['CODE']
        icd9_df = pd.read_parquet(parquet_file, columns=required_columns)

        # Convert column to string and handle missing values
        icd9_df['CODE'] = icd9_df['CODE'].fillna("").astype(str)

        # Generate patterns for each ICD-9 code
        patterns = [
            Pattern(
                name=f"ICD-9 Code: {code}",
                regex=rf"\b{re.escape(code)}\b",
                score=0.9
            )
            for code in icd9_df['CODE']
        ]
        print(f"Data loaded in {time.time() - start_time:.4f} seconds.")
    except Exception as e:
        print(f"Error loading ICD-9 data: {e}")
        patterns = []
    return patterns

class ICD9Recognizer(PatternRecognizer):
    """Custom recognizer for ICD-9 codes and descriptions."""

    def __init__(self, supported_language: str = "en"):
        # Load ICD-9 patterns
        patterns = load_icd9_data()

        # Define the context words that may increase confidence
        context = [
            "icd-9", "code", "diagnosis", "disease", "condition", "medical"
        ]

        # Initialize the recognizer with patterns and context
        super().__init__(
            supported_entity="ICD9_CODE",
            patterns=patterns,
            context=context,
            supported_language=supported_language
        )
