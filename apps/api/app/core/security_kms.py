import re


class PIIMasker:
    EMAIL_PATTERN = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
    SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
    PHONE_PATTERN = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")

    @classmethod
    def mask_pii(cls, text: str) -> str:
        if not text:
            return text
        masked = cls.EMAIL_PATTERN.sub("[MASKED_EMAIL]", text)
        masked = cls.SSN_PATTERN.sub("[MASKED_SSN]", masked)
        masked = cls.PHONE_PATTERN.sub("[MASKED_PHONE]", masked)
        return masked
