import re

def fix_spaced_text(text):
    # If the text looks like "H e l l o", this joins it into "Hello"
    # It looks for characters followed by a single space repeatedly
    healed = re.sub(r'(?<=\b\w) (?=\w\b)', '', text)
    # Also clean up double spaces that might result
    return re.sub(r' +', ' ', healed)
