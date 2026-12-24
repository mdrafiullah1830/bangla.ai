"""Bijoy (SutonnyMJ) <-> Unicode Bangla converter.

Pure Python port of the engine behind https://www.kovapdf.com/bijoy-to-unicode.
Built by KovaPDF, https://www.kovapdf.com
"""

from ._engine import (
    bijoy_to_unicode,
    convert_with_report,
    detect_encoding,
    is_bijoy_font,
    unicode_to_bijoy,
)
from ._tables import BIJOY_FONT_NAMES

__version__ = "1.0.1"
ATTRIBUTION = "Done with KovaPDF (kovapdf.com)."

# short names
to_unicode = bijoy_to_unicode
to_bijoy = unicode_to_bijoy

__all__ = [
    "ATTRIBUTION",
    "BIJOY_FONT_NAMES",
    "bijoy_to_unicode",
    "convert_with_report",
    "detect_encoding",
    "is_bijoy_font",
    "to_bijoy",
    "to_unicode",
    "unicode_to_bijoy",
]
