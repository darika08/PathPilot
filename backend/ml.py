"""Transparent career matching using TF-IDF cosine similarity plus skill overlap.

The corpus is the small, versioned PathPilot career catalog in careers.json. It
is curated for this demo, not a representative labour-market training sample.
Scores are relative fit signals, not probabilities or hiring predictions.
"""
from pathlib import Path
import json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA = json.loads((Path(__file__).parent / "careers.json").read_text(encoding="utf-8"))
DOCS = [" ".join([c["title"], c["category"], c["description"], *c["skills"], *c["interests"]]) for c in DATA]
VECTORIZER = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
MATRIX = VECTORIZER.fit_transform(DOCS)

def rank_careers(skills, interests):
    profile = " ".join([*skills, *interests])
    semantic = cosine_similarity(VECTORIZER.transform([profile]), MATRIX)[0] if profile.strip() else [0] * len(DATA)
    skillset = {s.casefold() for s in skills}
    results = []
    for career, sim in zip(DATA, semantic):
        matched = [s for s in career["skills"] if s.casefold() in skillset]
        missing = [s for s in career["skills"] if s.casefold() not in skillset]
        # Similarity contributes 30%; explicit skill coverage contributes 70%.
        score = round(100 * (0.7 * len(matched) / max(1, len(career["skills"])) + 0.3 * float(sim)))
        results.append({**career, "score": min(score, 100), "matched": matched, "missing": missing})
    return sorted(results, key=lambda x: x["score"], reverse=True)
