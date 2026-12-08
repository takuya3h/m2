# 自動生成（experiments/analysis/dia_p2t_offline_test/tools/make_configs.py）。非公式 T-2026-12-09-dia-p2t-offline-test-andrew。
# 元: configs/stage2pilot/pd_clsbias_lin_d9.py（sha256 b67d3287964a893cec16802ca858b872fe14f11a66045d43f3ebed2545d62f98）。差は signal_dim=9 を 8 にした一行だけ
# 自動生成（scripts/stage2pilot/make_pd_configs.py）。非公式 T-2026-10-18-stage2-pilot-folda。
# 元: third_party/Relation-DETR/configs/relation_detr/relation_detr_resnet50_egosurgery.py（sha256 a7f3490035d108be96e4484a5011869925f4982ffef58f4db43e9c26554fee14）
# 差は検出器のクラスを RelationDETRStage2Pilot（interface=clsbias_lin, signal_dim=9）にした点だけ。
# import には sys.path に scripts/ が要る（train_t1b.py が通す）。
# DRAFT (not for direct training) — Relation-DETR R50 model config adapted to
# EgoSurgery tool detection (15 classes, bbox-only).
# Copy of third_party/Relation-DETR/configs/relation_detr/relation_detr_resnet50_800_1333.py
# with ONLY the EgoSurgery-specific lines changed. Lines marked  # <CHANGED>.
from torch import nn

from models.backbones.resnet import ResNetBackbone
from models.bricks.misc import FrozenBatchNorm2d
from models.bricks.position_encoding import PositionEmbeddingSine
from models.bricks.post_process import PostProcess
from models.bricks.relation_transformer import (
    RelationTransformer,
    RelationTransformerDecoder,
    RelationTransformerDecoderLayer,
    RelationTransformerEncoder,
    RelationTransformerEncoderLayer,
)
from models.bricks.set_criterion import HybridSetCriterion
from models.detectors.relation_detr import RelationDETR
from stage2pilot.pd_model import RelationDETRStage2Pilot
from models.matcher.hungarian_matcher import HungarianMatcher
from models.necks.channel_mapper import ChannelMapper

embed_dim = 256
num_classes = 15          # <CHANGED> EgoSurgery tool ids 0..14 -> max_id+1 = 15
num_queries = 900
hybrid_num_proposals = 1500
hybrid_assign = 6
num_feature_levels = 4
transformer_enc_layers = 6
transformer_dec_layers = 6
num_heads = 8
dim_feedforward = 2048

position_embedding = PositionEmbeddingSine(
    embed_dim // 2, temperature=10000, normalize=True, offset=-0.5
)
backbone = ResNetBackbone(
    "resnet50", norm_layer=FrozenBatchNorm2d, return_indices=(1, 2, 3), freeze_indices=(0,)
)
neck = ChannelMapper(
    in_channels=backbone.num_channels, out_channels=embed_dim, num_outs=num_feature_levels,
)
transformer = RelationTransformer(
    encoder=RelationTransformerEncoder(
        encoder_layer=RelationTransformerEncoderLayer(
            embed_dim=embed_dim, n_heads=num_heads, dropout=0.0,
            activation=nn.ReLU(inplace=True), n_levels=num_feature_levels,
            n_points=4, d_ffn=dim_feedforward,
        ),
        num_layers=transformer_enc_layers,
    ),
    decoder=RelationTransformerDecoder(
        decoder_layer=RelationTransformerDecoderLayer(
            embed_dim=embed_dim, n_heads=num_heads, dropout=0.0,
            activation=nn.ReLU(inplace=True), n_levels=num_feature_levels,
            n_points=4, d_ffn=dim_feedforward,
        ),
        num_layers=transformer_dec_layers, num_classes=num_classes,
    ),
    num_classes=num_classes, num_feature_levels=num_feature_levels,
    two_stage_num_proposals=num_queries, hybrid_num_proposals=hybrid_num_proposals,
)
matcher = HungarianMatcher(cost_class=2, cost_bbox=5, cost_giou=2, focal_alpha=0.25, focal_gamma=2.0)

weight_dict = {"loss_class": 1, "loss_bbox": 5, "loss_giou": 2}
weight_dict.update({"loss_class_dn": 1, "loss_bbox_dn": 5, "loss_giou_dn": 2})
aux_weight_dict = {}
for i in range(transformer.decoder.num_layers - 1):
    aux_weight_dict.update({k + f"_{i}": v for k, v in weight_dict.items()})
weight_dict.update(aux_weight_dict)
weight_dict.update({"loss_class_enc": 1, "loss_bbox_enc": 5, "loss_giou_enc": 2})
weight_dict.update({k + "_hybrid": v for k, v in weight_dict.items()})

criterion = HybridSetCriterion(
    num_classes=num_classes, matcher=matcher, weight_dict=weight_dict, alpha=0.25, gamma=2.0
)

# <CHANGED> locked-down eval to mirror S0 mmdet test_cfg:
#   max_per_img=300 -> select_box_nums_for_evaluation=300
#   score_thr=1e-8  -> confidence_score=-1 (disabled == effectively no thresh; 1e-8 is ~no-op)
#   nms (iou=0.6)   -> nms_iou_threshold=-1 (S0 DETR-family Co-DETR/DDQ also run NMS-free here;
#                      set to 0.6 only if you decide DETR variants must match VFNet NMS — see report)
postprocessor = PostProcess(
    select_box_nums_for_evaluation=300, nms_iou_threshold=-1, confidence_score=-1,
)

model = RelationDETRStage2Pilot(
    backbone=backbone, neck=neck, position_embedding=position_embedding,
    transformer=transformer, criterion=criterion, postprocessor=postprocessor,
    num_classes=num_classes, num_queries=num_queries, hybrid_assign=hybrid_assign,
    denoising_nums=100, min_size=800, max_size=1333,
    interface="clsbias_lin", signal_dim=8,
)
