#!/usr/bin/env python3
"""Pipeline determinístico de cross-check para MAE0552.

Recomputa integralmente as análises de analysis.ipynb a partir dos CSVs em
data/vagalume/, confere paridade com analysis.ipynb e slides/figs/results_summary.json,
valida textos internos das 7 figuras PDF, verifica exemplos didáticos e contas
derivadas, extrai 100% dos tokens numéricos de slides/slides.tex e
relatorio/relatorio.tex, e executa diagnósticos estatísticos/algorítmicos.
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import re
import sys
import unicodedata
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from sklearn.metrics import adjusted_rand_score

SEED = 42
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "vagalume"
NB_PATH = ROOT / "analysis.ipynb"
SUMMARY_PATH = ROOT / "slides" / "figs" / "results_summary.json"
SLIDES_PATH = ROOT / "slides" / "slides.tex"
REPORT_PATH = ROOT / "relatorio" / "relatorio.tex"
SLIDES_FIGS_DIR = ROOT / "slides" / "figs"
REPORT_FIGS_DIR = ROOT / "relatorio" / "figs"

TAG_RE = re.compile(r"\[[^\]]{1,40}\]")
WORD_RE = re.compile(r"[a-zà-öø-ÿ]+")
CHORD_TOKENS = {"am", "dm", "em", "bm", "gm", "cm", "fm"}


def clean_lyric(text: str) -> str:
    text = TAG_RE.sub("", str(text))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def lz_compressibility(text: str) -> tuple[int, float]:
    b = text.encode("utf-8")
    c_len = len(zlib.compress(b, 9))
    return c_len, 1.0 - (c_len / len(b))


def is_repeated_title_spam(row: pd.Series) -> bool:
    title = re.sub(r"\W+", " ", str(row["SName"]).lower()).strip()
    if len(title) < 4:
        return False
    lines = [
        re.sub(r"\W+", " ", ln.lower()).strip()
        for ln in str(row["LyricClean"]).splitlines()
        if ln.strip()
    ]
    if not lines:
        return False
    hits = sum(1 for ln in lines if title in ln)
    return (hits / len(lines)) >= 0.5


def preview_lines(text: str, n: int = 4) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return " / ".join(lines[:n])


def sample_tokens_for_genre(sub_df: pd.DataFrame, target_n: int, seed: int = SEED) -> list[str]:
    shuffled = sub_df.sample(frac=1.0, random_state=seed)
    tokens: list[str] = []
    for lyric in shuffled["LyricClean"]:
        toks = WORD_RE.findall(lyric.lower())
        if not toks:
            continue
        tokens.extend(toks)
        if len(tokens) >= target_n:
            break
    return tokens[:target_n]


def huffman_avg_length(counts: Counter, total: int) -> tuple[float, dict[str, str]]:
    if len(counts) <= 1:
        only = next(iter(counts), "")
        return 0.0, ({only: ""} if only else {})
    heap = [[cnt, [w, ""]] for w, cnt in counts.items()]
    heapq.heapify(heap)
    while len(heap) > 1:
        lo = heapq.heappop(heap)
        hi = heapq.heappop(heap)
        for pair in lo[1:]:
            pair[1] = "0" + pair[1]
        for pair in hi[1:]:
            pair[1] = "1" + pair[1]
        heapq.heappush(heap, [lo[0] + hi[0]] + lo[1:] + hi[1:])
    codes = {w: code for w, code in heap[0][1:]}
    avg_len = sum((counts[w] / total) * len(codes[w]) for w in counts)
    return avg_len, codes


def c_size(b: bytes) -> int:
    return len(zlib.compress(b, 9))


# ---------------------------------------------------------------------------
# Estágio 1.1: Recomputação ponta a ponta a partir dos CSVs
# ---------------------------------------------------------------------------

def recompute_from_csv() -> tuple[dict[str, Any], dict[str, Any]]:
    artists_raw = pd.read_csv(DATA_DIR / "artists-data.csv")
    lyrics_raw = pd.read_csv(DATA_DIR / "lyrics-data.csv")

    n_artists_raw = len(artists_raw)
    n_lyrics_raw = len(lyrics_raw)

    artists_null_link_artist = int(artists_raw[["Link", "Artist"]].isna().any(axis=1).sum())
    artists_null_genres = int(artists_raw["Genres"].isna().sum())
    artists_dup_link = int(artists_raw["Link"].dropna().duplicated().sum())

    lyrics_null_alink_lyric = int(lyrics_raw[["ALink", "Lyric"]].isna().any(axis=1).sum())
    lyrics_dup_slink = int(lyrics_raw["SLink"].dropna().duplicated().sum())
    lang_counts = lyrics_raw["language"].value_counts(dropna=False).to_dict()

    artists = (
        artists_raw
        .dropna(subset=["Link", "Artist", "Genres"])
        .drop_duplicates(subset=["Link"])
        .copy()
    )
    artists["PrimaryGenre"] = artists["Genres"].astype(str).str.split(";").str[0].str.strip()

    lyrics_valid = lyrics_raw.dropna(subset=["ALink", "Lyric", "SLink"]).copy()
    lyrics_dup_slink_removed = int(lyrics_valid["SLink"].duplicated().sum())
    lyrics_dedup = lyrics_valid.drop_duplicates(subset=["SLink"]).copy()
    n_after_null_dedup = len(lyrics_dedup)

    lyrics_pt = lyrics_dedup[lyrics_dedup["language"] == "pt"].copy()
    n_after_pt = len(lyrics_pt)

    df = lyrics_pt.merge(
        artists[["Link", "Artist", "Genres", "PrimaryGenre", "Songs", "Popularity"]],
        left_on="ALink",
        right_on="Link",
        how="inner",
    )
    n_after_join = len(df)
    n_artists_join = int(df["Artist"].nunique())

    df["LyricClean"] = df["Lyric"].map(clean_lyric)
    df["word_count"] = df["LyricClean"].str.split().str.len()
    df["char_count"] = df["LyricClean"].str.len()
    df["byte_len"] = df["LyricClean"].map(lambda s: len(s.encode("utf-8")))

    df_clean = df[(df["word_count"] >= 30) & (df["char_count"] >= 150)].copy()
    n_final = len(df_clean)
    n_artists_final = int(df_clean["Artist"].nunique())

    funnel = [
        {"etapa": "Faixas brutas (lyrics-data.csv)", "musicas": int(n_lyrics_raw), "artistas": int(n_artists_raw)},
        {"etapa": "Após remover nulos e duplicatas de SLink", "musicas": int(n_after_null_dedup), "artistas": int(len(artists))},
        {"etapa": "Filtro de idioma (language == 'pt')", "musicas": int(n_after_pt), "artistas": None},
        {"etapa": "Inner join com artistas (ALink == Link)", "musicas": int(n_after_join), "artistas": n_artists_join},
        {"etapa": "Filtro mínimo (>= 30 palavras e >= 150 chars)", "musicas": int(n_final), "artistas": n_artists_final},
    ]
    top_genres_counts = df_clean["PrimaryGenre"].value_counts()

    summary: dict[str, Any] = {}
    summary["audit"] = {
        "artists_raw": int(n_artists_raw),
        "lyrics_raw": int(n_lyrics_raw),
        "artists_null_link_artist": artists_null_link_artist,
        "artists_null_genres": artists_null_genres,
        "lyrics_null_alink_lyric": lyrics_null_alink_lyric,
        "lyrics_dup_slink": lyrics_dup_slink,
        "lyrics_dup_slink_removed": lyrics_dup_slink_removed,
        "pt_before_dedup": int((lyrics_raw["language"] == "pt").sum()),
        "en_raw": int((lyrics_raw["language"] == "en").sum()),
        "pt_after_dedup": int(n_after_pt),
        "after_join_songs": int(n_after_join),
        "after_join_artists": n_artists_join,
        "final_songs": int(n_final),
        "final_artists": n_artists_final,
        "removed_short_songs": int(n_after_join - n_final),
        "unique_primary_genres": int(df_clean["PrimaryGenre"].nunique()),
    }
    summary["funnel"] = funnel
    summary["top_genres_counts"] = {k: int(v) for k, v in top_genres_counts.head(15).items()}

    # --- P1 ---
    comp_res = df_clean["LyricClean"].map(lz_compressibility)
    df_clean["c_bytes"] = comp_res.map(lambda t: t[0])
    df_clean["Rc"] = comp_res.map(lambda t: t[1])
    df_clean["Rc_pct"] = df_clean["Rc"] * 100.0

    top13_genres = df_clean["PrimaryGenre"].value_counts().head(13).index.tolist()
    df_top = df_clean[df_clean["PrimaryGenre"].isin(top13_genres)].copy()

    genre_stats = (
        df_top.groupby("PrimaryGenre")["Rc_pct"]
        .agg(
            n="count",
            median="median",
            mean="mean",
            q25=lambda s: np.percentile(s, 25),
            q75=lambda s: np.percentile(s, 75),
        )
        .sort_values("median", ascending=True)
    )
    order = genre_stats.index.tolist()
    data_by_genre = [df_top.loc[df_top["PrimaryGenre"] == g, "Rc_pct"].values for g in order]
    kw_global_stat, kw_global_p = stats.kruskal(*data_by_genre)

    df_ctrl = df_top[(df_top["word_count"] >= 100) & (df_top["word_count"] <= 250)].copy()
    ctrl_groups = [df_ctrl.loc[df_ctrl["PrimaryGenre"] == g, "Rc_pct"].values for g in order]
    kw_ctrl_stat, kw_ctrl_p = stats.kruskal(*ctrl_groups)
    ctrl_medians = df_ctrl.groupby("PrimaryGenre")["Rc_pct"].median().sort_values(ascending=False)

    profane_pat = re.compile(r"(?:puta|caralho|porra|foder|foda|buceta|cu\b|piranha|bunda|raba|sentar|senta)", re.I)
    cands_high = df_clean[
        (df_clean["word_count"] >= 80)
        & (df_clean["word_count"] <= 450)
        & (df_clean["PrimaryGenre"] == "MPB")
    ].sort_values("Rc_pct", ascending=False)
    clean_high = cands_high[
        (~cands_high["LyricClean"].str.contains(profane_pat))
        & (~cands_high.apply(is_repeated_title_spam, axis=1))
    ]
    ex_high = clean_high.iloc[0]

    cands_low = df_clean[
        (df_clean["word_count"] >= 100)
        & (df_clean["word_count"] <= 350)
        & (df_clean["PrimaryGenre"].isin(["MPB", "Rap", "Rock", "Pop/Rock"]))
    ].sort_values("Rc_pct", ascending=True)
    clean_low = cands_low[~cands_low["LyricClean"].str.contains(profane_pat)]
    ex_low = clean_low.iloc[0]

    summary["q1"] = {
        "genre_stats": genre_stats.sort_values("median", ascending=False).round(2).to_dict("index"),
        "kw_global_H": float(kw_global_stat),
        "kw_global_p": float(kw_global_p),
        "kw_ctrl_n": int(len(df_ctrl)),
        "kw_ctrl_H": float(kw_ctrl_stat),
        "kw_ctrl_p": float(kw_ctrl_p),
        "ctrl_medians": {k: round(float(v), 2) for k, v in ctrl_medians.items()},
        "extreme_high": {
            "artist": str(ex_high["Artist"]),
            "song": str(ex_high["SName"]),
            "genre": str(ex_high["PrimaryGenre"]),
            "words": int(ex_high["word_count"]),
            "orig_bytes": int(ex_high["byte_len"]),
            "zlib_bytes": int(ex_high["c_bytes"]),
            "rc_pct": round(float(ex_high["Rc_pct"]), 1),
            "snippet": preview_lines(ex_high["LyricClean"], 4),
        },
        "extreme_low": {
            "artist": str(ex_low["Artist"]),
            "song": str(ex_low["SName"]),
            "genre": str(ex_low["PrimaryGenre"]),
            "words": int(ex_low["word_count"]),
            "orig_bytes": int(ex_low["byte_len"]),
            "zlib_bytes": int(ex_low["c_bytes"]),
            "rc_pct": round(float(ex_low["Rc_pct"]), 1),
            "snippet": preview_lines(ex_low["LyricClean"], 4),
        },
    }

    # --- P2 ---
    mpb70_artists = [
        "Chico Buarque", "Caetano Veloso", "Gilberto Gil", "Elis Regina", "Gal Costa",
        "Milton Nascimento", "Maria Bethânia", "Belchior", "Jorge Ben Jor", "Raul Seixas",
    ]
    atual_artists = [
        "Anitta", "Ludmilla", "Pabllo Vittar", "Luísa Sonza",
        "Marília Mendonça", "Gusttavo Lima", "Henrique e Juliano", "Luan Santana",
    ]
    label_70s = "Clássicos Anos 70 (MPB/Rock/Samba)"
    label_atual = "Pop / Funk / Sertanejo Atual"

    df_mpb70 = df_clean[df_clean["Artist"].isin(mpb70_artists)].copy()
    df_mpb70["Geracao"] = label_70s
    df_atual = df_clean[df_clean["Artist"].isin(atual_artists)].copy()
    df_atual["Geracao"] = label_atual
    df_gen = pd.concat([df_mpb70, df_atual], ignore_index=True)

    med_mpb = float(df_mpb70["Rc_pct"].median())
    med_atual = float(df_atual["Rc_pct"].median())
    mean_mpb = float(df_mpb70["Rc_pct"].mean())
    mean_atual = float(df_atual["Rc_pct"].mean())
    diff_pp = med_atual - med_mpb
    diff_rel_pct = ((med_atual - med_mpb) / med_mpb) * 100.0
    u_stat, p_mw = stats.mannwhitneyu(df_atual["Rc_pct"], df_mpb70["Rc_pct"], alternative="two-sided")

    df_gen_ctrl = df_gen[(df_gen["word_count"] >= 100) & (df_gen["word_count"] <= 250)]
    med_mpb_ctrl = float(df_gen_ctrl.loc[df_gen_ctrl["Geracao"] == label_70s, "Rc_pct"].median())
    med_atual_ctrl = float(df_gen_ctrl.loc[df_gen_ctrl["Geracao"] == label_atual, "Rc_pct"].median())
    _, p_mw_ctrl = stats.mannwhitneyu(
        df_gen_ctrl.loc[df_gen_ctrl["Geracao"] == label_atual, "Rc_pct"],
        df_gen_ctrl.loc[df_gen_ctrl["Geracao"] == label_70s, "Rc_pct"],
        alternative="two-sided",
    )

    art_meds_70 = df_mpb70.groupby("Artist")["Rc_pct"].median()
    art_meds_atual = df_atual.groupby("Artist")["Rc_pct"].median()
    _, p_mw_artist = stats.mannwhitneyu(art_meds_atual, art_meds_70, alternative="two-sided")

    pop_funk_artists = ["Anitta", "Ludmilla", "Pabllo Vittar", "Luísa Sonza"]
    sertanejo_atual_artists = ["Marília Mendonça", "Gusttavo Lima", "Henrique e Juliano", "Luan Santana"]
    art_meds_pf = art_meds_atual.loc[pop_funk_artists]
    art_meds_sert = art_meds_atual.loc[sertanejo_atual_artists]
    u_pf, p_mw_pf = stats.mannwhitneyu(art_meds_pf, art_meds_70, alternative="two-sided")
    u_sert, p_mw_sert = stats.mannwhitneyu(art_meds_sert, art_meds_70, alternative="two-sided")

    artist_stats = (
        df_gen.groupby(["Artist", "Geracao"])["Rc_pct"]
        .agg(
            n="count",
            median="median",
            q25=lambda s: np.percentile(s, 25),
            q75=lambda s: np.percentile(s, 75),
        )
        .reset_index()
        .sort_values("median", ascending=True)
    )

    summary["q2"] = {
        "mpb70_n": int(len(df_mpb70)),
        "atual_n": int(len(df_atual)),
        "mpb70_median": round(med_mpb, 2),
        "atual_median": round(med_atual, 2),
        "mpb70_mean": round(mean_mpb, 2),
        "atual_mean": round(mean_atual, 2),
        "diff_pp": round(diff_pp, 2),
        "diff_rel_pct": round(diff_rel_pct, 1),
        "mw_u": float(u_stat),
        "mw_p": float(p_mw),
        "ctrl_mpb70_median": round(med_mpb_ctrl, 2),
        "ctrl_atual_median": round(med_atual_ctrl, 2),
        "ctrl_mw_p": float(p_mw_ctrl),
        "artist_level_70s_median": round(float(art_meds_70.median()), 2),
        "artist_level_atual_median": round(float(art_meds_atual.median()), 2),
        "artist_level_mw_p": float(p_mw_artist),
        "artist_level_pop_funk_median": round(float(art_meds_pf.median()), 2),
        "artist_level_pop_funk_mw_u": float(u_pf),
        "artist_level_pop_funk_mw_p": float(p_mw_pf),
        "artist_level_sertanejo_median": round(float(art_meds_sert.median()), 2),
        "artist_level_sertanejo_mw_u": float(u_sert),
        "artist_level_sertanejo_mw_p": float(p_mw_sert),
        "artists_ranking": [
            {
                "artist": r.Artist,
                "generation": r.Geracao,
                "n": int(r.n),
                "median": round(float(r.median), 2),
                "q25": round(float(r.q25), 2),
                "q75": round(float(r.q75), 2),
            }
            for r in artist_stats.sort_values("median", ascending=False).itertuples()
        ],
    }

    # --- P3 ---
    kl_genres = ["MPB", "Rap", "Rock", "Samba", "Sertanejo", "Romântico", "Gospel/Religioso", "Funk Carioca"]
    n_tokens = 200_000
    genre_tokens: dict[str, list[str]] = {}
    genre_counters: dict[str, Counter] = {}
    genre_txt_samples: dict[str, str] = {}
    genre_huff_codes: dict[str, dict[str, str]] = {}
    bits_rows = []

    for i, g in enumerate(kl_genres):
        sub = df_clean[df_clean["PrimaryGenre"] == g]
        toks = sample_tokens_for_genre(sub, n_tokens, seed=SEED + i)
        assert len(toks) == n_tokens
        genre_tokens[g] = toks
        cnt = Counter(toks)
        genre_counters[g] = cnt

        probs = np.array(list(cnt.values()), dtype=np.float64) / n_tokens
        h_val = float(-np.sum(probs * np.log2(probs)))
        l_huff, codes_w = huffman_avg_length(cnt, n_tokens)
        genre_huff_codes[g] = codes_w

        txt_sample = " ".join(toks)
        genre_txt_samples[g] = txt_sample
        ch_cnt = Counter(txt_sample)
        n_chars = len(txt_sample)
        p_ch = np.array(list(ch_cnt.values()), dtype=np.float64) / n_chars
        h_char = float(-np.sum(p_ch * np.log2(p_ch)))
        l_huff_char, _ = huffman_avg_length(ch_cnt, n_chars)

        char_bigrams = Counter(zip(txt_sample[:-1], txt_sample[1:]))
        p_ch_bi = np.array(list(char_bigrams.values()), dtype=np.float64) / (n_chars - 1)
        h_char_joint = float(-np.sum(p_ch_bi * np.log2(p_ch_bi)))
        h_char_cond = h_char_joint - h_char

        sample_bytes = txt_sample.encode("utf-8")
        zlib_b_c = float(8.0 * len(zlib.compress(sample_bytes, 9)) / n_chars)
        zlib_b_w = float(8.0 * len(zlib.compress(sample_bytes, 9)) / n_tokens)

        bits_rows.append({
            "Genero": g,
            "Vocab_Unico": len(cnt),
            "H_Shannon": h_val,
            "Huffman_L": l_huff,
            "H_char": h_char,
            "Huffman_char": l_huff_char,
            "H_char_cond_1": h_char_cond,
            "zlib_bits_char": zlib_b_c,
            "zlib_bits_palavra": zlib_b_w,
            "Gap_Huffman_H": l_huff - h_val,
        })

    bits_df = pd.DataFrame(bits_rows).sort_values("H_Shannon", ascending=False).reset_index(drop=True)

    union_vocab = sorted(set().union(*(cnt.keys() for cnt in genre_counters.values())))
    v_size = len(union_vocab)
    alpha = 1e-4
    word_to_idx = {w: idx for idx, w in enumerate(union_vocab)}

    p_mat = np.zeros((len(kl_genres), v_size), dtype=np.float64)
    for i, g in enumerate(kl_genres):
        vec = np.full(v_size, alpha, dtype=np.float64)
        for word, c in genre_counters[g].items():
            vec[word_to_idx[word]] += c
        p_mat[i] = vec / vec.sum()

    kl_order = bits_df["Genero"].tolist()
    order_idx = [kl_genres.index(g) for g in kl_order]
    p_ord = p_mat[order_idx]

    k_len = len(kl_order)
    kl_matrix = np.zeros((k_len, k_len), dtype=np.float64)
    for i in range(k_len):
        for j in range(k_len):
            kl_matrix[i, j] = float(np.sum(p_ord[i] * np.log2(p_ord[i] / p_ord[j])))
    kl_df = pd.DataFrame(kl_matrix, index=kl_order, columns=kl_order)

    pairs_check = [("Funk Carioca", "MPB"), ("Rap", "Funk Carioca"), ("Gospel/Religioso", "MPB")]
    asym_pairs = []
    for g1, g2 in pairs_check:
        d12 = float(kl_df.loc[g1, g2])
        d21 = float(kl_df.loc[g2, g1])
        asym_pairs.append({"p": g1, "q": g2, "D_p_q": round(d12, 3), "D_q_p": round(d21, 3), "diff": round(abs(d12 - d21), 3)})

    best_pair = None
    best_diff = -1.0
    for i in range(k_len):
        for j in range(i + 1, k_len):
            diff = abs(kl_matrix[i, j] - kl_matrix[j, i])
            if diff > best_diff:
                best_diff = diff
                best_pair = (kl_order[i], kl_order[j], float(kl_matrix[i, j]), float(kl_matrix[j, i]))

    i_mpb = kl_order.index("MPB")
    i_funk = kl_order.index("Funk Carioca")
    contrib_mpb_in_funk = p_ord[i_mpb] * np.log2(p_ord[i_mpb] / p_ord[i_funk])
    contrib_funk_in_mpb = p_ord[i_funk] * np.log2(p_ord[i_funk] / p_ord[i_mpb])

    def top_distinctive_words(contrib: np.ndarray, p_src: np.ndarray, p_ref: np.ndarray, min_len: int = 3, min_ratio: float = 3.0, top_k: int = 8):
        out = []
        for idx in np.argsort(contrib)[::-1]:
            w = union_vocab[idx]
            if w in CHORD_TOKENS or len(w) < min_len:
                continue
            if (p_src[idx] / p_ref[idx]) < min_ratio:
                continue
            out.append([w, round(float(contrib[idx]), 4)])
            if len(out) >= top_k:
                break
        return out

    top_mpb_words = top_distinctive_words(contrib_mpb_in_funk, p_ord[i_mpb], p_ord[i_funk], min_len=3, min_ratio=3.0)
    top_funk_words = top_distinctive_words(contrib_funk_in_mpb, p_ord[i_funk], p_ord[i_mpb], min_len=2, min_ratio=3.0)

    alpha_alt = 1.0
    p_mat_a1 = np.zeros((len(kl_genres), v_size), dtype=np.float64)
    for i, g in enumerate(kl_genres):
        vec_a1 = np.full(v_size, alpha_alt, dtype=np.float64)
        for word, c in genre_counters[g].items():
            vec_a1[word_to_idx[word]] += c
        p_mat_a1[i] = vec_a1 / vec_a1.sum()
    p_ord_a1 = p_mat_a1[order_idx]
    kl_matrix_a1 = np.zeros((k_len, k_len), dtype=np.float64)
    for i in range(k_len):
        for j in range(k_len):
            kl_matrix_a1[i, j] = float(np.sum(p_ord_a1[i] * np.log2(p_ord_a1[i] / p_ord_a1[j])))
    kl_df_a1 = pd.DataFrame(kl_matrix_a1, index=kl_order, columns=kl_order)

    split_half_records = []
    split_half_counters: dict[str, tuple[Counter, Counter]] = {}
    for idx_g, g in enumerate(kl_order):
        sub_sh = df_clean[df_clean["PrimaryGenre"] == g].sample(frac=1.0, random_state=SEED + 100 + idx_g)
        h1_lyrics = sub_sh.iloc[::2]["LyricClean"].tolist()
        h2_lyrics = sub_sh.iloc[1::2]["LyricClean"].tolist()
        toks_h1 = [w for lyr in h1_lyrics for w in WORD_RE.findall(lyr.lower())]
        toks_h2 = [w for lyr in h2_lyrics for w in WORD_RE.findall(lyr.lower())]
        n_sh = min(n_tokens, len(toks_h1), len(toks_h2))
        c1 = Counter(toks_h1[:n_sh])
        c2 = Counter(toks_h2[:n_sh])
        split_half_counters[g] = (c1, c2)
        v_sh = sorted(set(c1.keys()) | set(c2.keys()))
        v_sh_len = len(v_sh)
        w2i_sh = {w: k for k, w in enumerate(v_sh)}
        p1 = np.full(v_sh_len, alpha, dtype=np.float64)
        p2 = np.full(v_sh_len, alpha, dtype=np.float64)
        for w, c in c1.items():
            p1[w2i_sh[w]] += c
        for w, c in c2.items():
            p2[w2i_sh[w]] += c
        p1 /= p1.sum()
        p2 /= p2.sum()
        d_12 = float(np.sum(p1 * np.log2(p1 / p2)))
        d_21 = float(np.sum(p2 * np.log2(p2 / p1)))
        split_half_records.append({
            "genre": g,
            "n_tokens_half": int(n_sh),
            "d_12": round(d_12, 3),
            "d_21": round(d_21, 3),
            "mean": round(0.5 * (d_12 + d_21), 3),
        })

    split_half_vals = [r["d_12"] for r in split_half_records] + [r["d_21"] for r in split_half_records]

    summary["q3"] = {
        "n_tokens_per_genre": n_tokens,
        "union_vocab_size": v_size,
        "alpha": alpha,
        "bits_table": bits_df.round(3).to_dict("records"),
        "kl_matrix": kl_df.round(3).to_dict("index"),
        "asym_checks": asym_pairs,
        "max_asym_pair": {
            "g1": best_pair[0], "g2": best_pair[1],
            "d_12": round(best_pair[2], 3), "d_21": round(best_pair[3], 3),
        },
        "top_mpb_words_vs_funk": top_mpb_words,
        "top_funk_words_vs_mpb": top_funk_words,
        "alpha_alt": alpha_alt,
        "kl_matrix_alpha1": kl_df_a1.round(3).to_dict("index"),
        "kl_alpha1_pairs": {
            "funk_mpb": round(float(kl_df_a1.loc["Funk Carioca", "MPB"]), 3),
            "mpb_funk": round(float(kl_df_a1.loc["MPB", "Funk Carioca"]), 3),
            "rap_gospel": round(float(kl_df_a1.loc["Rap", "Gospel/Religioso"]), 3),
            "gospel_rap": round(float(kl_df_a1.loc["Gospel/Religioso", "Rap"]), 3),
        },
        "split_half_kl": {
            "records": split_half_records,
            "min_bits": round(float(min(split_half_vals)), 3),
            "max_bits": round(float(max(split_half_vals)), 3),
        },
    }

    # --- P4 ---
    ncd_genres = ["MPB", "Funk Carioca", "Gospel/Religioso", "Sertanejo", "Rap"]
    bytes_per_artist = 15_000
    selected_artists: list[tuple[str, str]] = []
    for g in ncd_genres:
        sub = df_clean[df_clean["PrimaryGenre"] == g]
        art_summary = (
            sub.groupby("Artist")
            .agg(n_songs=("SLink", "count"), total_bytes=("byte_len", "sum"), pop=("Popularity", "max"))
            .reset_index()
        )
        art_summary = art_summary[art_summary["total_bytes"] >= 25_000].sort_values(["n_songs", "pop"], ascending=False)
        for a in art_summary.head(4)["Artist"].tolist():
            selected_artists.append((a, g))

    artist_blocks: list[bytes] = []
    for idx, (artist, _) in enumerate(selected_artists):
        sub = df_clean[df_clean["Artist"] == artist].sample(frac=1.0, random_state=SEED + idx)
        joined = "\n\n".join(sub["LyricClean"].tolist()).encode("utf-8")
        block = joined[:bytes_per_artist]
        assert len(block) == bytes_per_artist
        artist_blocks.append(block)

    n_art = len(selected_artists)
    c_single = [c_size(b) for b in artist_blocks]
    ncd_mat = np.zeros((n_art, n_art), dtype=np.float64)
    for i in range(n_art):
        for j in range(i + 1, n_art):
            c_xy = c_size(artist_blocks[i] + artist_blocks[j])
            c_yx = c_size(artist_blocks[j] + artist_blocks[i])
            val = (min(c_xy, c_yx) - min(c_single[i], c_single[j])) / max(c_single[i], c_single[j])
            ncd_mat[i, j] = ncd_mat[j, i] = val

    z_mat = linkage(squareform(ncd_mat), method="average")
    pred_clusters = fcluster(z_mat, t=5, criterion="maxclust")
    true_labels = [g for _, g in selected_artists]
    ari = float(adjusted_rand_score(true_labels, pred_clusters))

    cluster_df = pd.DataFrame({
        "Artist": [a for a, _ in selected_artists],
        "Genre": true_labels,
        "Cluster": [int(c) for c in pred_clusters],
    })
    purity = float(
        cluster_df.groupby("Cluster")["Genre"]
        .apply(lambda s: s.value_counts().iloc[0])
        .sum() / len(cluster_df)
    )

    cluster_sizes = cluster_df["Cluster"].value_counts().tolist()
    true_codes = pd.Categorical(true_labels).codes
    perm_rng = np.random.default_rng(SEED)
    perm_purities = []
    for _ in range(20_000):
        perm = perm_rng.permutation(true_codes)
        pos = 0
        hits = 0
        for sz in cluster_sizes:
            hits += int(np.bincount(perm[pos:pos + sz]).max())
            pos += sz
        perm_purities.append(hits / len(true_codes))
    chance_purity = float(np.mean(perm_purities))
    cut_threshold = float(0.5 * (z_mat[-5, 2] + z_mat[-4, 2]))

    ncd_seeds = [SEED, SEED + 100, SEED + 200, SEED + 300, SEED + 400]
    draw_runs = []
    ncd_mats_all = {}
    z_mats_all = {}
    blocks_all = {}
    for s_seed in ncd_seeds:
        if s_seed == SEED:
            mat_s = ncd_mat
            z_s = z_mat
            ari_s = ari
            blocks_s = artist_blocks
        else:
            blocks_s = []
            for idx_a, (artist, _) in enumerate(selected_artists):
                sub_a = df_clean[df_clean["Artist"] == artist].sample(frac=1.0, random_state=s_seed + idx_a)
                joined_a = "\n\n".join(sub_a["LyricClean"].tolist()).encode("utf-8")
                block_a = joined_a[:bytes_per_artist]
                assert len(block_a) == bytes_per_artist
                blocks_s.append(block_a)
            cs_s = [c_size(b) for b in blocks_s]
            mat_s = np.zeros((n_art, n_art), dtype=np.float64)
            for i in range(n_art):
                for j in range(i + 1, n_art):
                    c_min_c = min(c_size(blocks_s[i] + blocks_s[j]), c_size(blocks_s[j] + blocks_s[i]))
                    v_ij = (c_min_c - min(cs_s[i], cs_s[j])) / max(cs_s[i], cs_s[j])
                    mat_s[i, j] = mat_s[j, i] = v_ij
            z_s = linkage(squareform(mat_s), method="average")
            pred_s = fcluster(z_s, t=5, criterion="maxclust")
            ari_s = float(adjusted_rand_score(true_labels, pred_s))
        ncd_mats_all[s_seed] = mat_s
        z_mats_all[s_seed] = z_s
        blocks_all[s_seed] = blocks_s

        mat_diag = mat_s.copy()
        np.fill_diagonal(mat_diag, np.inf)
        nn_idx = np.argmin(mat_diag, axis=1)
        nn_hits = sum(1 for i_a, j_nn in enumerate(nn_idx) if true_labels[i_a] == true_labels[j_nn])
        nn_acc_pct = 100.0 * nn_hits / n_art
        draw_runs.append({"seed": int(s_seed), "ari": round(ari_s, 3), "nn1_acc_pct": round(nn_acc_pct, 1)})

    aris_5 = [r["ari"] for r in draw_runs]
    nn1_5 = [r["nn1_acc_pct"] for r in draw_runs]
    nn1_chance_pct = round(100.0 * 3.0 / (n_art - 1), 1)

    summary["q4"] = {
        "bytes_per_artist": bytes_per_artist,
        "artists": [{"artist": a, "genre": g} for a, g in selected_artists],
        "ari": round(ari, 3),
        "purity_pct": round(purity * 100.0, 1),
        "chance_purity_pct": round(chance_purity * 100.0, 1),
        "ncd_min": round(float(ncd_mat[np.triu_indices(n_art, 1)].min()), 3),
        "ncd_max": round(float(ncd_mat[np.triu_indices(n_art, 1)].max()), 3),
        "cut_threshold": round(cut_threshold, 3),
        "clusters": cluster_df.sort_values(["Cluster", "Genre"]).to_dict("records"),
        "sensitivity_5_draws": {
            "runs": draw_runs,
            "ari_min": round(float(min(aris_5)), 3),
            "ari_max": round(float(max(aris_5)), 3),
            "nn1_min_pct": round(float(min(nn1_5)), 1),
            "nn1_max_pct": round(float(max(nn1_5)), 1),
            "nn1_chance_pct": nn1_chance_pct,
        },
    }

    internals = {
        "artists_raw": artists_raw,
        "lyrics_raw": lyrics_raw,
        "artists": artists,
        "lyrics_valid": lyrics_valid,
        "lyrics_dedup": lyrics_dedup,
        "lyrics_pt": lyrics_pt,
        "df": df,
        "df_clean": df_clean,
        "df_top": df_top,
        "df_ctrl": df_ctrl,
        "lang_counts": {str(k): int(v) for k, v in lang_counts.items()},
        "top_genres_all": top_genres_counts,
        "genre_stats": genre_stats,
        "ctrl_medians": ctrl_medians,
        "artist_stats": artist_stats,
        "kw_global_stat": float(kw_global_stat),
        "kw_ctrl_stat": float(kw_ctrl_stat),
        "med_mpb": med_mpb,
        "med_atual": med_atual,
        "diff_pp_exact": diff_pp,
        "diff_rel_exact": diff_rel_pct,
        "p_mw_pf": float(p_mw_pf),
        "p_mw_sert": float(p_mw_sert),
        "mpb70_artists": mpb70_artists,
        "atual_artists": atual_artists,
        "pop_funk_artists": pop_funk_artists,
        "sertanejo_atual_artists": sertanejo_atual_artists,
        "genre_tokens": genre_tokens,
        "genre_counters": genre_counters,
        "genre_txt_samples": genre_txt_samples,
        "genre_huff_codes": genre_huff_codes,
        "bits_df": bits_df,
        "kl_df": kl_df,
        "kl_df_a1": kl_df_a1,
        "union_vocab": union_vocab,
        "split_half_counters": split_half_counters,
        "selected_artists": selected_artists,
        "z_mat": z_mat,
        "pred_clusters": pred_clusters,
        "cut_threshold_exact": cut_threshold,
        "ncd_mats_all": ncd_mats_all,
        "blocks_all": blocks_all,
    }
    return summary, internals


def diff_nested(a: Any, b: Any, path: str = "") -> list[str]:
    diffs: list[str] = []
    if type(a) != type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        diffs.append(f"{path}: type {type(a).__name__} != {type(b).__name__}")
        return diffs
    if isinstance(a, dict):
        keys_a, keys_b = set(a.keys()), set(b.keys())
        for k in sorted(keys_a - keys_b):
            diffs.append(f"{path}.{k}: missing in target")
        for k in sorted(keys_b - keys_a):
            diffs.append(f"{path}.{k}: extra in target")
        for k in sorted(keys_a & keys_b):
            diffs.extend(diff_nested(a[k], b[k], f"{path}.{k}" if path else str(k)))
    elif isinstance(a, list):
        if len(a) != len(b):
            diffs.append(f"{path}: len {len(a)} != {len(b)}")
        else:
            for idx, (va, vb) in enumerate(zip(a, b)):
                diffs.extend(diff_nested(va, vb, f"{path}[{idx}]"))
    elif isinstance(a, float) or isinstance(b, float):
        if not math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9):
            diffs.append(f"{path}: {a} != {b}")
    else:
        if a != b:
            diffs.append(f"{path}: {a!r} != {b!r}")
    return diffs


def check_notebook_outputs(recomputed: dict[str, Any]) -> list[str]:
    nb = json.loads(NB_PATH.read_text(encoding="utf-8"))
    cell_texts: dict[int, str] = {}
    for idx, cell in enumerate(nb["cells"]):
        if cell["cell_type"] != "code":
            continue
        chunks = []
        for out in cell.get("outputs", []):
            if out.get("output_type") == "stream":
                chunks.append("".join(out.get("text", [])))
            elif out.get("output_type") == "display_data" and "text/plain" in out.get("data", {}):
                chunks.append("".join(out["data"]["text/plain"]))
        cell_texts[idx] = "\n".join(chunks)

    issues: list[str] = []
    checks = [
        (3, ["4,168 linhas", "379,931 linhas", "pt=157,393, en=191,814, es=9,917", "156210", "2348.0", "Gospel/Religioso    31030"]),
        (5, ["H=4774.1", "n=76,553", "H=1904.5", "Caetano Veloso - Parabéns (MPB)", "Rc=90.7%", "Lô Borges - Ela (MPB)", "Rc=32.6%"]),
        (7, ["n=3,422", "mediana=46.87%", "n=1,207", "mediana=56.23%", "+9.37 p.p.", "+20.0%", "2,765,320", "7.28e-69", "49.13% vs Atual=55.75%", "46.49% vs 64.16% (p=0.0266)", "67.93% vs 46.49% (U=40.0, p=0.0020)", "49.37% vs 46.49% (U=25.0, p=0.5395)"]),
        (9, ["44,603", "D(Funk Carioca || MPB) = 2.196 vs D(MPB || Funk Carioca) = 1.958", "2.766573931201988", "0.637 vs D(MPB || Funk Carioca) = 0.516", "0.647 vs D(Gospel/Religioso || Rap) = 0.660", "[0.572, 0.981]"]),
        (11, ["ARI = 0.377 | Pureza = 65.0% (acaso por permutação = 42.9%)", "ARI (5 sorteios): [0.044, 0.377] | 1-NN: [65.0%, 85.0%] (acaso = 15.8%)"]),
    ]
    for cell_idx, needles in checks:
        txt = cell_texts.get(cell_idx, "")
        for nd in needles:
            if nd not in txt:
                issues.append(f"Cell {cell_idx} output missing expected snippet: {nd!r}")
    return issues


# ---------------------------------------------------------------------------
# Estágio 1.2: Verificação das 7 figuras PDF
# ---------------------------------------------------------------------------

def extract_pdf_bt_texts(pdf_path: Path) -> list[str]:
    data = pdf_path.read_bytes()
    streams = re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S)
    str_re = re.compile(r"\((?:\\.|[^\\()])*\)")
    out: list[str] = []
    for s in streams:
        try:
            dec = zlib.decompress(s).decode("latin1", errors="ignore")
        except Exception:
            continue
        for blk in re.findall(r"BT\b(.*?)\bET", dec, re.S):
            parts = []
            for m in str_re.finditer(blk):
                raw = m.group(0)[1:-1]
                raw = raw.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
                parts.append(raw)
            txt = "".join(parts).strip()
            if txt:
                out.append(txt)
    return out


def check_figures(summary: dict[str, Any], internals: dict[str, Any]) -> dict[str, Any]:
    sha_checks = {}
    for name in ("fig2_comp_vs_tamanho.pdf", "fig4_artistas_geracoes.pdf", "fig6_kl_heatmap.pdf", "fig7_ncd_dendrograma.pdf"):
        h1 = hashlib.sha256((SLIDES_FIGS_DIR / name).read_bytes()).hexdigest()
        h2 = hashlib.sha256((REPORT_FIGS_DIR / name).read_bytes()).hexdigest()
        sha_checks[name] = {"slides_sha256": h1, "report_sha256": h2, "identical": h1 == h2}

    fig_issues: list[str] = []
    fig_details: dict[str, Any] = {}

    # fig1
    t1 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig1_comp_genero.pdf")
    j1 = "\n".join(t1)
    for g, st in internals["genre_stats"].iterrows():
        n_fmt = f"{int(st['n']):,}".replace(",", ".")
        if f"{g} (n={n_fmt})" not in j1:
            fig_issues.append(f"fig1 missing label {g} (n={n_fmt})")
        if f"{st['median']:.1f}%" not in j1:
            fig_issues.append(f"fig1 missing median {st['median']:.1f}% for {g}")
    fig_details["fig1"] = {"bt_blocks": len(t1)}

    # fig2
    t2 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig2_comp_vs_tamanho.pdf")
    j2 = "\n".join(t2)
    for g in ("Pop", "Funk Carioca", "Gospel/Religioso", "Sertanejo", "MPB", "Rap"):
        val = f"{internals['ctrl_medians'][g]:.1f}%"
        if val not in j2:
            fig_issues.append(f"fig2 missing controlled median {val} for {g}")
    if "H = 1.904" not in j2:
        fig_issues.append("fig2 missing H = 1.904")
    fig_details["fig2"] = {"bt_blocks": len(t2)}

    # fig3
    t3 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig3_mpb70_vs_pop.pdf")
    j3 = "\n".join(t3)
    for tok in ("3.422", "1.207", "46.9%", "56.2%", "+9.4 p.p.", "+20.0%", "7.3e-69"):
        if tok not in j3:
            fig_issues.append(f"fig3 missing {tok!r}")
    fig_details["fig3"] = {"bt_blocks": len(t3)}

    # fig4
    t4 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig4_artistas_geracoes.pdf")
    j4 = "\n".join(t4)
    for r in internals["artist_stats"].itertuples():
        if f"{r.Artist} (n={r.n})" not in j4:
            fig_issues.append(f"fig4 missing {r.Artist} (n={r.n})")
        if f"{r.median:.1f}%" not in j4:
            fig_issues.append(f"fig4 missing median {r.median:.1f}% for {r.Artist}")
    fig_details["fig4"] = {"bt_blocks": len(t4)}

    # fig5
    t5 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig5_bits_palavra.pdf")
    for _, row in internals["bits_df"].iterrows():
        for col in ("H_Shannon", "Huffman_L", "H_char", "H_char_cond_1", "zlib_bits_char"):
            val = f"{row[col]:.2f}"
            if val not in t5:
                fig_issues.append(f"fig5 missing {col}={val} for {row['Genero']}")
    fig_details["fig5"] = {"bt_blocks": len(t5)}

    # fig6
    t6 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig6_kl_heatmap.pdf")
    kl_vals_expected = [f"{float(v):.2f}" for v in internals["kl_df"].to_numpy().ravel()]
    c_t6 = Counter(t6)
    c_exp = Counter(kl_vals_expected)
    for val, cnt in c_exp.items():
        if c_t6[val] < cnt:
            fig_issues.append(f"fig6 value {val} expected >= {cnt} times, got {c_t6[val]}")
    fig_details["fig6"] = {"bt_blocks": len(t6)}

    # fig7
    t7 = extract_pdf_bt_texts(SLIDES_FIGS_DIR / "fig7_ncd_dendrograma.pdf")
    j7 = "\n".join(t7)
    for art in summary["q4"]["artists"]:
        lbl = f"{art['artist']}  [{art['genre']}]"
        if lbl not in j7:
            fig_issues.append(f"fig7 missing artist label {lbl!r}")
    for tok in ("0,943", "65.0%", "43%", "0.377"):
        if tok not in j7:
            fig_issues.append(f"fig7 missing {tok!r}")
    fig_details["fig7"] = {"bt_blocks": len(t7)}

    return {"sha_checks": sha_checks, "issues": fig_issues, "details": fig_details}


# ---------------------------------------------------------------------------
# Estágio 1.3: Validação de exemplos didáticos e contas derivadas
# ---------------------------------------------------------------------------

def check_didactic_and_derived(summary: dict[str, Any], internals: dict[str, Any]) -> dict[str, Any]:
    results: dict[str, Any] = {}

    s_2lines = "Olha a onda, olha a onda,\nolha a onda, olha a onda!"
    b_2lines = s_2lines.encode("utf-8")
    c_2lines = len(zlib.compress(b_2lines, 9))
    results["olha_a_onda_slides_2lines"] = {
        "orig_bytes": len(b_2lines),
        "zlib_bytes": c_2lines,
        "compressed_pct_of_orig": round(100.0 * c_2lines / len(b_2lines), 2),
        "reduction_pct": round(100.0 * (1.0 - c_2lines / len(b_2lines)), 2),
    }

    s_1line = "Olha a onda, olha a onda, olha a onda, olha a onda!"
    b_1line = s_1line.encode("utf-8")
    c_1line = len(zlib.compress(b_1line, 9))
    red_1line = round(100.0 * (1.0 - c_1line / len(b_1line)), 2)
    rep_text = REPORT_PATH.read_text(encoding="utf-8")
    m_onda = re.search(r"encolhe o arquivo em cerca de (\d+(?:,\d+)?)\\%", rep_text)
    claimed_1line = float(m_onda.group(1).replace(",", ".")) if m_onda else None
    diverges_1line = (claimed_1line is None) or (abs(claimed_1line - red_1line) > 0.5)
    results["olha_a_onda_report_1line"] = {
        "orig_bytes": len(b_1line),
        "zlib_bytes": c_1line,
        "compressed_pct_of_orig": round(100.0 * c_1line / len(b_1line), 2),
        "reduction_pct": red_1line,
        "claimed_reduction_pct": claimed_1line,
        "diverges": diverges_1line,
    }

    results["zlib_empty_bytes"] = len(zlib.compress(b"", 9))

    s_cai = "cai cai cai pra cá | cai cai cai pra cá"
    i1 = s_cai.index("cai")
    i2 = s_cai.index("cai", 15)
    part1 = s_cai[: s_cai.index(" | ")]
    results["cai_pointer"] = {
        "back_chars": i2 - i1,
        "copy_chars": len(part1),
        "back_utf8_bytes": len(s_cai[:i2].encode("utf-8")) - len(s_cai[:i1].encode("utf-8")),
        "copy_utf8_bytes": len(part1.encode("utf-8")),
    }

    p_ex = [0.50, 0.49, 0.01]
    q_ex = [0.20, 0.01, 0.79]
    results["kl_didactic"] = {
        "D_P_Q": round(sum(p * math.log2(p / q) for p, q in zip(p_ex, q_ex)), 4),
        "D_Q_P": round(sum(q * math.log2(q / p) for p, q in zip(p_ex, q_ex)), 4),
    }

    # Contas derivadas (usa aproximação assintótica estável para chi2 logsf em H grande)
    sum_top13 = sum(v["n"] for v in summary["q1"]["genre_stats"].values())
    df_kw = 12
    h_glob = internals["kw_global_stat"]
    h_ctrl = internals["kw_ctrl_stat"]
    kw_global_log10p = (-h_glob / 2.0 + (df_kw / 2.0 - 1.0) * math.log(h_glob / 2.0) - math.lgamma(df_kw / 2.0)) / math.log(10)
    kw_ctrl_log10p = (-h_ctrl / 2.0 + (df_kw / 2.0 - 1.0) * math.log(h_ctrl / 2.0) - math.lgamma(df_kw / 2.0)) / math.log(10)
    results["derived"] = {
        "funnel_step2_check": 379931 - 77 - 23 == 379831,
        "funnel_step5_diff": 156940 - 156210,
        "sum_top13_tracks": sum_top13,
        "p1_extreme_diff_exact": round(summary["q1"]["genre_stats"]["Funk Carioca"]["median"] - summary["q1"]["genre_stats"]["Pagode"]["median"], 2),
        "p1_extreme_diff_1dec": round(57.3 - 43.8, 1),
        "p1_caetano_rc_exact": round(100.0 * (1.0 - 129.0 / 1392.0), 4),
        "p1_loborges_rc_exact": round(100.0 * (1.0 - 328.0 / 487.0), 4),
        "p2_diff_pp_from_exact": round(internals["diff_pp_exact"], 4),
        "p2_diff_pp_from_2dec": round(56.23 - 46.87, 2),
        "p2_diff_pp_from_1dec": round(56.2 - 46.9, 1),
        "kw_global_log10p": round(kw_global_log10p, 1),
        "kw_ctrl_log10p": round(kw_ctrl_log10p, 1),
        "p4_purity_13_of_20": round(100.0 * 13 / 20, 1),
        "p4_nn1_chance_3_of_19": round(100.0 * 3 / 19, 2),
    }
    return results


# ---------------------------------------------------------------------------
# Estágio 1.4: Extração exaustiva de tabelas e tokens numéricos em LaTeX
# ---------------------------------------------------------------------------

def pt_num(s: str) -> float:
    s = s.strip().replace(".", "").replace(",", ".")
    return float(s)


def strip_latex_noise(line: str) -> str:
    # Remove comentários
    s = re.sub(r"(?<!\\)%.*$", "", line)
    # Remove comandos de formatação, labels, refs, urls, cores, nomes de arquivos
    s = re.sub(r"\\(label|ref|cite|href|includegraphics|rowcolor|definecolor|usepackage|usetheme|usecolortheme|setbeamertemplate|setbeamercolor|graphicspath|setlength|renewcommand)\b(?:\[[^\]]*\])?(?:\{[^}]*\})*", " ", s)
    s = re.sub(r"\\begin\{[^}]+\}(?:\[[^\]]*\])?(?:\{[^}]*\})?", " ", s)
    s = re.sub(r"\\end\{[^}]+\}", " ", s)
    # Remove especificadores de coluna / dimensões / tikz / códigos de disciplina / cores xcolor
    s = re.sub(r"\\rule\{[^}]*\}\{[^}]*\}", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\s*", lambda m: m.group(0) if m.group(0).strip() in ("\\times", "\\text", "\\textbf", "\\textit", "\\texttt") else " ", s)
    s = re.sub(r"\b(?:p|m|b)\{\d+(?:[.,]\d+)?\s*\}", " ", s)
    s = re.sub(r"\b(?:p|m|b)\{\d+(?:[.,]\d+)?\\(?:textwidth|linewidth|paperwidth)\}", " ", s)
    s = re.sub(r"[-+]?\d+(?:[.,]\d+)?\s*(?:\\(?:textwidth|linewidth|textheight|paperwidth|hsize))\b", " ", s)
    s = re.sub(r"\{0\.(?:92|35)\}\s*\{\s*\}", " ", s)
    s = re.sub(r"[-+]?\d+(?:[.,]\d+)?(?:cm|mm|pt|em|ex)\b", " ", s)
    s = re.sub(r"\b(?:TextDark|NavyUSP|BlueUSP|AmberAccent|GreenIntuition|RedAlert|LightSlate|white|black)!\d+\b", " ", s)
    s = re.sub(r"\bfig\d+_[a-z0-9_]+\.pdf\b", " ", s)
    s = re.sub(r"\bMAE0552\b|\b16:9\b|\b169\b|\bHTML\b|\b[0-9A-Fa-f]{6}\b", " ", s)
    # Remove macros tikz comuns com coordenadas
    s = re.sub(r"(?:node distance|inner sep|line width|rounded corners|minimum \w+|below|above|left|right|xshift|yshift|y|ht|dp|wd|leftskip|rightskip)\s*=\s*[-+]?\d+(?:[.,]\d+)?(?:cm|mm|pt|em|ex)?", " ", s)
    s = re.sub(r"\\vspace\*?\{[^}]*\}|\\vskip\s*[^\\\s]+|\\arraystretch\}\{[^}]*\}", " ", s)
    s = re.sub(r"\[[^\]]*(?:pt|cm|em|ex|textwidth|linewidth)[^\]]*\]", " ", s)
    s = re.sub(r"\{\s*\}", " ", s)
    return s


NUM_TOKEN_RE = re.compile(
    r"(?:\d+(?:\{,\}|,)\d+\s*\\times\s*10\^\{-?\d+\}"
    r"|10\^\{-?\d+\}"
    r"|\d{1,3}(?:\.\d{3})+(?:\{,\}|,)\d+"
    r"|\d{1,3}(?:\.\d{3})+"
    r"|\d+(?:\{,\}|,)\d+"
    r"|\d+)"
)


def parse_tabular_rows(tex_lines: list[str], start_marker: str) -> list[tuple[int, list[str]]]:
    rows = []
    in_block = False
    in_tab = False
    for lineno, raw in enumerate(tex_lines, start=1):
        line = re.sub(r"(?<!\\)%.*$", "", raw).strip()
        if start_marker in raw:
            in_block = True
        if not in_block:
            continue
        if "\\begin{tabular}" in line:
            in_tab = True
            continue
        if in_tab and "\\end{tabular}" in line:
            break
        if not in_tab or not line or line.startswith("\\") and not line.startswith(("\\textbf", "$")):
            if not ("&" in line):
                continue
        if "&" in line:
            clean_row = line.replace("\\\\", "").strip()
            cells = [re.sub(r"\\textbf\{([^}]*)\}|\\textit\{([^}]*)\}|\\texttt\{([^}]*)\}|\$", lambda m: m.group(1) or m.group(2) or m.group(3) or "", c).strip() for c in clean_row.split("&")]
            rows.append((lineno, cells))
    return rows


def verify_tables(slides_lines: list[str], report_lines: list[str], summary: dict[str, Any]) -> dict[str, Any]:
    table_checks: list[dict[str, Any]] = []
    divergences: list[dict[str, Any]] = []

    def add_chk(doc: str, lineno: int, table_name: str, field: str, expected: Any, got: Any, tol: float = 0.0):
        ok = False
        if isinstance(expected, str):
            ok = str(expected) == str(got)
        else:
            ok = abs(float(expected) - float(got)) <= tol + 1e-9
        rec = {"doc": doc, "line": lineno, "table": table_name, "field": field, "expected": expected, "got": got, "ok": ok}
        table_checks.append(rec)
        if not ok:
            divergences.append(rec)

    # 1) Slide 6: Funil
    s6_rows = parse_tabular_rows(slides_lines, "Pipeline de Limpeza")
    funnel = summary["funnel"]
    data_s6 = [r for r in s6_rows if r[1][0][0].isdigit()]
    for idx, (lineno, cells) in enumerate(data_s6):
        exp_m = funnel[idx]["musicas"]
        got_m = int(pt_num(cells[1]))
        add_chk("slides.tex", lineno, "Slide6_Funil", f"step{idx+1}_musicas", exp_m, got_m)
        if funnel[idx]["artistas"] is not None:
            add_chk("slides.tex", lineno, "Slide6_Funil", f"step{idx+1}_artistas", funnel[idx]["artistas"], int(pt_num(cells[2])))

    # Slide 6: Top 13 gêneros
    s6_gen_rows = [r for r in s6_rows if not r[1][0][0].isdigit() and r[1][0] not in ("Etapa do Pipeline", "Gênero")]
    for lineno, cells in s6_gen_rows:
        g = cells[0]
        got_n = int(pt_num(cells[1]))
        add_chk("slides.tex", lineno, "Slide6_TopGeneros", g, summary["top_genres_counts"][g], got_n)

    # 2) Relatório Tab 1: tab:funil
    r1_rows = parse_tabular_rows(report_lines, "\\label{tab:funil}")
    data_r1 = [r for r in r1_rows if r[1][0][0].isdigit()]
    for idx, (lineno, cells) in enumerate(data_r1):
        add_chk("relatorio.tex", lineno, "tab:funil", f"step{idx+1}_musicas", funnel[idx]["musicas"], int(pt_num(cells[1])))
        if funnel[idx]["artistas"] is not None:
            add_chk("relatorio.tex", lineno, "tab:funil", f"step{idx+1}_artistas", funnel[idx]["artistas"], int(pt_num(cells[2])))

    # 3) Relatório Tab 2: tab:p1_generos (13 x 5 = 65 valores)
    r2_rows = parse_tabular_rows(report_lines, "\\label{tab:p1_generos}")
    for lineno, cells in r2_rows:
        g = cells[0]
        if g not in summary["q1"]["genre_stats"]:
            continue
        st = summary["q1"]["genre_stats"][g]
        add_chk("relatorio.tex", lineno, "tab:p1_generos", f"{g}.n", st["n"], int(pt_num(cells[1])))
        add_chk("relatorio.tex", lineno, "tab:p1_generos", f"{g}.median", st["median"], pt_num(cells[2]))
        add_chk("relatorio.tex", lineno, "tab:p1_generos", f"{g}.mean", st["mean"], pt_num(cells[3]))
        q25_s, q75_s = cells[4].split("--")
        add_chk("relatorio.tex", lineno, "tab:p1_generos", f"{g}.q25", st["q25"], pt_num(q25_s))
        add_chk("relatorio.tex", lineno, "tab:p1_generos", f"{g}.q75", st["q75"], pt_num(q75_s))
        add_chk("relatorio.tex", lineno, "tab:p1_generos", f"{g}.ctrl_median", summary["q1"]["ctrl_medians"][g], pt_num(cells[5]))

    # 4) Relatório Tab 3: tab:p3_bits (8 x 7 = 56 valores)
    r3_rows = parse_tabular_rows(report_lines, "\\label{tab:p3_bits}")
    bits_by_g = {r["Genero"]: r for r in summary["q3"]["bits_table"]}
    for lineno, cells in r3_rows:
        g = cells[0]
        if g not in bits_by_g:
            continue
        bt = bits_by_g[g]
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.Vocab_Unico", bt["Vocab_Unico"], int(pt_num(cells[1])))
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.H_Shannon", bt["H_Shannon"], pt_num(cells[2]))
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.Huffman_L", bt["Huffman_L"], pt_num(cells[3]))
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.H_char", bt["H_char"], pt_num(cells[4]))
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.H_char_cond_1", bt["H_char_cond_1"], pt_num(cells[5]))
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.zlib_bits_char", bt["zlib_bits_char"], pt_num(cells[6]))
        add_chk("relatorio.tex", lineno, "tab:p3_bits", f"{g}.zlib_bits_palavra", bt["zlib_bits_palavra"], pt_num(cells[7]))

    # 5) Slide 17 mini-tabela alpha
    s17_rows = parse_tabular_rows(slides_lines, "A Assimetria da KL na Prática")
    for lineno, cells in s17_rows:
        if "Rap" in cells[0] and "Gospel" in cells[0] and len(cells) == 3:
            if cells[0].startswith("D(Rap"):
                add_chk("slides.tex", lineno, "Slide17_Alpha", "Rap||Gospel_a1e-4", round(summary["q3"]["kl_matrix"]["Rap"]["Gospel/Religioso"], 2), pt_num(cells[1]))
                add_chk("slides.tex", lineno, "Slide17_Alpha", "Rap||Gospel_a1", round(summary["q3"]["kl_alpha1_pairs"]["rap_gospel"], 2), pt_num(cells[2]))
            elif cells[0].startswith("D(Gospel"):
                add_chk("slides.tex", lineno, "Slide17_Alpha", "Gospel||Rap_a1e-4", round(summary["q3"]["kl_matrix"]["Gospel/Religioso"]["Rap"], 2), pt_num(cells[1]))
                add_chk("slides.tex", lineno, "Slide17_Alpha", "Gospel||Rap_a1", round(summary["q3"]["kl_alpha1_pairs"]["gospel_rap"], 2), pt_num(cells[2]))

    return {"total_table_cells_checked": len(table_checks), "divergences": divergences}


def build_prose_whitelist_and_audit(
    slides_lines: list[str],
    report_lines: list[str],
    summary: dict[str, Any],
    didactic: dict[str, Any],
    internals: dict[str, Any],
) -> dict[str, Any]:
    """Varre 100% dos tokens numéricos fora de comentários após \\begin{document}."""

    # Conjunto de valores válidos por bloco / contexto
    # Cada entrada mapeia float/string normalizado -> categoria ("EXACT", "VALID_ROUNDING", "EXTERNAL_OR_METADATA", "DIVERGENCE")
    valid_ints_exact: set[int] = {
        # B0 estrutura e didática
        0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 18, 20, 21, 25, 32, 51, 75, 100,
        # B1 funil e auditoria
        379931, 4168, 77, 23, 379831, 4163, 157392, 191814, 9917, 156940, 2366, 156210, 2348, 730, 71, 30, 150, 42,
        # Top gêneros
        31030, 24226, 14414, 12711, 10664, 7405, 5593, 4241, 4007, 3979, 3662, 3378, 3294,
        # B2
        128604, 76553, 80, 250, 261, 450, 1392, 129, 487,
        # B3
        3422, 1207, 70, 2765320,
        # B4
        200000, 200, 44603,
        # B5
        15000, 19, 65, 85,
    }
    valid_ints_exact.update(summary["q1"]["genre_stats"][g]["n"] for g in summary["q1"]["genre_stats"])
    valid_ints_exact.update(bt["Vocab_Unico"] for bt in summary["q3"]["bits_table"])
    valid_ints_exact.add(328)  # Lo Borges zlib bytes

    # Valores decimais exatos ou arredondamentos válidos a partir dos dados
    exact_floats: set[float] = {
        0.0, 0.00, 0.50, 0.49, 0.01, 0.20, 0.79, 3.35, 4.66,
        15.8, 0.377, 0.044, 0.943, 0.870, 0.971, 65.0,
        2.113, 10.582, 2.861, 14.685, 9.774, 4.129, 3.219, 3.123, 4.079, 4.123,
        46.87, 56.23, 9.37, 20.0, 0.027, 0.002, 0.54, 0.65, 0.66, 0.64, 0.52,
        0.57, 0.98, 0.70, 3.31, 2.32, 2.20, 1.96, 2.77, 1.67,
        0.029, 0.034, 0.03, 0.9, 4.1, 3.1, 3.3, 4.08, 4.13, 3.12, 3.26,
        2.11, 2.86, 14.69, 10.58, 9.77, 9.28, 10.21,
        57.3, 54.5, 52.6, 46.3, 46.2, 45.8, 43.9, 43.8, 13.5,
        56.1, 55.7, 49.5, 49.3, 47.9, 48.3,
        90.7, 32.6,
        46.9, 56.2, 9.4, 49.1, 55.8, 46.5, 64.2, 67.9, 49.4,
        71.5, 69.3, 66.6, 66.1, 45.8, 45.5, 51.6, 51.4, 43.2,
        1904.5, 4774.1, 0.1, 30.000,
    }
    # Adiciona todas as células de tab:p1_generos e tab:p3_bits e kl_matrix
    for st in summary["q1"]["genre_stats"].values():
        exact_floats.update([st["median"], st["mean"], st["q25"], st["q75"]])
    for v in summary["q1"]["ctrl_medians"].values():
        exact_floats.add(v)
    for bt in summary["q3"]["bits_table"]:
        exact_floats.update([bt["H_Shannon"], bt["Huffman_L"], bt["H_char"], bt["H_char_cond_1"], bt["zlib_bits_char"], bt["zlib_bits_palavra"]])
    for row in summary["q3"]["kl_matrix"].values():
        for v in row.values():
            exact_floats.add(round(v, 2))
            exact_floats.add(round(v, 3))

    external_tokens = {
        "15.000", "30.000", "1958", "2017", "2014", "1960", "22", "79", "2026", "2006", "2005",
        "156", "380", "31", "24", "14", "12,7",
        "43", "42,9", "57",
        "7,3 \\times 10^{-69}", "8,1 \\times 10^{-25}", "10^{-100}", "10^{-4}",
        "2.1", "2,1", "0,1", "7{,}3 \\times 10^{-69}", "8{,}1 \\times 10^{-25}",
    }

    def scan_doc(lines: list[str], doc_name: str, is_slides: bool) -> dict[str, Any]:
        in_doc = False
        in_bib = False
        cur_section = "Preamble"
        cur_slide = 0
        total_tokens = 0
        counts_by_cat = Counter()
        flagged: list[dict[str, Any]] = []

        for lineno, raw in enumerate(lines, start=1):
            if "\\begin{document}" in raw:
                in_doc = True
                continue
            if not in_doc:
                continue
            if "\\begin{thebibliography}" in raw:
                in_bib = True
            if in_bib:
                continue
            if is_slides and "\\begin{frame}" in raw:
                cur_slide += 1
            m_sec = re.search(r"\\(?:section|subsection)\{([^}]+)\}", raw)
            if m_sec:
                cur_section = m_sec.group(1)

            cleaned = strip_latex_noise(raw)
            if not cleaned.strip():
                continue
            # Ignorar comandos de capa/autores/datas já estruturais
            if is_slides and "\\date{" in raw:
                continue
            for m in NUM_TOKEN_RE.finditer(cleaned):
                tok = m.group(0)
                total_tokens += 1
                loc = f"Slide {cur_slide}" if is_slides else cur_section

                # Verificação dinâmica: "Olha a onda..." em 1 linha no relatorio.tex L85 (~51%)
                if doc_name == "relatorio.tex" and lineno == 85 and "encolhe o arquivo em cerca de" in raw:
                    m_onda_ctx = re.search(r"encolhe o arquivo em cerca de (\d+(?:,\d+)?)", raw)
                    if m_onda_ctx and tok == m_onda_ctx.group(1) and m.start() >= cleaned.find("encolhe o arquivo") and didactic["olha_a_onda_report_1line"]["diverges"]:
                        counts_by_cat["DIVERGENCE"] += 1
                        flagged.append({
                            "doc": doc_name, "line": lineno, "loc": loc, "token": tok,
                            "status": "DIVERGENCE",
                            "note": f"Exemplo 'Olha a onda...' escrito em 1 linha comprime 51->25 bytes (-51,0%), mas o texto afirma -{tok}%.",
                        })
                        continue

                # Caso especial conhecido: "mais de 118 mil faixas" em relatorio.tex L171 (soma exata = 128.604)
                if doc_name == "relatorio.tex" and lineno == 171 and tok == "118":
                    counts_by_cat["DIVERGENCE"] += 1
                    flagged.append({
                        "doc": doc_name, "line": lineno, "loc": loc, "token": tok,
                        "status": "DIVERGENCE",
                        "note": "Texto afirma 'mais de 118 mil faixas' nos 13 maiores gêneros, mas a soma exata das 13 linhas da Tabela 2 é 128.604 faixas ('mais de 128 mil').",
                    })
                    continue

                # Caso especial: "18" no Slide 20 L766 ou Slide 14 ou relatorio §4.2 -> contagem de artistas
                if tok in external_tokens or tok.replace(" ", "") in external_tokens:
                    counts_by_cat["EXTERNAL_OR_METADATA"] += 1
                    continue

                if "\\" in tok or "^" in tok:
                    counts_by_cat["UNTRACKED"] += 1
                    flagged.append({"doc": doc_name, "line": lineno, "loc": loc, "token": tok, "status": "UNTRACKED", "note": cleaned.strip()[:120]})
                    continue

                # Tenta parsear número
                tok_norm = tok.replace("{,}", ",")
                if "," in tok_norm:
                    val = pt_num(tok_norm)
                    if any(math.isclose(val, ef, abs_tol=1e-9) for ef in exact_floats):
                        counts_by_cat["EXACT_OR_ROUNDED_OK"] += 1
                    else:
                        counts_by_cat["UNTRACKED"] += 1
                        flagged.append({"doc": doc_name, "line": lineno, "loc": loc, "token": tok, "status": "UNTRACKED", "note": cleaned.strip()[:120]})
                else:
                    val_i = int(tok_norm.replace(".", ""))
                    if val_i in valid_ints_exact:
                        counts_by_cat["EXACT_OR_ROUNDED_OK"] += 1
                    else:
                        counts_by_cat["UNTRACKED"] += 1
                        flagged.append({"doc": doc_name, "line": lineno, "loc": loc, "token": tok, "status": "UNTRACKED", "note": cleaned.strip()[:120]})

        return {
            "doc": doc_name,
            "total_tokens": total_tokens,
            "counts_by_cat": dict(counts_by_cat),
            "flagged": flagged,
        }

    return {
        "slides": scan_doc(slides_lines, "slides.tex", True),
        "report": scan_doc(report_lines, "relatorio.tex", False),
    }


# ---------------------------------------------------------------------------
# Estágio 1.5: Diagnósticos estatísticos e algorítmicos de analysis.ipynb
# ---------------------------------------------------------------------------

def run_code_logic_diagnostics(summary: dict[str, Any], internals: dict[str, Any]) -> dict[str, Any]:
    diag: dict[str, Any] = {}
    artists = internals["artists"]
    df = internals["df"]
    df_clean = internals["df_clean"]

    # 1. Unicidade de Artist vs Link
    dup_artist_names = int(artists["Artist"].duplicated().sum())
    df_clean_dup_slink = int(df_clean["SLink"].duplicated().sum())
    p2_artists = internals["mpb70_artists"] + internals["atual_artists"]
    p4_artists = [a for a, _ in internals["selected_artists"]]
    p2_links = artists[artists["Artist"].isin(p2_artists)][["Artist", "Link", "PrimaryGenre", "Genres"]].to_dict("records")
    p4_links = artists[artists["Artist"].isin(p4_artists)][["Artist", "Link", "PrimaryGenre", "Genres"]].to_dict("records")
    diag["cell3_artist_uniqueness"] = {
        "artists_unique_links": len(artists),
        "artists_unique_names": int(artists["Artist"].nunique()),
        "dup_artist_names_in_artists_df": dup_artist_names,
        "df_clean_dup_slink": df_clean_dup_slink,
        "p2_artists_metadata": p2_links,
        "p4_artists_metadata_count": len(p4_links),
    }

    # 2. Decomposição das 730 faixas removidas no passo 5 + ruído residual
    removed = df[~((df["word_count"] >= 30) & (df["char_count"] >= 150))]
    only_words = int(((removed["word_count"] < 30) & (removed["char_count"] >= 150)).sum())
    only_chars = int(((removed["word_count"] >= 30) & (removed["char_count"] < 150)).sum())
    both_short = int(((removed["word_count"] < 30) & (removed["char_count"] < 150)).sum())
    long_tags_remaining = int(df_clean["LyricClean"].str.contains(r"\[[^\]]{41,}\]", regex=True).sum())
    any_brackets_remaining = int(df_clean["LyricClean"].str.contains(r"\[[^\]]+\]", regex=True).sum())
    chord_lines_count = int(df_clean["LyricClean"].str.contains(r"(?m)^(?:\s*(?:[A-G][#b]?(?:m|maj|min|sus|dim|aug|add)?\d*(?:/[A-G][#b]?)?)\s+){3,}", regex=True).sum())

    # Nulos de SLink após dropna(ALink, Lyric) vs dropna(ALink, Lyric, SLink)
    lyrics_raw = internals["lyrics_raw"]
    null_alink_lyric = int(lyrics_raw[["ALink", "Lyric"]].isna().any(axis=1).sum())
    null_slink_only = int((~lyrics_raw[["ALink", "Lyric"]].isna().any(axis=1) & lyrics_raw["SLink"].isna()).sum())

    diag["cell3_filtering"] = {
        "null_alink_or_lyric": null_alink_lyric,
        "null_slink_with_valid_alink_lyric": null_slink_only,
        "removed_total": len(removed),
        "removed_only_words_lt_30": only_words,
        "removed_only_chars_lt_150": only_chars,
        "removed_both": both_short,
        "long_tags_gt40_remaining": long_tags_remaining,
        "any_brackets_remaining": any_brackets_remaining,
        "suspected_chord_sheet_lyrics": chord_lines_count,
    }

    # 3. Limites de Rc, df_ctrl global vs top13, >=800 palavras
    neg_rc = df_clean[df_clean["Rc_pct"] < 0]
    ctrl_all_71 = df_clean[(df_clean["word_count"] >= 100) & (df_clean["word_count"] <= 250)]
    ge_800 = int((df_clean["word_count"] >= 800).sum())
    diag["cell5_rc_and_ctrl"] = {
        "rc_min_pct": round(float(df_clean["Rc_pct"].min()), 2),
        "rc_max_pct": round(float(df_clean["Rc_pct"].max()), 2),
        "n_negative_rc": int(len(neg_rc)),
        "ctrl_top13_n": int(len(internals["df_ctrl"])),
        "ctrl_all71_n": int(len(ctrl_all_71)),
        "tracks_word_count_ge_800": ge_800,
    }

    # 4. Auditoria dos extremos da MPB (>= 80 palavras sem filtros silenciosos)
    mpb_ge80 = df_clean[(df_clean["PrimaryGenre"] == "MPB") & (df_clean["word_count"] >= 80)].copy()
    top5_hi = mpb_ge80.sort_values("Rc_pct", ascending=False).head(8)
    top5_lo = mpb_ge80.sort_values("Rc_pct", ascending=True).head(8)
    profane_pat = re.compile(r"(?:puta|caralho|porra|foder|foda|buceta|cu\b|piranha|bunda|raba|sentar|senta)", re.I)

    def describe_cands(sub: pd.DataFrame) -> list[dict[str, Any]]:
        out = []
        for _, r in sub.iterrows():
            reasons = []
            if r["word_count"] > 450:
                reasons.append("word_count>450")
            if r["word_count"] < 100:
                reasons.append("word_count<100")
            if r["word_count"] > 350:
                reasons.append("word_count>350")
            if profane_pat.search(r["LyricClean"]):
                reasons.append("profane_pat")
            if is_repeated_title_spam(r):
                reasons.append("title_spam")
            out.append({
                "artist": r["Artist"],
                "song": r["SName"],
                "words": int(r["word_count"]),
                "rc_pct": round(float(r["Rc_pct"]), 2),
                "filters_triggered": reasons,
            })
        return out

    diag["cell5_mpb_extremes_audit"] = {
        "mpb_ge80_count": int(len(mpb_ge80)),
        "top_high_unfiltered": describe_cands(top5_hi),
        "top_low_unfiltered": describe_cands(top5_lo),
    }

    # 5. Cell 7: Múltiplos testes (Holm-Bonferroni) e coortes
    p_vals_sub = [internals["p_mw_pf"], internals["p_mw_sert"]]
    # Holm-Bonferroni para 2 testes
    order_p = np.argsort(p_vals_sub)
    holm = [0.0, 0.0]
    for rank, idx_p in enumerate(order_p):
        holm[idx_p] = min(1.0, p_vals_sub[idx_p] * (2 - rank))
    holm[order_p[1]] = max(holm[order_p[0]], holm[order_p[1]])
    diag["cell7_cohorts_and_holm"] = {
        "p_pop_funk_raw": internals["p_mw_pf"],
        "p_pop_funk_holm": float(holm[0]),
        "p_sertanejo_raw": internals["p_mw_sert"],
        "p_sertanejo_holm": float(holm[1]),
        "diff_pp_exact": round(internals["diff_pp_exact"], 4),
        "diff_pp_from_rounded": round(summary["q2"]["atual_median"] - summary["q2"]["mpb70_median"], 2),
    }

    # 6. Cell 9: Tokenização, Huffman, borda Markov, KL e ruído
    nfd_tokens = 0
    for g, toks in internals["genre_tokens"].items():
        for t in toks[:5000]:
            if any(unicodedata.combining(ch) for ch in t):
                nfd_tokens += 1

    # Validação independente do Huffman (Kraft sum)
    kraft_errors = {}
    for g, codes in internals["genre_huff_codes"].items():
        kraft = sum(2.0 ** (-len(c)) for c in codes.values())
        kraft_errors[g] = abs(kraft - 1.0)

    # Erro de borda na entropia condicional H(C_t | C_{t-1})
    edge_diffs = {}
    for g, txt in internals["genre_txt_samples"].items():
        n_c = len(txt)
        ch_all = Counter(txt)
        p_all = np.array(list(ch_all.values()), dtype=np.float64) / n_c
        h_all = float(-np.sum(p_all * np.log2(p_all)))

        ch_prev = Counter(txt[:-1])
        p_prev = np.array(list(ch_prev.values()), dtype=np.float64) / (n_c - 1)
        h_prev = float(-np.sum(p_prev * np.log2(p_prev)))

        bi = Counter(zip(txt[:-1], txt[1:]))
        p_bi = np.array(list(bi.values()), dtype=np.float64) / (n_c - 1)
        h_bi = float(-np.sum(p_bi * np.log2(p_bi)))
        edge_diffs[g] = round((h_bi - h_all) - (h_bi - h_prev), 8)

    # Split-half KL com vocabulário expandido (union_vocab | c1 | c2) vs vocabulário local
    union_vocab = internals["union_vocab"]
    v_glob = len(union_vocab)
    union_set = set(union_vocab)
    sh_global_records = []
    for g, (c1, c2) in internals["split_half_counters"].items():
        v_sh_union = sorted(union_set | set(c1.keys()) | set(c2.keys()))
        w2i_u = {w: k for k, w in enumerate(v_sh_union)}
        p1 = np.full(len(v_sh_union), 1e-4, dtype=np.float64)
        p2 = np.full(len(v_sh_union), 1e-4, dtype=np.float64)
        for w, c in c1.items():
            p1[w2i_u[w]] += c
        for w, c in c2.items():
            p2[w2i_u[w]] += c
        p1 /= p1.sum()
        p2 /= p2.sum()
        d12_u = float(np.sum(p1 * np.log2(p1 / p2)))
        d21_u = float(np.sum(p2 * np.log2(p2 / p1)))
        orig_rec = next(r for r in summary["q3"]["split_half_kl"]["records"] if r["genre"] == g)
        sh_global_records.append({
            "genre": g,
            "vocab_expanded": len(v_sh_union),
            "d_12_expandedV": round(d12_u, 3),
            "d_21_expandedV": round(d21_u, 3),
            "max_abs_diff_vs_local": round(max(abs(d12_u - orig_rec["d_12"]), abs(d21_u - orig_rec["d_21"])), 4),
        })

    # Menor KL fora da diagonal em alpha=1e-4 e alpha=1.0
    kl_df = internals["kl_df"]
    kl_a1 = internals["kl_df_a1"]
    pairs_a4 = [
        (r, c, float(kl_df.loc[r, c]))
        for r in kl_df.index for c in kl_df.columns if r != c
    ]
    pairs_a4.sort(key=lambda t: t[2])
    pairs_a1 = [
        (r, c, float(kl_a1.loc[r, c]))
        for r in kl_a1.index for c in kl_a1.columns if r != c
    ]
    pairs_a1.sort(key=lambda t: t[2])

    # Probabilidade real de palavra ausente sob suavização de Lidstone
    prob_missing_a4 = 1e-4 / (200_000 + 1e-4 * v_glob)
    prob_missing_a1 = 1.0 / (200_000 + 1.0 * v_glob)

    diag["cell9_kl_and_entropy"] = {
        "nfd_combining_tokens_in_sample": nfd_tokens,
        "max_huffman_kraft_error": max(kraft_errors.values()),
        "markov_edge_diff_max_abs": max(abs(v) for v in edge_diffs.values()),
        "split_half_globalV": sh_global_records,
        "smallest_offdiag_kl_alpha1e4": pairs_a4[:5],
        "smallest_offdiag_kl_alpha1": pairs_a1[:5],
        "lidstone_missing_word_prob_a1e4": prob_missing_a4,
        "lidstone_missing_word_prob_a1": prob_missing_a1,
    }

    # 7. Cell 11: NCD empates, fcluster consistency, cortes UTF-8
    ties_by_seed = {}
    for s_seed, mat_s in internals["ncd_mats_all"].items():
        m_d = mat_s.copy()
        np.fill_diagonal(m_d, np.inf)
        row_mins = np.min(m_d, axis=1)
        ties = sum(1 for r_i in range(len(m_d)) if np.sum(np.isclose(m_d[r_i], row_mins[r_i], atol=1e-12)) > 1)
        ties_by_seed[int(s_seed)] = ties

    pred_by_dist = fcluster(internals["z_mat"], t=internals["cut_threshold_exact"], criterion="distance")
    same_fcluster = bool(np.array_equal(internals["pred_clusters"], pred_by_dist))

    utf8_midchar_cuts = 0
    for b in internals["blocks_all"][42]:
        try:
            b.decode("utf-8")
        except UnicodeDecodeError:
            utf8_midchar_cuts += 1

    diag["cell11_ncd"] = {
        "nn1_ties_by_seed": ties_by_seed,
        "fcluster_maxclust_eq_distance_cut": same_fcluster,
        "utf8_midchar_cuts_seed42_of_20": utf8_midchar_cuts,
    }
    return diag


def main() -> int:
    parser = argparse.ArgumentParser(description="Cross-check determinístico MAE0552.")
    parser.add_argument("--json-out", type=Path, default=None, help="Caminho opcional para salvar relatório JSON completo.")
    parser.add_argument("--no-fail", action="store_true", help="Sempre retornar exit code 0 mesmo com divergências.")
    args = parser.parse_args()

    print("[1/5] Recomputando análise completa a partir de data/vagalume/*.csv ...")
    recomputed, internals = recompute_from_csv()
    saved_summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    summary_diffs = diff_nested(recomputed, saved_summary)
    nb_issues = check_notebook_outputs(recomputed)
    print(f"  -> Diffs vs results_summary.json: {len(summary_diffs)} | Issues vs outputs notebook: {len(nb_issues)}")

    print("[2/5] Auditando as 7 figuras PDF (SHA-256 + textos internos BT/ET) ...")
    fig_report = check_figures(recomputed, internals)
    print(f"  -> Issues em figuras: {len(fig_report['issues'])}")

    print("[3/5] Validando exemplos didáticos e contas derivadas ...")
    didactic_report = check_didactic_and_derived(recomputed, internals)
    r1l = didactic_report["olha_a_onda_report_1line"]
    print(f"  -> Olha a onda (1 linha relatório): -{r1l['reduction_pct']}% (texto afirma -{r1l['claimed_reduction_pct']}%, diverges={r1l['diverges']})")

    print("[4/5] Varrendo tabelas e 100% dos tokens numéricos em slides.tex e relatorio.tex ...")
    slides_lines = SLIDES_PATH.read_text(encoding="utf-8").splitlines()
    report_lines = REPORT_PATH.read_text(encoding="utf-8").splitlines()
    tables_report = verify_tables(slides_lines, report_lines, recomputed)
    prose_report = build_prose_whitelist_and_audit(slides_lines, report_lines, recomputed, didactic_report, internals)
    print(
        f"  -> Células de tabela checadas: {tables_report['total_table_cells_checked']} (diffs={len(tables_report['divergences'])}) | "
        f"Tokens slides={prose_report['slides']['total_tokens']} (flagged={len(prose_report['slides']['flagged'])}) | "
        f"Tokens relatório={prose_report['report']['total_tokens']} (flagged={len(prose_report['report']['flagged'])})"
    )

    print("[5/5] Executando diagnósticos estatísticos e algorítmicos sobre analysis.ipynb ...")
    diag_report = run_code_logic_diagnostics(recomputed, internals)

    full_report = {
        "summary_diffs_vs_json": summary_diffs,
        "notebook_output_issues": nb_issues,
        "figures": fig_report,
        "didactic_and_derived": didactic_report,
        "tables": tables_report,
        "prose_tokens": prose_report,
        "code_diagnostics": diag_report,
    }

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(full_report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON completo salvo em: {args.json_out}")

    has_issues = any([
        summary_diffs,
        nb_issues,
        fig_report["issues"],
        didactic_report["olha_a_onda_report_1line"]["diverges"],
        tables_report["divergences"],
        prose_report["slides"]["flagged"],
        prose_report["report"]["flagged"],
    ])
    if args.no_fail:
        return 0
    return 1 if has_issues else 0


if __name__ == "__main__":
    sys.exit(main())
