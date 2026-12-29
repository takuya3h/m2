# 検出器の環境（source して使う）。読んだファイルの記録（gmd_reads）の置き場も本契約のものにする
M=/home/ubuntu/slocal2/m2
O=$M/experiments/analysis/grasp_mask_passing_ways
O0=$M/experiments/analysis/grasp_map_into_detector
S=/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-29-grasp-mask-passing-ways
S0=/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector
source $M/.venv-relation-detr/bin/activate
export CUDA_HOME=/usr/local/cuda EGO_BODY=$M EGO_ROOT=$M/data/raw/ego EGO_ANN_DIR=$M/data/annotations/egosurgery_tool_folds/A
export PYTHONDONTWRITEBYTECODE=1 GRASPPILOT_TASK=T-2026-12-29-grasp-mask-passing-ways CUDA_DEVICE_ORDER=PCI_BUS_ID GMD_S=$S
export PYTHONPATH=$O/tools:$O0/tools
