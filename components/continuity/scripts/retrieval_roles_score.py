"""Apply the existing paired scorer to saved role selections."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieval_roles import DATA, RULES
from retrieval_sufficiency_score import main

if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA / "results.jsonl", DATA, RULES)
