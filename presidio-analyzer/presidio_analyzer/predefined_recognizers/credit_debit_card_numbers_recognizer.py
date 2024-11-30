import re
from typing import Optional, List
from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
import logging

logger = logging.getLogger("presidio-analyzer")

class DatotelCreditDebitCardRecognizer(PatternRecognizer):
    logger.info("Initializing Datotel Custom Credit/Debit Card Recognizer...")

    # Define patterns for credit and debit card numbers
    PATTERNS = [
        Pattern(
            "Credit/Debit Card - Formatted",
            r"\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b",  # 16-digit card number with optional spaces or hyphens
            0.5  # Initial confidence score for the pattern match
        ),
        Pattern(
            "Credit/Debit Card - Unformatted",
            r"\b\d{16}\b",  # Unformatted 16-digit card number
            0.5  # Initial confidence score for unformatted card number
        )
    ]

    # Context keywords for the Datotel custom project
    CONTEXT_TERMS = [
        "csv", "expiry date", "american express", "bankleitzahl", "handelsbanken"
    ]

    # Pattern for detecting Social Security Number (SSN) - formatted or unformatted
    SSN_PATTERN = r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b"

    def __init__(
        self,
        patterns: Optional[List[Pattern]] = None,
        context: Optional[List[str]] = None,
        supported_language: str = "en",
        supported_entity: str = "DATOTEL_CARD",
    ):
        patterns = patterns if patterns else self.PATTERNS
        context = context if context else self.CONTEXT_TERMS
        super().__init__(
            supported_entity=supported_entity,
            patterns=patterns,
            context=context,
            supported_language=supported_language,
        )

    def analyze(
        self, text: str, entities: List[str], nlp_artifacts=None
    ) -> List[RecognizerResult]:
        logger.info(f"Analyzing text for Datotel Custom Credit/Debit Card: {text}")
        results = super().analyze(text, entities, nlp_artifacts)

        for result in results:
            card_number = text[result.start:result.end]
            logger.debug(f"Detected Card Number: {card_number}, Confidence: {result.score}")

            # Search for context terms within 10 characters of the card number
            nearby_text = text[max(0, result.start - 10):min(len(text), result.end + 10)].lower()
            if any(term in nearby_text for term in self.CONTEXT_TERMS):
                logger.info(f"Context term found near card number: {card_number}")

                # Check for SSN within 10 characters of the card number or term
                ssn_match = re.search(self.SSN_PATTERN, nearby_text)
                if ssn_match:
                    logger.info(f"SSN detected near card number: {ssn_match.group()}. Setting high confidence.")
                    result.score = 1.0  # High confidence if SSN is found
                else:
                    logger.warning(f"No SSN detected near card number: {card_number}. Lowering confidence.")
                    result.score = 0.5  # Medium confidence if no SSN is found
            else:
                logger.warning(f"No context term found for card number: {card_number}")
                result.score = 0.0  # Low confidence if no context term is found

        return results
