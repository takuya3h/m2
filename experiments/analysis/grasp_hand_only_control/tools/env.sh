# 検出器の環境（source して使う）。前の契約の gmp_env.sh の環境に、置き場だけを本契約のものにして重ねる
source /home/ubuntu/slocal2/m2/experiments/analysis/grasp_mask_passing_ways/tools/gmp_env.sh
S1=$S
O=$M/experiments/analysis/grasp_hand_only_control
S=/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-30-grasp-hand-only-control
export GRASPPILOT_TASK=T-2026-12-30-grasp-hand-only-control GMD_S=$S
