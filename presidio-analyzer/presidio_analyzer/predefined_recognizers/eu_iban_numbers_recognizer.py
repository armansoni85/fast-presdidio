from typing import Optional, List
from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
import logging
import re

logger = logging.getLogger("presidio-analyzer")

class EU_IBANRecognizer(PatternRecognizer):
    logger.info("Initializing EU IBAN Recognizer...")

    # Class attributes for IBAN lengths and valid bank codes
    IBAN_LENGTHS = {
    "AT": 20,  # Austria
    "BE": 16,  # Belgium
    "BG": 22,  # Bulgaria
    "HR": 21,  # Croatia
    "CY": 28,  # Cyprus
    "CZ": 24,  # Czech Republic
    "DK": 18,  # Denmark
    "EE": 20,  # Estonia
    "FI": 18,  # Finland
    "FR": 27,  # France
    "DE": 22,  # Germany
    "GR": 27,  # Greece
    "HU": 28,  # Hungary
    "IE": 22,  # Ireland
    "IT": 27,  # Italy
    "LV": 21,  # Latvia
    "LT": 20,  # Lithuania
    "LU": 20,  # Luxembourg
    "MT": 31,  # Malta
    "NL": 18,  # Netherlands
    "PL": 28,  # Poland
    "PT": 25,  # Portugal
    "RO": 24,  # Romania
    "SK": 24,  # Slovakia
    "SI": 19,  # Slovenia
    "ES": 24,  # Spain
    "SE": 24   # Sweden
    }


    VALID_BANK_CODES = {
    "AT": ["BAWA", "OBKL", "RZBA"],  # Austria
    "BE": ["BBRU", "KBCB"],  # Belgium
    "BG": ["BUIN", "UBBS"],  # Bulgaria
    "HR": ["PBZG", "ZABA"],  # Croatia
    "CY": ["BOCY", "USBK"],  # Cyprus
    "CZ": ["CEKO", "KOMB", "FIOB"],  # Czech Republic
    "DK": ["DABA"],  # Denmark
    "EE": ["LHVB", "HABA"],  # Estonia
    "FI": ["OKOY", "HELS"],  # Finland
    "FR": ["BNPP", "CCBP", "CEPA", "CMCI"],  # France
    "DE": ["DEUT", "COBA", "DRES", "HYVE"],  # Germany
    "GR": ["ETHN", "ALPH", "EUROB", "PIRE"],  # Greece
    "HU": ["OTPV"],  # Hungary
    "IE": ["AIBK", "BOFI", "ULSB"],  # Ireland
    "IT": ["BCIT", "BROM", "BPPI"],  # Italy
    "LV": ["HABA", "PARX"],  # Latvia
    "LT": ["SECB", "KUBL"],  # Lithuania
    "LU": ["BCEE", "BGLL"],  # Luxembourg
    "MT": ["VALL", "APS"],  # Malta
    "NL": ["ABNA", "INGB", "RABO", "SNSB"],  # Netherlands
    "PL": ["BPKO", "BREX", "BPHK"],  # Poland
    "PT": ["CGDP", "BCOM", "BBPI"],  # Portugal
    "RO": ["RZBR", "BRDE"],  # Romania
    "SK": ["SLSP", "TATR"],  # Slovakia
    "SI": ["BASI", "LJBASI"],  # Slovenia
    "ES": ["BBVA", "BSCH", "CAIX", "SABM"],  # Spain
    "SE": ["HAND", "NDEA", "SWED"]  # Sweden
    }


    # Define patterns for IBANs
    PATTERNS = [
        Pattern(
            "EU IBAN - General Pattern",
            r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b",  # General IBAN pattern
            0.5  # Initial confidence score for the pattern match
        )
    ]

    # Context keywords for IBAN
    CONTEXT = [
        "IBAN", "international bank account number", "numéro de compte",
        "nummer IBAN", "code IBAN", "identifiant bancaire"
    ]

    def __init__(self, patterns=None, context=None, supported_language="en", supported_entity="EU_IBAN"):
        patterns = patterns if patterns else self.PATTERNS
        context = context if context else self.CONTEXT
        super().__init__(
            supported_entity=supported_entity,
            patterns=patterns,
            context=context,
            supported_language=supported_language,
        )

    def analyze(self, text: str, entities: List[str], nlp_artifacts=None) -> List[RecognizerResult]:
        logger.info(f"Analyzing text for EU IBAN: {text}")
        results = super().analyze(text, entities, nlp_artifacts)

        for result in results:
            iban_number = text[result.start:result.end]
            logger.debug(f"Detected IBAN: {iban_number}, Confidence: {result.score}")

            # Remove spaces for checksum validation
            cleaned_iban = re.sub(r"\s+", "", iban_number)

            # Perform checksum and bank code validation
            if self._is_valid_checksum(cleaned_iban):
                logger.info(f"Valid IBAN: {iban_number}")
                result.score = 1.0  # High confidence if all validations pass
            else:
                logger.warning(f"Invalid IBAN: {iban_number}")
                result.score = 0.0  # Invalid IBAN gets a low confidence score
        return results

    def _has_valid_length(self, iban: str) -> bool:
        """
        Validate the length of the IBAN based on the country code.
        """
        country_code = iban[:2]
        expected_length = self.IBAN_LENGTHS.get(country_code)

        # Log for debugging
        logger.debug(f"Country Code: {country_code}, IBAN Length: {len(iban)}, Expected Length: {expected_length}")

        return len(iban) == expected_length

    def _has_valid_bank_code(self, iban: str) -> bool:
        """
        Validate the bank code in the IBAN for the given country.
        """
        country_code = iban[:2]
        bank_code = iban[4:8]  # Extract bank code

        # Retrieve valid bank codes for the country
        valid_bank_codes = self.VALID_BANK_CODES.get(country_code)

        # Log for debugging
        logger.debug(f"Country Code: {country_code}, Bank Code: {bank_code}")
        logger.debug(f"Valid Bank Codes: {valid_bank_codes}")

        # Return False if no bank codes are defined for the country or if the code is invalid
        return valid_bank_codes and bank_code in valid_bank_codes

    def _is_valid_checksum(self, iban: str) -> bool:
        """
        Validate the IBAN checksum using the ISO 7064 Mod 97–10 algorithm.
        """
        try:
            # Validate IBAN length
            if not self._has_valid_length(iban):
                logger.warning(f"Invalid length for IBAN: {iban}")
                return False

            # Validate bank code
            if not self._has_valid_bank_code(iban):
                logger.warning(f"Invalid bank code for IBAN: {iban}")
                return False

            # Rearrange IBAN for checksum validation
            rearranged_iban = iban[4:] + iban[:4]

            # Convert letters to numbers (A = 10, ..., Z = 35)
            numeric_iban = ''.join(str(int(char, 36)) if char.isalpha() else char for char in rearranged_iban)

            # Modulus 97 check
            return int(numeric_iban) % 97 == 1
        except ValueError as e:
            logger.error(f"Error processing IBAN '{iban}': {e}")
            return False