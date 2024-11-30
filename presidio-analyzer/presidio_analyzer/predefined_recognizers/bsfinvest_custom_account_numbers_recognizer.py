import re
from typing import Optional, List
from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
import logging

logger = logging.getLogger("presidio-analyzer")

class BFSInvestCustomAccountRecognizer(PatternRecognizer):
    logger.info("Initializing Custom Account Number Recognizer...")

    def __init__(
        self,
        patterns: Optional[List[Pattern]] = None,
        context: Optional[List[str]] = None,
        supported_language: str = "en",
        supported_entity: str = "BFSInvest_CUSTOM_ACCOUNT",
        account_list_file: str = "/home/asoni/web/presidio_celery/presidio-analyzer/data/bgf_custom_acc.txt"
    ):
        # Load the custom account numbers from the file
        self.account_numbers = self._load_account_numbers(account_list_file)

        # Create a regex pattern to match any of the custom account numbers
        account_pattern = "|".join(re.escape(acc) for acc in self.account_numbers)
        pattern = Pattern("Custom Account Number", rf"\b({account_pattern})\b", 1.0)  # High confidence for any match

        patterns = [pattern] if not patterns else patterns
        super().__init__(
            supported_entity=supported_entity,
            patterns=patterns,
            context=context,
            supported_language=supported_language,
        )

    def _load_account_numbers(self, file_path: str) -> List[str]:
        """
        Load the list of custom account numbers from the provided file.
        """
        try:
            with open(file_path, 'r') as file:
                return [line.strip() for line in file.readlines() if line.strip()]
        except Exception as e:
            logger.error(f"Failed to load account numbers from {file_path}: {e}")
            return []

    def analyze(
        self, text: str, entities: List[str], nlp_artifacts=None
    ) -> List[RecognizerResult]:
        logger.info(f"Analyzing text for Custom Account Numbers")
        results = super().analyze(text, entities, nlp_artifacts)
        return results
