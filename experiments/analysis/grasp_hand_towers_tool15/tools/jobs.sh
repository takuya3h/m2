# run_lane.sh が読む job（T-2026-12-15-grasp-hand-towers-rebuild-tool15）。各関数は 1 本の学習か推論。
# 走っている lane は起動時にこのファイルを読み込み済みなので、後から足した関数は次に起動する lane から効く。
PY=/home/ubuntu/slocal2/m2/.venv/bin/python
TOOL=experiments/analysis/grasp_hand_towers_tool15/tools/ght15_tower.py
O=/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15
RUNS=experiments/phase1
SIG=$O/signals

h4x() {   # $1 = all|H1|H2
  $PY $TOOL train --tower H4 --arch swinl --aug lsj --run-dir $RUNS/ght15_H4x_$1_seed42 --ckpt-dir $O/ckpt/H4x_$1 \
    --ann-dir $O/ann --videos $1 --micro 2
}
H4x_all() { h4x all; }
H4x_H1() { h4x H1; }
H4x_H2() { h4x H2; }

# ---- 把持塔 G3b（今の学習設定。R50、augmentation なし、batch 8 を 1 枚で）
G3b_all() {
  $PY $TOOL train --tower G3 --arch r50 --aug none --run-dir $RUNS/ght15_G3b_all_seed42 --ckpt-dir $O/ckpt/G3b_all \
    --ann-dir $O/ann --videos all --micro 8
}

# ---- H4x の信号と手の channel（train は交差適合: H1 の動画に H2 で学んだ塔、H2 の動画に H1 で学んだ塔。val は train 全体の塔）
H1V=01,06,11,12,15
H2V=02,03,08,13,14
inf_H4x_val() { $PY $TOOL infer --tower H4 --arch swinl --ckpt $O/ckpt/H4x_all/best.pth --g all --part val --videos 09,10 --hand-out --out $SIG/H4x_all_val; }
inf_H4x_onH1() { $PY $TOOL infer --tower H4 --arch swinl --ckpt $O/ckpt/H4x_H2/best.pth --g H2 --part train --videos $H1V --hand-out --out $SIG/H4x_H2_onH1_train; }
inf_H4x_onH2() { $PY $TOOL infer --tower H4 --arch swinl --ckpt $O/ckpt/H4x_H1/best.pth --g H1 --part train --videos $H2V --hand-out --out $SIG/H4x_H1_onH2_train; }
HAND_TR=$SIG/H4x_H2_onH1_train,$SIG/H4x_H1_onH2_train
HAND_VA=$SIG/H4x_all_val

# ---- 把持塔 G3x（すべて足した構成）
g3x() {   # $1 = all|H1|H2
  $PY $TOOL train --tower G3B --arch swinl --aug lsj --run-dir $RUNS/ght15_G3x_$1_seed42 --ckpt-dir $O/ckpt/G3x_$1 \
    --ann-dir $O/ann --videos $1 --micro 2 --hand-train $HAND_TR --hand-val $HAND_VA
}
G3x_all() { g3x all; }
G3x_H1() { g3x H1; }
G3x_H2() { g3x H2; }

# ---- G3x・G3b の信号（G3x の train は交差適合、手の入力も同じ規則の H4x の出力。境界のクラスは除く）
inf_G3x_val() { $PY $TOOL infer --tower G3B --arch swinl --ckpt $O/ckpt/G3x_all/best.pth --g all --part val --videos 09,10 --hand-src $HAND_VA --out $SIG/G3x_all_val; }
inf_G3x_onH1() { $PY $TOOL infer --tower G3B --arch swinl --ckpt $O/ckpt/G3x_H2/best.pth --g H2 --part train --videos $H1V --hand-src $SIG/H4x_H2_onH1_train --out $SIG/G3x_H2_onH1_train; }
inf_G3x_onH2() { $PY $TOOL infer --tower G3B --arch swinl --ckpt $O/ckpt/G3x_H1/best.pth --g H1 --part train --videos $H2V --hand-src $SIG/H4x_H1_onH2_train --out $SIG/G3x_H1_onH2_train; }
inf_G3b_val() { $PY $TOOL infer --tower G3 --arch r50 --ckpt $O/ckpt/G3b_all/best.pth --g all --part val --videos 09,10 --out $SIG/G3b_all_val; }
