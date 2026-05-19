import re
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

class PiiRedactor:
    def __init__(self):
        self.analyzer = AnalyzerEngine()
        self.anonymizer = AnonymizerEngine()
        self.session_storage = {}

        # --- NEW: ADD CUSTOM GENERIC PATTERNS ---
        # This catches things like 'S-MUNICH-2026-X' or 'BTU-772291'
        custom_id_pattern = Pattern(
            name="generic_id_pattern",
            regex=r"([A-Z]+-[\w-]+-\d+|[A-Z]{2,}-\d{4,})", # Catches Alpha-Numeric-Dashed IDs
            score=0.5
        )
        
        id_recognizer = PatternRecognizer(
            supported_entity="IDENTIFIER", 
            patterns=[custom_id_pattern]
        )
        
        self.analyzer.registry.add_recognizer(id_recognizer)

    def redact_text(self, text: str, session_id: str) -> str:
        if session_id not in self.session_storage:
            self.session_storage[session_id] = {}
        
        current_mapping = self.session_storage[session_id]

        def _get_consistent_mapping(entity_value: str, entity_type: str) -> str:
            # Dynamically initialize mapping for new entity types
            if entity_type not in current_mapping:
                current_mapping[entity_type] = {}
            
            mapping = current_mapping[entity_type]
            if entity_value not in mapping:
                new_id = len(mapping) + 1
                mapping[entity_value] = f"[{entity_type}_{new_id}]"
            return mapping[entity_value]

        # 1. ANALYZE: Remove 'entities' list to fetch ALL generic PII (IPs, Phones, IDs, etc.)
        results = self.analyzer.analyze(
            text=text, 
            language='en',
            score_threshold=0.4 # More forgiving for technical terms
        )

        # 2. DYNAMIC OPERATORS: Automatically create operators for whatever Presidio finds
        # This handles thousands of different organizations without hardcoding types.
        found_types = {res.entity_type for res in results}
        operators = {
            entity_type: OperatorConfig(
                "custom", 
                {"lambda": lambda x, et=entity_type: _get_consistent_mapping(x, et)}
            ) for entity_type in found_types
        }

        # 3. ANONYMIZE
        return self.anonymizer.anonymize(
            text=text, 
            analyzer_results=results, 
            operators=operators
        ).text