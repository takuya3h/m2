#!/usr/bin/env bash
# ============================================================================
# task_start.sh — 契約の取り込み開始を一つの操作にまとめる。
#
# 契約を受け取るたびに手で並べていた 4 行を 1 操作にする。
#
#   使い方:
#       source .venv/bin/activate && source scripts/load_env.sh
#       make task-start TASK=T-YYYY-MM-DD-slug
#       # または  bash scripts/task_start.sh T-YYYY-MM-DD-slug
#
# `source` の 2 行は残る。**make はサブシェルでレシピを動かすため、呼び出し元の
# シェルへ環境を返せない。** ここをまとめることは原理的にできない。
#
# **手数を減らすことが目的ではない。** 分岐名を人が打つ限り、契約の識別子と分岐名が
# ずれる余地が残る。実測では、分岐が現存する 23 契約のうち 10 件が手で短縮されていた
# （`feat/report-back` ← `T-2026-08-18-report-back-to-ledger` など）。
# **識別子から分岐名を機械的に導き、人が打たないようにすることが本題である。**
#
# 満たすべき不変条件:
#   1. 途中で失敗したら実行前の状態に戻る。分岐も一時ファイルも残さない
#   2. 既存の Makefile レシピを変更しない（追記のみ）
#   3. 資格情報の値を出力にも記録にも残さない。**存在の真偽だけを扱う**
#   4. 二度実行しても壊れない
#
# **取得（git fetch）は巻き戻しの対象外である。** 汚れの判定の前に行い、最新の起点と比べる。
# 遠隔の参照を更新するだけで、作業ツリー・索引・分岐を変えない。
#
# 汚れは起点と比べて分類する（scripts/task_start_classify.py。分類はそこ一か所）。
# 起点に同じ経路が在り中身が同じ未追跡・無視されたファイルは通し、切り替えの前に索引へ載せる。
# 載せたファイルは切り替えで書き直されない。巻き戻しでは索引から外してから元の分岐の木へ戻すため、
# **作業ツリーのファイルを消さず、repo の外へも移さない**（同期処理は削除を他の台へ伝えうる）。
#
# 同期の抑止の目印（.sync-pause）が実行前から在るとき:
#   - 所有の記録（task_id=・branch=feat/…）が別の契約のもので、その契約の result.yaml が起点に在る
#     （終わって統合された契約の外し忘れ）なら、**この契約の所有へ書き換えて引き継ぐ**。前の所有は
#     previous_task_id=・previous_branch= に残す。巻き戻しでは控えから元の中身と時刻へ戻す（消さない）
#   - 別の契約のもので、その契約が起点に無い（続いている可能性）なら、止める（終了コード 3）
#   - 所有の記録が無い（人が保守で置いた）・壊れた・同じ契約・symlink の目印には触れない
#   引き継がないと、前の契約の目印は task-release が OWNER_MISMATCH で外さず、その台の同期が止まり続ける
#   （2026-11-26〜12-07 の andrew で実測）。
#
# `--auto`（make では AUTO=1。task スキルは常に付ける）を付けたときだけ、分類器が「自動で処理して通す」とした
# 汚れを止めずに処理する（利用者の決定 2026-12-08、T-2026-12-08-task-start-defaults-gpu-hold §2.3）。付けなければ今と同じ。
#   - 起点に無い未追跡: 分類器が決めた行を .git/info/exclude に足す（印 `# task-start <task_id> …` の下）。移動も削除もしない
#   - 禁止領域の外の追跡下の変更: `git stash push`（未追跡を含めない）。印に識別子を入れ、stash の commit を表示する
#   処理の後に分類をやり直し、通らなければ処理を戻して止める（終了コード 3）。取り込みの後に、足した行の範囲が契約の
#   outputs.destination・contract.allow_write と重なれば、全体を巻き戻して止める（終了コード 3）。
#   巻き戻しは退避を `git stash apply --index` で戻してその項目を落とし、無視の一覧を控えから戻す。
#
# 終了コード:
#   0  成功
#   2  使い方の誤り（識別子が空・形式が不正）
#   3  前提が満たされていない（仮想環境・資格情報・作業ツリー・分岐の重複）
#   4  git 操作または取り込みの失敗（**巻き戻し済み**）
#
# `make` 経由では make 自身の終了コード（失敗時 2）になる。両方を見ること。
# ============================================================================
set -euo pipefail

BASE_REF="origin/phase0"      # 分岐の起点。契約はここから分岐して作業する
PAUSE_MARKER=".sync-pause"    # 常駐同期の抑止。既にあれば、統合済みの別の契約の目印だけを引き継ぐ
CLASSIFY="scripts/task_start_classify.py"   # 汚れの分類（task スキルも同じものを呼ぶ）

# 巻き戻しのために控える状態。**実行前の状態を必ず先に記録する。**
original_branch=""
created_branch=0
created_pause=0
branch=""
adopt_list=""                 # 通した経路（NUL 区切り）。索引へ載せたものを巻き戻しで外す
adopted=0
adopt_pause=0                 # 実行前からの目印を引き継ぐか（5 で決める）
adopted_pause=0               # 目印を書き換えたか（巻き戻しで控えから戻す）
pause_backup=""               # 引き継ぐ前の目印の控え（中身と時刻）
keep_pause_backup=0           # 戻せなかったときは控えを残す
prev_task=""
prev_branch=""
auto=0                        # --auto: 分類器が自動で処理するとした汚れを止めずに処理する
auto_plan=""                  # 分類器が決めた処理（JSON）
auto_lines=""                 # 足す行（改行区切り）
exclude_path=""
exclude_backup=""             # 足す前の .git/info/exclude の控え（中身と時刻）
exclude_existed=0
excluded=0                    # 無視の一覧へ足したか（巻き戻しで控えから戻す）
stashed=0                     # 退避したか（巻き戻しで戻す）
stash_sha=""
contract_existed=1            # 取り込みの前に tasks/<task_id> が在ったか（無ければ取り込みの後の巻き戻しで除く）

usage() {
    cat >&2 <<'USAGE'
使い方:
    source .venv/bin/activate && source scripts/load_env.sh
    make task-start TASK=T-YYYY-MM-DD-slug            # 汚れがあれば止める
    make task-start TASK=T-YYYY-MM-DD-slug AUTO=1     # 決めた分類の汚れは止めずに処理する（task スキル）

識別子は T-YYYY-MM-DD-slug（slug は小文字英数とハイフン、3〜60 文字）。
分岐名は識別子から機械的に導く（feat/<slug>）。人が打たない。
USAGE
}

die() {  # die <終了コード> <本文...>
    local code="$1"; shift
    printf '[task-start] %s\n' "$*" >&2
    exit "${code}"
}

cleanup() {
    if [ -n "${adopt_list}" ]; then
        rm -f "${adopt_list}"
    fi
    if [ -n "${pause_backup}" ] && [ "${keep_pause_backup}" -eq 0 ]; then
        rm -f "${pause_backup}"
    fi
    if [ -n "${auto_plan}" ]; then
        rm -f "${auto_plan}" "${auto_lines}"
    fi
    if [ -n "${exclude_backup}" ] && [ "${excluded}" -eq 0 ]; then
        rm -f "${exclude_backup}"
    fi
}

stash_index() {
    # 控えた stash の commit が stash の一覧の何番目かを出す（無ければ何も出さない）
    local n=0 sha
    while sha="$(git rev-parse -q --verify "stash@{${n}}" 2>/dev/null)"; do
        if [ "${sha}" = "${stash_sha}" ]; then
            printf '%s\n' "${n}"
            return
        fi
        n=$((n + 1))
    done
}

unauto() {
    # 自動の処理を戻す。**元の分岐に居るときだけ呼ぶ。** 戻せなければ戻し方を表示する。
    if [ "${stashed}" -eq 1 ]; then
        local n
        if git stash apply -q --index "${stash_sha}" && n="$(stash_index)" && [ -n "${n}" ] \
            && git stash drop -q "stash@{${n}}"; then
            stashed=0
        else
            printf '[task-start] 退避を戻せませんでした。手で戻してください: git stash apply --index %s\n' "${stash_sha}" >&2
        fi
    fi
    if [ "${excluded}" -eq 1 ]; then
        if [ "${exclude_existed}" -eq 1 ] && cp -p "${exclude_backup}" "${exclude_path}"; then
            excluded=0
        elif [ "${exclude_existed}" -eq 0 ] && rm -f "${exclude_path}"; then
            excluded=0
        else
            printf '[task-start] 無視の一覧を戻せませんでした。控え: %s\n' "${exclude_backup}" >&2
        fi
    fi
}

auto_apply() {
    # 分類器が決めた処理（無視の行、退避）を行い、分類をやり直す。通らなければ戻して止める。
    local stamp n_lines n_stash rc=0 before after
    stamp="$(TZ=Asia/Tokyo date '+%F %T JST')"
    auto_lines="$(mktemp)"
    n_stash="$(python3 - "${auto_plan}" "${auto_lines}" <<'PY'
import json, sys
plan = json.load(open(sys.argv[1], encoding="utf-8"))
with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.writelines(v["pattern"] + "\n" for v in plan["exclude"])
print(len(plan["stash"]))
PY
)" || die 4 "自動の処理の計画を読めませんでした"
    n_lines="$(wc -l < "${auto_lines}" | tr -d ' ')"

    if [ "${n_lines}" -gt 0 ]; then
        exclude_path="$(git rev-parse --git-path info/exclude)"
        if [ -e "${exclude_path}" ]; then
            exclude_existed=1
            exclude_backup="$(mktemp)"
            cp -p "${exclude_path}" "${exclude_backup}" || die 4 "無視の一覧の控えを取れませんでした"
        fi
        mkdir -p "$(dirname "${exclude_path}")"
        excluded=1
        if ! { printf '# task-start %s %s: 起点に無い未追跡を無視する（戻すときはこの印の行と下の %s 行を消す）\n' \
                "${task_id}" "${stamp}" "${n_lines}"; cat "${auto_lines}"; } >> "${exclude_path}"; then
            unauto
            die 4 "無視の一覧へ書けませんでした（戻しました）"
        fi
    fi
    if [ "${n_stash}" -gt 0 ]; then
        before="$(git rev-parse -q --verify refs/stash || true)"
        if ! git stash push -q -m "task-start ${task_id}: 追跡下の変更の退避（${stamp}）"; then
            unauto
            die 4 "追跡下の変更を退避できませんでした（戻しました）"
        fi
        after="$(git rev-parse -q --verify refs/stash || true)"
        if [ -z "${after}" ] || [ "${after}" = "${before}" ]; then
            unauto
            die 4 "退避が作られませんでした（戻しました）"
        fi
        stash_sha="${after}"
        stashed=1
    fi

    python3 "${CLASSIFY}" --base "${BASE_REF}" --adopt-list "${adopt_list}" || rc=$?
    if [ "${rc}" -ne 0 ]; then
        unauto
        die 3 "自動で処理した後の分類が通りません（上の一覧）。処理を戻しました"
    fi
    if [ "${n_lines}" -gt 0 ]; then
        printf '[task-start] 自動: 無視の一覧（%s）に %s 行を足した（印「# task-start %s %s」）: %s\n' \
            "${exclude_path}" "${n_lines}" "${task_id}" "${stamp}" "$(tr '\n' ' ' < "${auto_lines}")"
        printf '[task-start] 自動: 戻すには、その印の行と下の %s 行を消す\n' "${n_lines}"
    fi
    if [ "${n_stash}" -gt 0 ]; then
        printf '[task-start] 自動: 追跡下の変更 %s 件を退避した（stash %s「task-start %s: 追跡下の変更の退避（%s）」）\n' \
            "${n_stash}" "${stash_sha}" "${task_id}" "${stamp}"
        printf '[task-start] 自動: 戻すには、元の分岐 %s で git stash apply --index %s\n' "${original_branch}" "${stash_sha}"
    fi
}

marker_fields() {
    # 目印の task_id と branch を「task_id<TAB>branch」で出す。task_id は task_release.read_owner と
    # 同じ関数で読み、branch も同じ読み方（最初の key=value、前後の空白を落とす）で読む。
    python3 - "${PAUSE_MARKER}" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
from task_release import read_owner  # noqa: E402

marker = Path(sys.argv[1])
branch = ""
try:
    for line in marker.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "branch" and value.strip():
            branch = value.strip()
            break
except (OSError, UnicodeDecodeError):
    pass
print(f"{read_owner(marker) or ''}\t{branch}")
PY
}
trap cleanup EXIT

unadopt() {
    # 索引へ載せた経路を外す。**作業ツリーのファイルには触れない**（--cached）。
    git --literal-pathspecs rm -q --cached --ignore-unmatch \
        --pathspec-from-file="${adopt_list}" --pathspec-file-nul
}

auto_note() {
    # 元の分岐へ戻れなかったときは、退避と無視の一覧を戻さず、戻し方だけを表示する
    if [ "${stashed}" -eq 1 ]; then
        printf '[task-start] 退避は戻していません。元の分岐 %s で: git stash apply --index %s\n' "${original_branch}" "${stash_sha}" >&2
    fi
    if [ "${excluded}" -eq 1 ]; then
        printf '[task-start] 無視の一覧は戻していません。控え: %s\n' "${exclude_backup:-（実行前は無かった）}" >&2
    fi
}

rollback() {
    # **自分が作ったものだけを消す。** 実行前からあったものには触れない。
    if [ "${created_pause}" -eq 1 ]; then
        rm -f "${PAUSE_MARKER}"
    fi
    if [ "${adopted_pause}" -eq 1 ]; then
        # 引き継いだ目印は消さず、控えから元の中身と時刻へ戻す
        if ! cp -p "${pause_backup}" "${PAUSE_MARKER}"; then
            keep_pause_backup=1
            printf '[task-start] 目印を元の中身へ戻せませんでした。控え: %s\n' "${pause_backup}" >&2
        fi
    fi
    if [ "${created_branch}" -eq 1 ] && [ -n "${original_branch}" ] && [ "${adopted}" -eq 1 ]; then
        # 通した経路は起点で追跡されている。checkout で戻ると、無視されたものは黙って消され、
        # 無視されていないものは拒まれる。索引から外した木を旧い側として元の分岐の木へ移す。
        { unadopt \
            && git read-tree -m -u "$(git write-tree)" "${original_branch}" \
            && git symbolic-ref HEAD "refs/heads/${original_branch}"; } || {
            printf '[task-start] 元の分岐へ戻れませんでした: %s\n' "${original_branch}" >&2
            printf '[task-start] 分岐 %s が残っています。手で確認してください\n' "${branch}" >&2
            auto_note
            return
        }
        git branch -q -D "${branch}" >/dev/null 2>&1 || {
            printf '[task-start] 分岐を消せませんでした: %s\n' "${branch}" >&2
            auto_note
            return
        }
    elif [ "${created_branch}" -eq 1 ] && [ -n "${original_branch}" ]; then
        git checkout -q "${original_branch}" || {
            printf '[task-start] 元の分岐へ戻れませんでした: %s\n' "${original_branch}" >&2
            printf '[task-start] 分岐 %s が残っています。手で確認してください\n' "${branch}" >&2
            auto_note
            return
        }
        git branch -q -D "${branch}" >/dev/null 2>&1 || {
            printf '[task-start] 分岐を消せませんでした: %s\n' "${branch}" >&2
            auto_note
            return
        }
    fi
    unauto   # 元の分岐へ戻ってから、退避と無視の一覧を戻す
    printf '[task-start] 実行前の状態へ戻しました\n' >&2
}

main() {
    cd "$(git rev-parse --show-toplevel)"

    # --- 1. 識別子の形式を検証する ---------------------------------------
    local task_id="" arg
    for arg in "$@"; do
        case "${arg}" in
            --auto) auto=1 ;;
            *) if [ -z "${task_id}" ]; then task_id="${arg}"; else usage; die 2 "引数が多すぎます: ${arg}"; fi ;;
        esac
    done
    if [ -z "${task_id}" ]; then
        usage
        die 2 "識別子が指定されていません"
    fi
    if [[ ! "${task_id}" =~ ^T-[0-9]{4}-[0-9]{2}-[0-9]{2}-([a-z0-9-]{3,60})$ ]]; then
        usage
        die 2 "識別子の形式が不正です: ${task_id}"
    fi
    branch="feat/${BASH_REMATCH[1]}"

    # --- 2. 仮想環境が有効か ---------------------------------------------
    if [ -z "${VIRTUAL_ENV-}" ]; then
        die 3 "仮想環境が有効ではありません。先に source .venv/bin/activate を実行してください"
    fi

    # --- 3. 資格情報が「存在するか」。値は見ない・出さない ---------------
    if [ -z "${NOTION_API_KEY-}" ]; then
        die 3 "NOTION_API_KEY が未設定です。先に source scripts/load_env.sh を実行してください"
    fi

    # --- 4. 取得してから、作業ツリーの汚れを起点と比べて分類する ----------
    # 取得は巻き戻しの対象外（作業ツリー・索引・分岐を変えない）。
    printf '[task-start] git fetch origin\n'
    if ! git fetch origin; then
        die 4 "git fetch に失敗しました"
    fi
    adopt_list="$(mktemp)"
    local rc=0
    if [ "${auto}" -eq 1 ]; then
        auto_plan="$(mktemp)"
        python3 "${CLASSIFY}" --base "${BASE_REF}" --auto --task-id "${task_id}" --auto-plan "${auto_plan}" \
            --adopt-list "${adopt_list}" || rc=$?
    else
        python3 "${CLASSIFY}" --base "${BASE_REF}" --adopt-list "${adopt_list}" || rc=$?
    fi
    if [ "${rc}" -eq 3 ]; then
        die 3 "作業ツリーに止める分類の汚れがあります（上の一覧）。片付けてから実行してください"
    elif [ "${rc}" -ne 0 ]; then
        die 4 "作業ツリーの分類に失敗しました"
    fi

    # --- 5. 分岐が既に存在しないか ---------------------------------------
    if git rev-parse --verify --quiet "refs/heads/${branch}" >/dev/null; then
        die 3 "分岐が既に存在します: ${branch}（同じ契約を二度取り込もうとしています）"
    fi

    # ここから先は巻き戻しの対象になる。**実行前の状態を控える。**
    original_branch="$(git branch --show-current)"
    if [ -z "${original_branch}" ]; then
        die 3 "現在の分岐を特定できません（detached HEAD の可能性）"
    fi
    if [ -e "${PAUSE_MARKER}" ]; then
        created_pause=0        # 実行前からある。**巻き戻しで消してはならない**
        if [ -f "${PAUSE_MARKER}" ] && [ ! -L "${PAUSE_MARKER}" ]; then
            local fields
            fields="$(marker_fields)" || fields=""
            prev_task="${fields%%$'\t'*}"
            prev_branch="${fields#*$'\t'}"
        fi
        if [[ "${prev_task}" =~ ^T-[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]{3,60}$ ]] \
            && [[ "${prev_branch}" == feat/* ]] && [ "${prev_task}" != "${task_id}" ]; then
            if ! git cat-file -e "${BASE_REF}:tasks/${prev_task}/result.yaml" 2>/dev/null; then
                die 3 "${PAUSE_MARKER} は別の契約 ${prev_task}（分岐 ${prev_branch}）のもので、その契約の result.yaml が ${BASE_REF} に無い（続いている可能性）。その契約を終えるか、利用者に確かめてから実行してください"
            fi
            pause_backup="$(mktemp)"
            if ! cp -p "${PAUSE_MARKER}" "${pause_backup}"; then
                die 4 "目印の控えを取れませんでした"
            fi
            adopt_pause=1
        fi
    else
        created_pause=1
    fi

    # --- 5b. --auto: 分類器が決めた処理を行い、分類をやり直す（通らなければ戻して止める） ---
    if [ "${auto}" -eq 1 ] && [ -s "${auto_plan}" ]; then
        auto_apply
    fi

    # --- 6. 通した経路を索引へ載せる（取得は 4 で済ませた） ---------------
    # 起点と同じ中身なので、載せたまま切り替えても書き直されない。無視されたものは -f が要る。
    if [ -s "${adopt_list}" ]; then
        if ! git --literal-pathspecs add -f --pathspec-from-file="${adopt_list}" --pathspec-file-nul; then
            unadopt || true
            unauto
            die 4 "通す経路を索引へ載せられませんでした"
        fi
        adopted=1
    fi

    # --- 7. 分岐を作って切り替える ---------------------------------------
    printf '[task-start] 分岐を作成: %s（起点 %s）\n' "${branch}" "${BASE_REF}"
    if ! git checkout -q -b "${branch}" "${BASE_REF}"; then
        if [ "${adopted}" -eq 1 ]; then
            unadopt || true
        fi
        unauto
        die 4 "分岐を作成できませんでした: ${branch}"
    fi
    created_branch=1

    # --- 8. 同期の抑止を置く ---------------------------------------------
    if [ "${created_pause}" -eq 1 ]; then
        # 中身は所有の記録。scripts/task_release.py が読み、この契約の目印だけを外す。
        # m2-sync.sh は実在だけを見るため、中身を書いても抑止の挙動は変わらない。
        printf 'task_id=%s\nbranch=%s\n' "${task_id}" "${branch}" > "${PAUSE_MARKER}"
        printf '[task-start] %s を作成（報告まで終えたら make task-release TASK=%s END=complete）\n' "${PAUSE_MARKER}" "${task_id}"
    elif [ "${adopt_pause}" -eq 1 ]; then
        adopted_pause=1
        if ! printf 'task_id=%s\nbranch=%s\nprevious_task_id=%s\nprevious_branch=%s\n' \
            "${task_id}" "${branch}" "${prev_task}" "${prev_branch}" > "${PAUSE_MARKER}"; then
            printf '[task-start] 目印を書き換えられませんでした。巻き戻します\n' >&2
            rollback
            exit 4
        fi
        printf '[task-start] %s を引き継ぎ（前の所有 %s / %s。%s に統合済みの契約の外し忘れ）。報告まで終えたら make task-release TASK=%s END=complete\n' \
            "${PAUSE_MARKER}" "${prev_task}" "${prev_branch}" "${BASE_REF}" "${task_id}"
    else
        printf '[task-start] %s は実行前から存在するため触れません\n' "${PAUSE_MARKER}"
    fi

    # --- 9. 契約を取り込む。失敗したら 6〜8 を巻き戻す -----------------
    printf '[task-start] 契約を取り込みます: %s\n' "${task_id}"
    [ -e "tasks/${task_id}" ] || contract_existed=0
    if ! make task-notion "TASK=${task_id}"; then
        printf '[task-start] 取り込みに失敗しました。巻き戻します\n' >&2
        rollback
        exit 4
    fi

    # --- 10. --auto で足した無視の行が、契約の出力先と重ならないか -------
    if [ "${excluded}" -eq 1 ]; then
        rc=0
        python3 "${CLASSIFY}" --check-outputs "${task_id}" --auto-plan "${auto_plan}" || rc=$?
        if [ "${rc}" -ne 0 ]; then
            printf '[task-start] 足した無視の行が契約の出力先と重なるか、確かめられません。巻き戻します\n' >&2
            if [ "${contract_existed}" -eq 0 ]; then
                rm -rf -- "tasks/${task_id}"   # この実行が取り込んだものだけを除く
            fi
            rollback
            if [ "${rc}" -eq 3 ]; then
                exit 3
            fi
            exit 4
        fi
    fi

    printf '[task-start] 完了。分岐 %s で契約 %s の作業を開始できます\n' "${branch}" "${task_id}"
    printf '[task-start] 次: /task %s\n' "${task_id}"
}

main "$@"
