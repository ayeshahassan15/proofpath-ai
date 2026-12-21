import numpy as np
import pytest

from app.ml.tfidf import CharTfidf, char_wb_ngrams

LABELS = ["python", "postgresql", "postgres", "machine learning", "c++", "c#", "docker", "sql", "r",
          "data visualization", "pandas", "rest apis", "fastapi", "a b"]


def test_ngrams_match_scikit_learn_analyzer():
    assert char_wb_ngrams("r") == [" r", "r ", " r "]
    sk = pytest.importorskip("sklearn.feature_extraction.text")
    analyzer = sk.TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).build_analyzer()
    for text in ("r", "ab", "c++ dev", "Machine   Learning", "a b c"):
        assert char_wb_ngrams(text) == analyzer(text)


def test_vectors_are_l2_normalised():
    m = CharTfidf().fit_transform(LABELS)
    assert np.allclose(np.linalg.norm(m, axis=1), 1.0)


def test_parity_with_scikit_learn():
    sk = pytest.importorskip("sklearn.feature_extraction.text")
    from sklearn.metrics.pairwise import cosine_similarity

    ref = sk.TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
    a = ref.fit_transform(LABELS)
    mine = CharTfidf()
    b = mine.fit_transform(LABELS)
    queries = ["postgre sql", "machine learnin", "c plus plus", "dockr", "x", "data viz", "fast api"]
    expected = cosine_similarity(ref.transform(queries), a)
    got = mine.transform(queries) @ b.T
    assert np.abs(expected - got).max() < 1e-9
