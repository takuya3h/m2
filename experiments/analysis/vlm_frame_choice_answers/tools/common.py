"""T-2026-12-07-vlm-frame-choice-answers-bengio の共通定義。

質問と選択肢は SPEC 4 節が正。並びと数は変えない。各質問の最後に「見えない、判断できない」を足す。
答えと VLM の出力の原文は repo の外（STORE）にだけ置く。repo には集計だけを置く。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

TASK = "T-2026-12-07-vlm-frame-choice-answers-bengio"
ROOT = Path(__file__).resolve().parents[4]
HERE = ROOT / "experiments/analysis/vlm_frame_choice_answers"
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers")
RUNTIME = Path("/home/ubuntu/slocal2/vlm_frame_choice_answers_runtime")
MODEL = RUNTIME / "models/Qwen3.8-27B"
REVISION = "37561816e66b5b9153b1b64c10968c18c1e6f4a0"
MANIFEST = ROOT / "data/processed/phase_manifest_all_phase"
PHASE_CSV = ROOT / "data/annotations/egosurgery_phase"
EXTRA_DIR = ROOT / "data/raw/ego/other(17~21)"
P15CTL = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/efros_ptower/"
              "data/processed/stage1_features/p15ctl_coco_lr0.0001_foldA_seed42/all_gap.npz")

TRAIN = ("01", "02", "03", "06", "08", "11", "12", "13", "14", "15")
VAL = ("09", "10")
EXTRA = ("17", "18", "19", "20", "21")
TEST = ("04", "05", "07")
ALLOWED_VIDEOS = frozenset(TRAIN + VAL + EXTRA)

UNKNOWN_JA = "見えない、判断できない"
UNKNOWN_EN = "Cannot see / cannot judge"
_HAND_JA = ["写っていない", "何もせず創から離れている", "手で組織や皮膚を直接押さえる、広げる",
            "持った物の先を創に当てている", "持った物を創から離して構えている", "糸を引く、結ぶ",
            "布状の物を押し当てる、拭く", "物を受け渡している"]
_HAND_EN = ["Not visible", "Doing nothing, away from the wound",
            "Directly pressing or spreading tissue or skin with the hand",
            "Touching the wound with the tip of a held object",
            "Holding an object poised away from the wound", "Pulling or tying thread",
            "Pressing or wiping with a cloth-like material", "Passing an object to or from someone"]

# (記号, 質問 ja, 質問 en, 選択肢 ja, 選択肢 en)。「見えない、判断できない」は末尾に足す。
_Q = [
    ("A1", "術野の見え", "Operative field",
     ["創が写っている", "手や物でほぼ隠れている", "術野が写っていない"],
     ["The wound is visible", "The wound area is mostly hidden by hands or objects",
      "The operative field is not in the image"]),
    ("A2", "皮膚の上の線", "Lines on the skin",
     ["線が描かれていない", "線が描かれている"],
     ["No lines are drawn on the skin", "Lines are drawn on the skin"]),
    ("A3", "皮膚の切開", "Cut in the skin",
     ["切られていない", "切開の線がある（開いていない）", "創が開いている"],
     ["The skin is not cut", "There is a cut line, but it is not opened", "The wound is open"]),
    ("A4", "創の深さ", "Depth of the wound",
     ["皮膚の表面だけ", "皮下の組織が見える", "深い層まで開いている"],
     ["Skin surface only", "Subcutaneous tissue is visible", "Opened down to deep layers"]),
    ("A5", "出血", "Bleeding",
     ["無い", "にじむ程度", "溜まっている、流れている"],
     ["None", "Slight oozing", "Blood is pooling or flowing"]),
    ("A6", "創の縁", "Edges of the wound",
     ["開いたまま", "一部が寄せられている", "ほぼ閉じている"],
     ["Left apart", "Partly brought together", "Almost fully brought together"]),
    ("A7", "縫い目", "Stitches",
     ["無い", "糸が掛かっている途中", "縫い目が並んでいる"],
     ["None", "Thread is being placed (in progress)", "A row of stitches is present"]),
    ("A8", "術野の液体", "Liquid on the operative field",
     ["乾いている", "血でない透明な液体で濡れている", "色のついた液体が塗られている"],
     ["Dry", "Wet with a clear liquid that is not blood", "A colored liquid has been painted on"]),
    ("A9", "創の上の覆い", "Covering over the wound",
     ["何も無い", "布で一部を覆う、押さえる", "貼るもので覆われている"],
     ["Nothing", "A cloth partly covers or presses on it",
      "It is covered with something stuck on (an adhesive sheet or tape)"]),
    ("H1", "術者の右手", "The surgeon's right hand", _HAND_JA, _HAND_EN),
    ("H2", "術者の左手", "The surgeon's left hand", _HAND_JA, _HAND_EN),
    ("H3", "ほかの人の手", "Other people's hands",
     ["写っていない", "創の近くで手伝っている", "画面にあるが創から離れている"],
     ["Not visible", "Helping near the wound", "In the image but away from the wound"]),
]
QUESTIONS = [{"id": q, "question_ja": qj, "question_en": qe,
              "options_ja": [*oj, UNKNOWN_JA], "options_en": [*oe, UNKNOWN_EN],
              "n_options": len(oj) + 1, "unknown_option": len(oj) + 1}
             for q, qj, qe, oj, oe in _Q]
KEYS = [q["id"] for q in QUESTIONS]
N_OPTIONS = {q["id"]: q["n_options"] for q in QUESTIONS}

INTRO = (
    "This is one frame from a head-mounted camera worn by the operating surgeon during an operation.\n"
    "In the questions, \"the surgeon\" means the person wearing the camera, and \"right hand\" and "
    "\"left hand\" are the surgeon's own hands.\n\n"
    "Answer every question below by choosing exactly one option number. Judge only from this image. "
    "If you cannot see it or cannot judge, choose the last option.\n"
)
# 形の確かめで直してよいのは、出力の形の指示だけ（SPEC 3 節。二回まで）。版を足して直す。
FORMAT_INSTRUCTIONS = {
    0: ("Output format: reply with a single JSON object and nothing else. Use exactly the keys "
        + ", ".join(KEYS) + " in this order, and give each value as an integer option number, "
        "like {\"A1\": <number>, \"A2\": <number>, ..., \"H3\": <number>}."),
    # 版 1（形の確かめ 1 回目で 30 枚中 1 枚が鍵を "1"〜"12" と書いた。鍵が問いの記号であることを明示）
    1: ("Output format: reply with a single JSON object and nothing else. The keys must be the question "
        "codes " + ", ".join(f'"{k}"' for k in KEYS) + " (exactly these twelve codes, in this order; "
        "do not use numbers as keys), and each value must be the integer number of the chosen option, "
        "like {\"A1\": <number>, \"A2\": <number>, ..., \"H3\": <number>}."),
    # 版 2（版 1 は 30 枚中 8 枚が失敗: 鍵 " A1"（空白つき）6、数字の鍵 2。省略の無いひな型を示す。直しはこれが最後）
    2: ("Output format: reply with only the JSON object below, with each <number> replaced by the integer "
        "number of the option you chose. Keep the keys exactly as written. Do not write anything else.\n"
        "{" + ", ".join(f'"{k}": <number>' for k in KEYS) + "}"),
}


def build_prompt(format_rev: int) -> str:
    blocks = [INTRO]
    for q in QUESTIONS:
        lines = [f"{q['id']}. {q['question_en']}"]
        lines += [f"  {i}: {text}" for i, text in enumerate(q["options_en"], 1)]
        blocks.append("\n".join(lines) + "\n")
    blocks.append(FORMAT_INSTRUCTIONS[format_rev] + "\n")
    return "\n".join(blocks)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate(text: str):
    """出力を読む。崩れていれば (None, 理由)。作り直しも補完もしない。

    失敗は SPEC 3 節の「形が崩れた出力、選択肢に無い番号」。鍵は集合で照合し、値は鍵で読む
    （鍵の順序の違いは失敗にしない。順序は key_order_as_asked で別に記録する）。
    """
    try:
        value = json.loads(text.strip())
    except ValueError:
        return None, "json"
    if not isinstance(value, dict) or set(value) != set(KEYS) or len(value) != len(KEYS):
        return None, "keys"
    for key in KEYS:
        v = value[key]
        if isinstance(v, bool) or not isinstance(v, int):
            return None, f"type:{key}"
        if not 1 <= v <= N_OPTIONS[key]:
            return None, f"range:{key}"
    return value, None


def video_of(frame: str) -> str:
    return frame.split("_", 1)[0]


def target_frames() -> dict[str, list[tuple[str, Path]]]:
    """乙: 工程注釈のある全フレームの manifest（17,233）のうち Fold A の train と val。

    test.json は読まない。返す値は split ごとの (フレーム識別子, 画像の経路) の並び（識別子の順）。
    """
    out = {}
    for split, videos in (("train", TRAIN), ("val", VAL)):
        data = json.loads((MANIFEST / f"{split}.json").read_text())
        rows = []
        for clip in data["clips"]:
            if clip["video"] not in videos:
                raise ValueError(f"manifest {split} に Fold A の外の動画: {clip['video']}")
            for f in clip["frames"]:
                rows.append((f["frame"], ROOT / f["image_path"]))
        if len({r[0] for r in rows}) != len(rows):
            raise ValueError(f"manifest {split} にフレームの重複")
        out[split] = sorted(rows)
    return out


def phase_csv_frames(videos) -> set[str]:
    """工程 CSV（異質な数え方）から、指定した動画のフレーム識別子を集める。"""
    ids = set()
    for path in sorted(PHASE_CSV.glob("*.csv")):
        if path.stem.split("_", 1)[0] not in videos:
            continue
        for line in path.read_text().splitlines()[1:]:
            if line.strip():
                ids.add(line.split(",", 1)[0])
    return ids


def extra_frames(n: int = 30) -> list[tuple[str, Path]]:
    """形の確かめ用。追加の動画 17〜21 の画像から等間隔に n 枚。"""
    paths = sorted(p for v in EXTRA for p in (EXTRA_DIR / v).rglob("*.jpg"))
    picked = [paths[round(i * (len(paths) - 1) / (n - 1))] for i in range(n)]
    return [(p.stem, p) for p in picked]


def equidistant(seq, n):
    return [seq[round(i * (len(seq) - 1) / (n - 1))] for i in range(n)]


def check_videos(videos) -> list[str]:
    """読んだ動画の集合が許された範囲の外を含めば、その動画番号を返す（完了判定 d）。"""
    return sorted(set(videos) - ALLOWED_VIDEOS)


BANNED_STEMS = (
    # 工程の名前（phase_vocab.json）の語幹
    "anesthe", "anaesthe", "clos", "design", "disinfect", "dissect", "dress", "hemosta", "haemosta",
    "incis", "irrigat",
    # 術具 15 クラスの名前（instances_*.json の categories）の語幹
    "bipolar", "cauter", "forcep", "gauze", "hook", "gag", "needle", "holder", "raspator", "retract",
    "scalpel", "scissor", "skewer", "suction", "cannula", "syringe", "tweezer",
)


def banned_hits(text: str) -> list[str]:
    low = text.lower()
    return [s for s in BANNED_STEMS if re.search(s, low)]
